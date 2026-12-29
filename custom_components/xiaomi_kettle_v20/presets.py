"""Knob preset management subsystem for Xiaomi Smart Kettle 2 Pro (SIID 4)."""

from __future__ import annotations

import logging
from typing import Any

from .const import (
    DEFAULT_KEEP_WARM_TEMP,
    DEFAULT_KEEP_WARM_TIME,
    KEEP_WARM_TEMP_MAX,
    KEEP_WARM_TEMP_MIN,
    KEEP_WARM_TIME_MAX,
    KEEP_WARM_TIME_MIN,
    KNOB_PIIDS,
    KNOB_PRESET_COUNT,
    SIID_KNOB,
    TEMP_MAX_CELSIUS,
    TEMP_MIN_CELSIUS,
)
from .device import KettleDevice
from .models import KnobPreset

_LOGGER = logging.getLogger(__name__)


class PresetValidationError(ValueError):
    """Raised when knob preset parameters or slot index are invalid."""


def validate_slot(slot: int) -> int:
    """Ensure knob preset slot is within 1..6."""
    if not isinstance(slot, int) or not (1 <= slot <= KNOB_PRESET_COUNT):
        raise PresetValidationError(
            f"Preset slot must be between 1 and {KNOB_PRESET_COUNT}, got {slot}"
        )
    return slot


def serialize_knob_preset(preset: KnobPreset) -> str:
    """Serialize a KnobPreset back to device string while preserving extra fields."""
    if preset.target_temp is None:
        if preset.raw_value:
            return preset.raw_value
        raise PresetValidationError("Cannot serialize preset without target temperature")

    if not (TEMP_MIN_CELSIUS <= preset.target_temp <= TEMP_MAX_CELSIUS):
        raise PresetValidationError(
            f"Preset target temperature {preset.target_temp} °C out of range "
            f"({TEMP_MIN_CELSIUS}..{TEMP_MAX_CELSIUS} °C)"
        )

    keep_temp = (
        preset.keep_warm_temp
        if preset.keep_warm_temp is not None
        else DEFAULT_KEEP_WARM_TEMP
    )
    if not (KEEP_WARM_TEMP_MIN <= keep_temp <= KEEP_WARM_TEMP_MAX):
        raise PresetValidationError(
            f"Preset keep-warm temp {keep_temp} °C out of range "
            f"({KEEP_WARM_TEMP_MIN}..{KEEP_WARM_TEMP_MAX} °C)"
        )

    keep_time = (
        preset.keep_warm_time
        if preset.keep_warm_time is not None
        else DEFAULT_KEEP_WARM_TIME
    )
    if not (KEEP_WARM_TIME_MIN <= keep_time <= KEEP_WARM_TIME_MAX):
        raise PresetValidationError(
            f"Preset keep-warm time {keep_time} min out of range "
            f"({KEEP_WARM_TIME_MIN}..{KEEP_WARM_TIME_MAX} min)"
        )

    clean_name = preset.name.replace(",", " ").strip()
    auto_flag = 1 if preset.auto_keep_warm else 0

    tokens: list[str] = []
    if clean_name:
        tokens.append(clean_name)
    tokens.extend(
        [
            str(preset.target_temp),
            str(auto_flag),
            str(keep_temp),
            str(keep_time),
        ]
    )
    if preset.extra_fields:
        tokens.extend(str(field) for field in preset.extra_fields)

    return ",".join(tokens)
class PresetManager:
    """Manages reading, validating, updating, and restoring knob presets."""

    def __init__(self, device: KettleDevice) -> None:
        self._device = device
        self._snapshot: dict[int, str] = {}

    @property
    def presets(self) -> dict[int, KnobPreset]:
        """Return currently cached knob presets."""
        return self._device.config.presets

    @property
    def sequence(self) -> str:
        """Return read-only knob sequence string (SIID 4, PIID 1)."""
        return self._device.config.knob_sequence

    def take_snapshot(self) -> dict[int, str]:
        """Capture current raw preset strings for safe rollback/backup."""
        self._snapshot = {
            slot: preset.raw_value
            for slot, preset in self._device.config.presets.items()
        }
        return dict(self._snapshot)

    def get_preset(self, slot: int) -> KnobPreset | None:
        """Return parsed KnobPreset for slot 1..6."""
        validate_slot(slot)
        return self._device.config.presets.get(slot)

    async def update_preset(
        self,
        slot: int,
        *,
        target_temp: int,
        name: str | None = None,
        auto_keep_warm: bool | None = None,
        keep_warm_temp: int | None = None,
        keep_warm_time: int | None = None,
    ) -> KnobPreset:
        """Validate and write a single knob preset slot without altering knob-sequence."""
        validate_slot(slot)
        piid = KNOB_PIIDS[slot - 1]
        existing = self._device.config.presets.get(slot)

        if not self._snapshot and self._device.config.presets:
            self.take_snapshot()

        updated = KnobPreset(
            slot=slot,
            piid=piid,
            raw_value=existing.raw_value if existing else "",
            name=name if name is not None else (existing.name if existing else ""),
            target_temp=target_temp,
            keep_warm_temp=(
                keep_warm_temp
                if keep_warm_temp is not None
                else (existing.keep_warm_temp if existing else DEFAULT_KEEP_WARM_TEMP)
            ),
            keep_warm_time=(
                keep_warm_time
                if keep_warm_time is not None
                else (existing.keep_warm_time if existing else DEFAULT_KEEP_WARM_TIME)
            ),
            auto_keep_warm=(
                auto_keep_warm
                if auto_keep_warm is not None
                else (existing.auto_keep_warm if existing else False)
            ),
            extra_fields=list(existing.extra_fields) if existing else [],
        )

        serialized = serialize_knob_preset(updated)
        results = await self._device.miot.set_properties(
            [(SIID_KNOB, piid, serialized)], retries=1
        )
        if not results or not results[0].ok:
            code = results[0].code if results else -1
            raise RuntimeError(f"Device rejected knob slot {slot} write with code {code}")

        await self._device.poll_config_state()
        return self._device.config.presets[slot]

    async def restore_snapshot(self, backup: dict[int, str] | None = None) -> bool:
        """Restore previously captured raw preset strings to the device."""
        source = backup if backup is not None else self._snapshot
        if not source:
            raise PresetValidationError("No preset backup snapshot available to restore")

        writes: list[tuple[int, int, Any]] = []
        for slot, raw_str in sorted(source.items()):
            validate_slot(slot)
            if not isinstance(raw_str, str):
                raise PresetValidationError(f"Invalid raw string for slot {slot}")
            piid = KNOB_PIIDS[slot - 1]
            writes.append((SIID_KNOB, piid, raw_str))

        results = await self._device.miot.set_properties(writes, retries=1)
        await self._device.poll_config_state()
        return all(res.ok for res in results)
