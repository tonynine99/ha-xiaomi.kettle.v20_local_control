"""Domain device abstraction for Xiaomi Smart Kettle 2 Pro (xiaomi.kettle.v20)."""

from __future__ import annotations

from datetime import datetime, timezone
import logging

from .const import (
    CONFIRMED_MODEL,
    DEFAULT_KEEP_WARM_TEMP,
    DEFAULT_KEEP_WARM_TIME,
    FAULT_NO_FAULT,
    KNOB_PIIDS,
    PIID_AUTO_KEEP_WARM,
    PIID_BOILING_REMINDER,
    PIID_BOIL_MODE,
    PIID_CUSTOM_KNOB_TEMP,
    PIID_EXTENDED_MODE,
    PIID_FAULT,
    PIID_HEAT_MODE,
    PIID_KEEP_WARM_REMINDER,
    PIID_KEEP_WARM_TEMP,
    PIID_KEEP_WARM_TIME,
    PIID_KETTLE_LIFTING,
    PIID_KNOB_SEQUENCE,
    PIID_LIFT_REMEMBER_TEMP,
    PIID_NO_DISTURB,
    PIID_ON,
    PIID_SCENE_SEQUENCE,
    PIID_STATUS,
    PIID_TARGET_MODE,
    PIID_TARGET_TEMP,
    PIID_TEMPERATURE,
    PIID_WARMING_TIME,
    SCENE_PIIDS,
    SIID_FUNCTION,
    SIID_KETTLE,
    SIID_KNOB,
    SIID_NO_DISTURB,
    SIID_TIMING,
    KettleStatus,
    TargetMode,
)
from .miot import MiotClient, MiotPropertyResult
from .models import (
    DeviceIdentity,
    KettleConfigState,
    KettleLiveState,
    KnobPreset,
    LocalScene,
)

_LOGGER = logging.getLogger(__name__)

# Fast-changing properties polled every cycle (11 items -> fits in single UDP packet)
LIVE_PROPERTIES: list[tuple[int, int]] = [
    (SIID_KETTLE, PIID_STATUS),
    (SIID_KETTLE, PIID_FAULT),
    (SIID_KETTLE, PIID_TEMPERATURE),
    (SIID_KETTLE, PIID_TARGET_TEMP),
    (SIID_KETTLE, PIID_AUTO_KEEP_WARM),
    (SIID_KETTLE, PIID_KEEP_WARM_TEMP),
    (SIID_KETTLE, PIID_ON),
    (SIID_FUNCTION, PIID_KEEP_WARM_TIME),
    (SIID_FUNCTION, PIID_KETTLE_LIFTING),
    (SIID_FUNCTION, PIID_WARMING_TIME),
    (SIID_FUNCTION, PIID_TARGET_MODE),
]

# Slow-changing configuration properties (polled on startup, manual refresh, or write)
CONFIG_PROPERTIES: list[tuple[int, int]] = [
    (SIID_FUNCTION, PIID_CUSTOM_KNOB_TEMP),
    (SIID_FUNCTION, PIID_LIFT_REMEMBER_TEMP),
    (SIID_FUNCTION, PIID_BOILING_REMINDER),
    (SIID_FUNCTION, PIID_KEEP_WARM_REMINDER),
    (SIID_FUNCTION, PIID_EXTENDED_MODE),
    (SIID_FUNCTION, PIID_HEAT_MODE),
    (SIID_FUNCTION, PIID_BOIL_MODE),
    (SIID_KNOB, PIID_KNOB_SEQUENCE),
    *((SIID_KNOB, piid) for piid in KNOB_PIIDS),
    (SIID_TIMING, PIID_SCENE_SEQUENCE),
    *((SIID_TIMING, piid) for piid in SCENE_PIIDS),
    (SIID_NO_DISTURB, PIID_NO_DISTURB),
]


class UnsupportedModelError(Exception):
    """Raised when connected device is not a compatible Xiaomi Kettle V20."""


def _as_int(res: MiotPropertyResult | None, default: int) -> int:
    if res is None or not res.ok or res.value is None:
        return default
    try:
        return int(res.value)
    except (TypeError, ValueError):
        return default


