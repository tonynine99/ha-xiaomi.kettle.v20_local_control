"""Safety Engine and serialized Command Engine for Xiaomi Smart Kettle 2 Pro."""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

from .const import (
    AIID_STOP_WORK,
    KEEP_WARM_TEMP_MAX,
    KEEP_WARM_TEMP_MIN,
    KEEP_WARM_TIME_MAX,
    KEEP_WARM_TIME_MIN,
    OperatingMode,
    PIID_AUTO_KEEP_WARM,
    PIID_BOIL_MODE,
    PIID_HEAT_MODE,
    PIID_KEEP_WARM_TEMP,
    PIID_KEEP_WARM_TIME,
    PIID_TARGET_MODE,
    PIID_TARGET_TEMP,
    SIID_FUNCTION,
    SIID_KETTLE,
    TEMP_BOIL_CELSIUS,
    TEMP_MAX_CELSIUS,
    TEMP_MIN_CELSIUS,
    TargetMode,
)
from .device import KettleDevice
from .models import CommandRequest, CommandResult, KettleLiveState

_LOGGER = logging.getLogger(__name__)

class CommandValidationError(ValueError):
    """Raised when requested command parameters violate hardware/safety limits."""

class SafetyBlockError(RuntimeError):
    """Raised when Safety Engine blocks heating due to hardware state."""

def validate_command_request(req: CommandRequest) -> None:
    """Strictly validate temperature and keep-warm duration without silent rounding."""
    if req.mode in (OperatingMode.WARM, OperatingMode.WARM_WITH_KEEP):
        if not isinstance(req.target_temp, int) or not (
            TEMP_MIN_CELSIUS <= req.target_temp <= TEMP_MAX_CELSIUS
        ):
            raise CommandValidationError(
                f"Target temperature {req.target_temp} °C out of range "
                f"({TEMP_MIN_CELSIUS}..{TEMP_MAX_CELSIUS} °C)"
            )

    if req.mode in (OperatingMode.WARM_WITH_KEEP, OperatingMode.BOIL_WITH_KEEP):
        if not isinstance(req.keep_warm_temp, int) or not (
            KEEP_WARM_TEMP_MIN <= req.keep_warm_temp <= KEEP_WARM_TEMP_MAX
        ):
            raise CommandValidationError(
                f"Keep-warm temperature {req.keep_warm_temp} °C out of range "
                f"({KEEP_WARM_TEMP_MIN}..{KEEP_WARM_TEMP_MAX} °C)"
            )

    if not isinstance(req.keep_warm_time, int) or not (
        KEEP_WARM_TIME_MIN <= req.keep_warm_time <= KEEP_WARM_TIME_MAX
    ):
        raise CommandValidationError(
            f"Keep-warm duration {req.keep_warm_time} min out of range "
            f"({KEEP_WARM_TIME_MIN}..{KEEP_WARM_TIME_MAX} min)"
        )

def build_command_batch(req: CommandRequest) -> list[tuple[int, int, Any]]:
    """Build exact confirmed MIoT property write sequence for each operating mode."""
    validate_command_request(req)
    k_temp = req.keep_warm_temp
    m_time = req.keep_warm_time

    if req.mode == OperatingMode.BOIL:
        return [
            (SIID_KETTLE, PIID_TARGET_TEMP, TEMP_BOIL_CELSIUS),
            (SIID_KETTLE, PIID_AUTO_KEEP_WARM, False),
            (SIID_KETTLE, PIID_KEEP_WARM_TEMP, k_temp),
            (SIID_FUNCTION, PIID_KEEP_WARM_TIME, m_time),
            (SIID_FUNCTION, PIID_TARGET_MODE, int(TargetMode.BOILING)),
            (SIID_FUNCTION, PIID_BOIL_MODE, f"{TEMP_BOIL_CELSIUS},0,{k_temp},{m_time}"),
        ]

    if req.mode == OperatingMode.WARM:
        t_temp = req.target_temp
        return [
            (SIID_KETTLE, PIID_TARGET_TEMP, t_temp),
            (SIID_KETTLE, PIID_AUTO_KEEP_WARM, False),
            (SIID_KETTLE, PIID_KEEP_WARM_TEMP, k_temp),
            (SIID_FUNCTION, PIID_KEEP_WARM_TIME, m_time),
            (SIID_FUNCTION, PIID_TARGET_MODE, int(TargetMode.HEATING)),
            (SIID_FUNCTION, PIID_HEAT_MODE, f"{t_temp},0,{k_temp},{m_time}"),
        ]

    if req.mode == OperatingMode.WARM_WITH_KEEP:
        t_temp = req.target_temp
        return [
            (SIID_KETTLE, PIID_TARGET_TEMP, t_temp),
            (SIID_KETTLE, PIID_AUTO_KEEP_WARM, True),
            (SIID_KETTLE, PIID_KEEP_WARM_TEMP, k_temp),
            (SIID_FUNCTION, PIID_KEEP_WARM_TIME, m_time),
            (SIID_FUNCTION, PIID_TARGET_MODE, int(TargetMode.HEATING)),
            (SIID_FUNCTION, PIID_HEAT_MODE, f"{t_temp},1,{k_temp},{m_time}"),
        ]

    if req.mode == OperatingMode.BOIL_WITH_KEEP:
        return [
            (SIID_KETTLE, PIID_TARGET_TEMP, TEMP_BOIL_CELSIUS),
            (SIID_KETTLE, PIID_AUTO_KEEP_WARM, True),
            (SIID_KETTLE, PIID_KEEP_WARM_TEMP, k_temp),
            (SIID_FUNCTION, PIID_KEEP_WARM_TIME, m_time),
            (SIID_FUNCTION, PIID_TARGET_MODE, int(TargetMode.BOILING)),
            (SIID_FUNCTION, PIID_BOIL_MODE, f"{TEMP_BOIL_CELSIUS},1,{k_temp},{m_time}"),
        ]

    raise CommandValidationError(f"Unsupported heating mode for batch write: {req.mode}")
