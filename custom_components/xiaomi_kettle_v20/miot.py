"""MIoT-Spec-v2 protocol client layer built over MiioUdpTransport."""

from __future__ import annotations

from dataclasses import dataclass
import logging
from typing import Any

from .models import DeviceIdentity
from .transport import MiioUdpTransport

_LOGGER = logging.getLogger(__name__)

# ESP32 MiIO stack handles batches up to ~12-14 properties reliably per packet
MAX_BATCH_SIZE = 12


@dataclass(slots=True, frozen=True)
class MiotPropertyResult:
    """Result of reading or writing a single MIoT property."""

    siid: int
    piid: int
    code: int
    value: Any = None

    @property
    def ok(self) -> bool:
        """Return True if device confirmed operation with code 0."""
        return self.code == 0


@dataclass(slots=True, frozen=True)
class MiotActionResult:
    """Result of invoking a MIoT action (aiid)."""

    siid: int
    aiid: int
    code: int
    out: list[Any]

    @property
    def ok(self) -> bool:
        """Return True if action succeeded with code 0."""
        return self.code == 0


class MiotClient:
    """Clean MIoT-Spec-v2 RPC abstraction for Xiaomi devices."""

    def __init__(self, transport: MiioUdpTransport) -> None:
        self._transport = transport

    @property
    def transport(self) -> MiioUdpTransport:
        """Return underlying UDP transport."""
        return self._transport

    async def get_device_info(self) -> DeviceIdentity:
        """Query miIO.info to retrieve model, firmware, and hardware metadata."""
        raw = await self._transport.send_rpc("miIO.info", [])
        if not isinstance(raw, dict):
            return DeviceIdentity()

        ap = raw.get("ap") if isinstance(raw.get("ap"), dict) else {}

        return DeviceIdentity(
            model=str(raw.get("model", "")),
            firmware=str(raw.get("fw_ver", "")),
            hardware=str(raw.get("hw_ver", "")),
            mac=str(raw["mac"]) if "mac" in raw else None,
            device_id=self._transport.device_id,
            wifi_rssi=int(ap["rssi"]) if isinstance(ap.get("rssi"), int) else None,
            uptime_seconds=int(raw["life"]) if isinstance(raw.get("life"), int) else None,
        )

    async def get_properties(
        self,
        properties: list[tuple[int, int]],
        *,
        chunk_size: int = MAX_BATCH_SIZE,
    ) -> dict[tuple[int, int], MiotPropertyResult]:
        """Batch-read multiple (siid, piid) properties, chunked safely for ESP32."""
        results: dict[tuple[int, int], MiotPropertyResult] = {}
        if not properties:
            return results

        for idx in range(0, len(properties), chunk_size):
            batch = properties[idx : idx + chunk_size]
            params = [
                {"did": f"{siid}.{piid}", "siid": siid, "piid": piid}
                for siid, piid in batch
            ]
            raw_list = await self._transport.send_rpc("get_properties", params)
            if not isinstance(raw_list, list):
                _LOGGER.warning("Unexpected get_properties response type: %s", type(raw_list))
                for siid, piid in batch:
                    results[(siid, piid)] = MiotPropertyResult(
                        siid=siid, piid=piid, code=-1, value=None
                    )
                continue

            seen_keys: set[tuple[int, int]] = set()
            for item in raw_list:
                if not isinstance(item, dict):
                    continue
                siid = int(item.get("siid", 0))
                piid = int(item.get("piid", 0))
                code = int(item.get("code", -1))
                val = item.get("value")
                key = (siid, piid)
                seen_keys.add(key)
                results[key] = MiotPropertyResult(
                    siid=siid,
                    piid=piid,
                    code=code,
                    value=val if code == 0 else None,
                )

            for siid, piid in batch:
                if (siid, piid) not in seen_keys:
                    results[(siid, piid)] = MiotPropertyResult(
                        siid=siid, piid=piid, code=-1, value=None
                    )

        return results

    async def set_properties(
        self,
        items: list[tuple[int, int, Any]],
        *,
        retries: int = 1,
    ) -> list[MiotPropertyResult]:
        """Write one or more (siid, piid, value) items in exact order.

        Defaults to retries=1 so state-mutating writes are never blindly replayed
        on ambiguous timeouts.
        """
        if not items:
            return []

        params = [
            {"did": f"{siid}.{piid}", "siid": siid, "piid": piid, "value": value}
            for siid, piid, value in items
        ]
        raw_list = await self._transport.send_rpc(
            "set_properties", params, retries=retries
        )

        parsed: list[MiotPropertyResult] = []
        if not isinstance(raw_list, list):
            for siid, piid, _ in items:
                parsed.append(MiotPropertyResult(siid=siid, piid=piid, code=-1))
            return parsed

        for idx, (siid, piid, _) in enumerate(items):
            if idx < len(raw_list) and isinstance(raw_list[idx], dict):
                entry = raw_list[idx]
                parsed.append(
                    MiotPropertyResult(
                        siid=int(entry.get("siid", siid)),
                        piid=int(entry.get("piid", piid)),
                        code=int(entry.get("code", -1)),
                    )
                )
            else:
                parsed.append(MiotPropertyResult(siid=siid, piid=piid, code=-1))

        return parsed

    async def call_action(
        self,
        siid: int,
        aiid: int,
        inputs: list[Any] | None = None,
        *,
        retries: int = 1,
    ) -> MiotActionResult:
        """Invoke a MIoT action (e.g. SIID 3 / AIID 1 stop-work)."""
        params: dict[str, Any] = {
            "did": f"{siid}.{aiid}",
            "siid": siid,
            "aiid": aiid,
            "in": inputs if inputs is not None else [],
        }
        raw = await self._transport.send_rpc("action", params, retries=retries)
        if not isinstance(raw, dict):
            return MiotActionResult(siid=siid, aiid=aiid, code=-1, out=[])

        code = int(raw.get("code", -1))
        out = raw.get("out") if isinstance(raw.get("out"), list) else []
        return MiotActionResult(siid=siid, aiid=aiid, code=code, out=out)