def _as_opt_int(res: MiotPropertyResult | None) -> int | None:
    if res is None or not res.ok or res.value is None:
        return None
    try:
        return int(res.value)
    except (TypeError, ValueError):
        return None


def _as_bool(res: MiotPropertyResult | None, default: bool) -> bool:
    if res is None or not res.ok or res.value is None:
        return default
    if isinstance(res.value, bool):
        return res.value
    if isinstance(res.value, (int, float)):
        return bool(res.value)
    if isinstance(res.value, str):
        return res.value.strip().lower() in ("1", "true", "yes", "on")
    return default


def _as_str(res: MiotPropertyResult | None, default: str = "") -> str:
    if res is None or not res.ok or res.value is None:
        return default
    return str(res.value)
class KettleDevice:
    """High-level device state and capability manager."""

    def __init__(self, miot: MiotClient) -> None:
        self._miot = miot
        self._identity: DeviceIdentity = DeviceIdentity()
        self._live = KettleLiveState()
        self._config = KettleConfigState()

    @property
    def miot(self) -> MiotClient:
        """Return underlying MIoT client."""
        return self._miot

    @property
    def identity(self) -> DeviceIdentity:
        """Return discovered device identity."""
        return self._identity

    @property
    def live(self) -> KettleLiveState:
        """Return latest fast-polled operational state."""
        return self._live

    @property
    def config(self) -> KettleConfigState:
        """Return latest cached configuration state."""
        return self._config

    async def identify(self, *, strict_model: bool = True) -> DeviceIdentity:
        """Verify device reachability, authentication, and model compatibility."""
        info = await self._miot.get_device_info()
        if strict_model and info.model and info.model != CONFIRMED_MODEL:
            raise UnsupportedModelError(
                f"Expected model '{CONFIRMED_MODEL}', got '{info.model}'"
            )
        self._identity = info
        return info

    async def poll_live_state(self) -> KettleLiveState:
        """Fetch real-time operational properties in a single batched RPC."""
        raw = await self._miot.get_properties(LIVE_PROPERTIES)

        raw_status = _as_int(raw.get((SIID_KETTLE, PIID_STATUS)), KettleStatus.STANDBY)
        try:
            status = KettleStatus(raw_status)
        except ValueError:
            _LOGGER.warning("Unknown kettle status code received: %s", raw_status)
            status = KettleStatus.STANDBY

        state = KettleLiveState(
            status=status,
            fault=_as_int(raw.get((SIID_KETTLE, PIID_FAULT)), FAULT_NO_FAULT),
            temperature=_as_opt_int(raw.get((SIID_KETTLE, PIID_TEMPERATURE))),
            target_temperature=_as_int(raw.get((SIID_KETTLE, PIID_TARGET_TEMP)), 99),
            auto_keep_warm=_as_bool(raw.get((SIID_KETTLE, PIID_AUTO_KEEP_WARM)), False),
            keep_warm_temperature=_as_int(
                raw.get((SIID_KETTLE, PIID_KEEP_WARM_TEMP)), DEFAULT_KEEP_WARM_TEMP
            ),
            on=_as_bool(raw.get((SIID_KETTLE, PIID_ON)), False),
            keep_warm_time=_as_int(
                raw.get((SIID_FUNCTION, PIID_KEEP_WARM_TIME)), DEFAULT_KEEP_WARM_TIME
            ),
            kettle_lifted=_as_bool(raw.get((SIID_FUNCTION, PIID_KETTLE_LIFTING)), False),
            warming_time=_as_int(raw.get((SIID_FUNCTION, PIID_WARMING_TIME)), 0),
            target_mode=_as_int(
                raw.get((SIID_FUNCTION, PIID_TARGET_MODE)), TargetMode.BOILING
            ),
            last_updated=datetime.now(timezone.utc),
        )
        self._live = state
        return state

    async def poll_config_state(self) -> KettleConfigState:
        """Fetch slow-changing configuration, knob presets, and local scenes."""
        raw = await self._miot.get_properties(CONFIG_PROPERTIES)

        presets: dict[int, KnobPreset] = {}
        for idx, piid in enumerate(KNOB_PIIDS, start=1):
            raw_str = _as_str(raw.get((SIID_KNOB, piid)), "")
            presets[idx] = self._parse_knob_preset_raw(slot=idx, piid=piid, raw=raw_str)

        scenes: dict[int, LocalScene] = {}
        for idx, piid in enumerate(SCENE_PIIDS, start=1):
            raw_str = _as_str(raw.get((SIID_TIMING, piid)), "")
            fields = [part for part in raw_str.split(",") if part != ""] if raw_str else []
            scenes[idx] = LocalScene(
                slot=idx,
                piid=piid,
                raw_value=raw_str,
                fields=fields,
            )

        cfg = KettleConfigState(
            custom_knob_temp=_as_bool(
                raw.get((SIID_FUNCTION, PIID_CUSTOM_KNOB_TEMP)), False
            ),
            lift_remember_temp=_as_bool(
                raw.get((SIID_FUNCTION, PIID_LIFT_REMEMBER_TEMP)), False
            ),
            boiling_reminder=_as_bool(
                raw.get((SIID_FUNCTION, PIID_BOILING_REMINDER)), True
            ),
            keep_warm_reminder=_as_bool(
                raw.get((SIID_FUNCTION, PIID_KEEP_WARM_REMINDER)), True
            ),
            no_disturb=_as_bool(raw.get((SIID_NO_DISTURB, PIID_NO_DISTURB)), False),
            extended_mode=_as_str(raw.get((SIID_FUNCTION, PIID_EXTENDED_MODE)), ""),
            heat_mode=_as_str(raw.get((SIID_FUNCTION, PIID_HEAT_MODE)), ""),
            boil_mode=_as_str(raw.get((SIID_FUNCTION, PIID_BOIL_MODE)), ""),
            knob_sequence=_as_str(raw.get((SIID_KNOB, PIID_KNOB_SEQUENCE)), ""),
            presets=presets,
            scene_sequence=_as_str(raw.get((SIID_TIMING, PIID_SCENE_SEQUENCE)), ""),
            scenes=scenes,
            last_synced=datetime.now(timezone.utc),
        )
        self._config = cfg
        return cfg

    @staticmethod
    def _parse_knob_preset_raw(slot: int, piid: int, raw: str) -> KnobPreset:
        """Non-destructive baseline parser for knob preset strings (SIID 4)."""
        if not raw:
            return KnobPreset(slot=slot, piid=piid, raw_value="")

        parts = raw.split(",")
        target_temp: int | None = None
        keep_temp: int | None = None
        keep_time: int | None = None
        auto_keep = False
        name = ""
        extra: list[str] = []

        numeric_tokens: list[int] = []
        text_tokens: list[str] = []
        for token in parts:
            stripped = token.strip()
            if not stripped:
                extra.append(token)
                continue
            try:
                numeric_tokens.append(int(stripped))
            except ValueError:
                text_tokens.append(stripped)

        if text_tokens:
            name = text_tokens[0]
            if len(text_tokens) > 1:
                extra.extend(text_tokens[1:])

        if len(numeric_tokens) >= 1:
            target_temp = numeric_tokens[0]
        if len(numeric_tokens) >= 2:
            if numeric_tokens[1] in (0, 1) and len(numeric_tokens) >= 3:
                auto_keep = bool(numeric_tokens[1])
                keep_temp = numeric_tokens[2]
                if len(numeric_tokens) >= 4:
                    keep_time = numeric_tokens[3]
                if len(numeric_tokens) > 4:
                    extra.extend(str(x) for x in numeric_tokens[4:])
            else:
                keep_temp = numeric_tokens[1]
                auto_keep = True
                if len(numeric_tokens) >= 3:
                    keep_time = numeric_tokens[2]
                if len(numeric_tokens) > 3:
                    extra.extend(str(x) for x in numeric_tokens[3:])

        return KnobPreset(
            slot=slot,
            piid=piid,
            raw_value=raw,
            name=name,
            target_temp=target_temp,
            keep_warm_temp=keep_temp,
            keep_warm_time=keep_time,
            auto_keep_warm=auto_keep,
            extra_fields=extra,
        )

    async def set_boolean_setting(self, siid: int, piid: int, value: bool) -> bool:
        """Write a single boolean configuration property and verify success."""
        results = await self._miot.set_properties([(siid, piid, bool(value))], retries=1)
        return bool(results and results[0].ok)