class SafetyEngine:
    """Pre-flight physical and state safety gatekeeper."""

    @staticmethod
    def assert_safe_to_heat(state: KettleLiveState) -> None:
        """Verify kettle is on base and has no active hardware faults."""
        if state.has_fault:
            raise SafetyBlockError(
                f"Heating blocked: kettle reports active hardware fault code {state.fault}"
            )
        if state.kettle_lifted:
            raise SafetyBlockError(
                "Heating blocked: kettle is currently lifted off its base"
            )

class CommandEngine:
    """Serialized, safety-checked command executor with post-write verification."""

    def __init__(self, device: KettleDevice) -> None:
        self._device = device
        self._exec_lock = asyncio.Lock()
        self._pending = False
        self._last_command_at: float | None = None

    @property
    def is_pending(self) -> bool:
        """Return True while a command batch or stop action is in flight."""
        return self._pending

    async def execute_heating(self, req: CommandRequest) -> CommandResult:
        """Validate, check safety, write MIoT batch, and re-read device state."""
        async with self._exec_lock:
            start_perf = time.perf_counter()
            self._pending = True
            try:
                batch = build_command_batch(req)

                # Always refresh live state right before starting any heating cycle
                current_state = await self._device.poll_live_state()
                SafetyEngine.assert_safe_to_heat(current_state)

                write_results = await self._device.miot.set_properties(batch, retries=1)
                failed = [res for res in write_results if not res.ok]

                # Re-read actual state regardless of partial batch outcome
                await asyncio.sleep(0.2)
                state_after = await self._device.poll_live_state()

                if failed:
                    failed_desc = ", ".join(
                        f"({r.siid},{r.piid})->code {r.code}" for r in failed
                    )
                    return CommandResult(
                        success=False,
                        command=req.mode.value,
                        verified=False,
                        error=f"Partial batch write failure: {failed_desc}",
                        duration_ms=round((time.perf_counter() - start_perf) * 1000, 2),
                        state_after=state_after,
                    )

                self._last_command_at = time.monotonic()
                return CommandResult(
                    success=True,
                    command=req.mode.value,
                    verified=True,
                    duration_ms=round((time.perf_counter() - start_perf) * 1000, 2),
                    state_after=state_after,
                )

            except (CommandValidationError, SafetyBlockError) as err:
                _LOGGER.warning("Command '%s' rejected: %s", req.mode.value, err)
                return CommandResult(
                    success=False,
                    command=req.mode.value,
                    verified=False,
                    error=str(err),
                    duration_ms=round((time.perf_counter() - start_perf) * 1000, 2),
                    state_after=self._device.live,
                )
            except Exception as err:
                _LOGGER.error("Command '%s' failed: %s", req.mode.value, err)
                return CommandResult(
                    success=False,
                    command=req.mode.value,
                    verified=False,
                    error=str(err),
                    duration_ms=round((time.perf_counter() - start_perf) * 1000, 2),
                )
            finally:
                self._pending = False

    async def execute_stop(self, source: str = "entity") -> CommandResult:
        """Stop active heating/keep-warm using confirmed SIID 3 / AIID 1 action."""
        async with self._exec_lock:
            start_perf = time.perf_counter()
            self._pending = True
            try:
                action_res = await self._device.miot.call_action(
                    SIID_FUNCTION, AIID_STOP_WORK, inputs=[], retries=1
                )
                await asyncio.sleep(0.2)
                state_after = await self._device.poll_live_state()

                if not action_res.ok:
                    return CommandResult(
                        success=False,
                        command=OperatingMode.IDLE.value,
                        verified=False,
                        error=f"stop-work action returned code {action_res.code}",
                        duration_ms=round((time.perf_counter() - start_perf) * 1000, 2),
                        state_after=state_after,
                    )

                self._last_command_at = time.monotonic()
                return CommandResult(
                    success=True,
                    command=OperatingMode.IDLE.value,
                    verified=not state_after.is_active,
                    duration_ms=round((time.perf_counter() - start_perf) * 1000, 2),
                    state_after=state_after,
                )
            except Exception as err:
                _LOGGER.error("Stop command (source=%s) failed: %s", source, err)
                return CommandResult(
                    success=False,
                    command=OperatingMode.IDLE.value,
                    verified=False,
                    error=str(err),
                    duration_ms=round((time.perf_counter() - start_perf) * 1000, 2),
                )
            finally:
                self._pending = False
