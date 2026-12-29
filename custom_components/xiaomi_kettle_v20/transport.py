"""Non-blocking asynchronous UDP transport for local MiIO communication."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import logging
import time
from typing import Any

from .const import DEFAULT_PORT, DEFAULT_TIMEOUT, MAX_RETRIES
from .models import ProtocolMetrics
from .protocol import (
    ChecksumMismatchError,
    InvalidTokenError,
    PacketDecodeError,
    build_hello_packet,
    decode_packet,
    encode_packet,
    validate_token,
)

_LOGGER = logging.getLogger(__name__)


class TransportError(Exception):
    """Base exception for UDP transport failures."""


class DeviceUnreachableError(TransportError):
    """Raised when the device does not respond within timeout/retries."""


class RpcResponseError(TransportError):
    """Raised when the device returns a JSON-RPC error payload."""

    def __init__(self, code: int, message: str) -> None:
        self.code = code
        self.message = message
        super().__init__(f"Device RPC error {code}: {message}")


class _MiioDatagramProtocol(asyncio.DatagramProtocol):
    """Low-level asyncio DatagramProtocol bridging UDP sockets to Futures."""

    def __init__(self) -> None:
        self.transport: asyncio.DatagramTransport | None = None
        self._waiter: asyncio.Future[bytes] | None = None

    def connection_made(self, transport: asyncio.BaseTransport) -> None:
        self.transport = transport  # type: ignore[assignment]

    def datagram_received(self, data: bytes, addr: tuple[str, int]) -> None:
        if self._waiter is not None and not self._waiter.done():
            self._waiter.set_result(data)

    def error_received(self, exc: Exception) -> None:
        if self._waiter is not None and not self._waiter.done():
            self._waiter.set_exception(exc)

    def connection_lost(self, exc: Exception | None) -> None:
        if self._waiter is not None and not self._waiter.done():
            self._waiter.set_exception(
                exc or TransportError("UDP socket closed unexpectedly")
            )

    def prepare_waiter(self, loop: asyncio.AbstractEventLoop) -> asyncio.Future[bytes]:
        if self._waiter is not None and not self._waiter.done():
            self._waiter.cancel()
        self._waiter = loop.create_future()
        return self._waiter


class MiioUdpTransport:
    """Serialized, async-safe UDP transport with handshake and diagnostics."""

    def __init__(
        self,
        host: str,
        token: str,
        port: int = DEFAULT_PORT,
        timeout: float = DEFAULT_TIMEOUT,
    ) -> None:
        self._host = host
        self._port = port
        self._timeout = timeout
        self._token_bytes = validate_token(token)
        self._lock = asyncio.Lock()

        self._device_id: int | None = None
        self._time_offset: int | None = None
        self._msg_id: int = 1
        self._metrics = ProtocolMetrics()

    @property
    def host(self) -> str:
        """Return configured device IP address."""
        return self._host

    @property
    def port(self) -> int:
        """Return configured UDP port."""
        return self._port

    @property
    def device_id(self) -> int | None:
        """Return discovered 32-bit MiIO device ID."""
        return self._device_id

    @property
    def metrics(self) -> ProtocolMetrics:
        """Return live protocol and latency metrics."""
        return self._metrics

    @property
    def is_handshaked(self) -> bool:
        """Return True if device_id and timestamp offset are synchronized."""
        return self._device_id is not None and self._time_offset is not None

    def update_connection_params(
        self, host: str, token: str, port: int = DEFAULT_PORT
    ) -> None:
        """Update IP or token in-place and invalidate current session."""
        self._token_bytes = validate_token(token)
        self._host = host
        self._port = port
        self.invalidate_session()

    def invalidate_session(self) -> None:
        """Reset handshake state to force a fresh handshake on next call."""
        self._device_id = None
        self._time_offset = None
        self._metrics.connected_since = None

    def _next_msg_id(self) -> int:
        """Generate monotonically increasing JSON-RPC request ID."""
        self._msg_id = (self._msg_id % 999_999) + 1
        return self._msg_id

    def _current_device_timestamp(self) -> int:
        """Compute current device clock using synchronized offset."""
        if self._time_offset is None:
            return int(time.time())
        return max(0, int(time.time()) - self._time_offset)
    async def _send_raw_and_receive(self, datagram: bytes) -> tuple[bytes, float]:
        """Send a single UDP datagram and await response with latency measurement."""
        loop = asyncio.get_running_loop()
        protocol = _MiioDatagramProtocol()
        transport: asyncio.DatagramTransport | None = None

        start_perf = time.perf_counter()
        try:
            transport, _ = await loop.create_datagram_endpoint(
                lambda: protocol,
                remote_addr=(self._host, self._port),
            )
            waiter = protocol.prepare_waiter(loop)
            transport.sendto(datagram)
            raw_reply = await asyncio.wait_for(waiter, timeout=self._timeout)
            elapsed_ms = (time.perf_counter() - start_perf) * 1000.0
            return raw_reply, elapsed_ms
        finally:
            if transport is not None:
                transport.close()

    async def handshake(self) -> int:
        """Perform unencrypted MiIO hello handshake to get device_id and clock."""
        hello_bytes = build_hello_packet()
        last_exc: Exception | None = None

        for attempt in range(1, MAX_RETRIES + 1):
            try:
                raw_reply, latency_ms = await self._send_raw_and_receive(hello_bytes)
                packet = decode_packet(raw_reply, is_hello_response=True)
                now_utc = datetime.now(timezone.utc)

                was_disconnected = self._device_id is None
                self._device_id = packet.device_id
                self._time_offset = int(time.time()) - packet.timestamp

                if was_disconnected:
                    self._metrics.connected_since = now_utc
                self._metrics.record_success(latency_ms, now_utc)
                return packet.device_id
            except TimeoutError as err:
                last_exc = err
                self._metrics.record_failure(
                    f"Handshake timeout (attempt {attempt}/{MAX_RETRIES})",
                    is_timeout=True,
                )
            except (OSError, PacketDecodeError) as err:
                last_exc = err
                self._metrics.decode_errors += 1
                self._metrics.record_failure(f"Handshake error: {type(err).__name__}")

            if attempt < MAX_RETRIES:
                await asyncio.sleep(0.25 * attempt)

        self.invalidate_session()
        raise DeviceUnreachableError(
            f"Kettle at {self._host}:{self._port} unreachable after {MAX_RETRIES} attempts"
        ) from last_exc

    async def send_rpc(
        self,
        method: str,
        params: Any = None,
        *,
        retries: int = MAX_RETRIES,
    ) -> Any:
        """Serialize and execute an encrypted MiIO JSON-RPC call."""
        async with self._lock:
            return await self._send_rpc_locked(method, params, retries=retries)

    async def _send_rpc_locked(
        self,
        method: str,
        params: Any,
        *,
        retries: int,
    ) -> Any:
        """Internal serialized RPC execution with automatic handshake recovery."""
        last_exc: Exception | None = None

        for attempt in range(1, max(1, retries) + 1):
            if not self.is_handshaked:
                if self._metrics.requests_sent > 0:
                    self._metrics.reconnections += 1
                await self.handshake()

            assert self._device_id is not None
            msg_id = self._next_msg_id()
            payload: dict[str, Any] = {"id": msg_id, "method": method}
            if params is not None:
                payload["params"] = params

            try:
                datagram = encode_packet(
                    token_bytes=self._token_bytes,
                    device_id=self._device_id,
                    timestamp=self._current_device_timestamp(),
                    payload=payload,
                )
                raw_reply, latency_ms = await self._send_raw_and_receive(datagram)
                packet = decode_packet(
                    raw_reply,
                    token_bytes=self._token_bytes,
                    is_hello_response=False,
                )
                now_utc = datetime.now(timezone.utc)
                self._metrics.record_success(latency_ms, now_utc)

                if packet.payload is None:
                    raise PacketDecodeError("Received empty payload in RPC response")

                if "error" in packet.payload:
                    err_obj = packet.payload["error"]
                    code = err_obj.get("code", -1) if isinstance(err_obj, dict) else -1
                    msg = (
                        err_obj.get("message", str(err_obj))
                        if isinstance(err_obj, dict)
                        else str(err_obj)
                    )
                    raise RpcResponseError(code=code, message=msg)

                return packet.payload.get("result")

            except InvalidTokenError:
                self._metrics.record_failure("Authentication/decryption failed")
                raise
            except RpcResponseError as err:
                self._metrics.record_failure(str(err))
                raise
            except ChecksumMismatchError as err:
                last_exc = err
                self._metrics.checksum_errors += 1
                self._metrics.record_failure("Checksum mismatch")
                self.invalidate_session()
            except PacketDecodeError as err:
                last_exc = err
                self._metrics.decode_errors += 1
                self._metrics.record_failure(f"Decode error: {err}")
                self.invalidate_session()
            except TimeoutError as err:
                last_exc = err
                self._metrics.record_failure(
                    f"RPC timeout on {method} (attempt {attempt}/{retries})",
                    is_timeout=True,
                )
                self.invalidate_session()
            except OSError as err:
                last_exc = err
                self._metrics.record_failure(f"Socket error: {type(err).__name__}")
                self.invalidate_session()

            if attempt < retries:
                await asyncio.sleep(0.3 * attempt)

        raise DeviceUnreachableError(
            f"RPC '{method}' failed after {retries} attempts"
        ) from last_exc
