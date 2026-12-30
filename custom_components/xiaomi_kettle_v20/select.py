"""Select platform for Xiaomi Smart Kettle 2 Pro operating modes and presets."""

from __future__ import annotations

import time

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import KettleRuntimeData
from .const import (
    DOMAIN,
    KNOB_PRESET_COUNT,
    OperatingMode,
    PIID_KEEP_WARM_TEMP,
    PIID_TARGET_MODE,
    PIID_TARGET_TEMP,
    SIID_FUNCTION,
    SIID_KETTLE,
    TargetMode,
)
from .entity import KettleBaseEntity
from .models import CommandRequest

TARGET_MODE_MAP: dict[str, int] = {
    "heating": int(TargetMode.HEATING),
    "boiling": int(TargetMode.BOILING),
    "extended_1": int(TargetMode.EXTENDED_1),
    "extended_2": int(TargetMode.EXTENDED_2),
    "extended_3": int(TargetMode.EXTENDED_3),
    "extended_4": int(TargetMode.EXTENDED_4),
    "extended_5": int(TargetMode.EXTENDED_5),
    "extended_6": int(TargetMode.EXTENDED_6),
}
REVERSE_TARGET_MODE_MAP: dict[int, str] = {v: k for k, v in TARGET_MODE_MAP.items()}

FACTORY_PRESET_LABELS: dict[str, tuple[str, str]] = {
    "泡奶": ("🍼 Milk", "🍼 Молоко"),
    "蜂蜜": ("🍯 Honey", "🍯 Мёд"),
    "煮茶": ("🍵 Tea", "🍵 Чай"),
    "咖啡": ("☕ Coffee", "☕ Кофе"),
}

def localize_preset_name(raw_name: str, slot: int, lang: str) -> str:
    """Translate known factory Chinese preset names to clean EN/RU labels."""
    is_ru = lang.lower().startswith("ru")
    cleaned = raw_name.strip()
    if cleaned in FACTORY_PRESET_LABELS:
        en_label, ru_label = FACTORY_PRESET_LABELS[cleaned]
        return ru_label if is_ru else en_label
    if cleaned:
        return cleaned
    return f"Пресет {slot}" if is_ru else f"Preset {slot}"

async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Xiaomi Kettle select entities."""
    runtime: KettleRuntimeData = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        [
            KettleOperatingModeSelect(runtime),
            KettleTargetModeSelect(runtime),
            KettleExtendedPresetSelect(runtime),
        ]
    )

class KettleOperatingModeSelect(KettleBaseEntity, SelectEntity):
    """High-level operating mode selector backed by CommandEngine."""

    _attr_translation_key = "operating_mode"
    _attr_icon = "mdi:kettle-steam-outline"
    _attr_options = [mode.value for mode in OperatingMode]

    def __init__(self, runtime: KettleRuntimeData) -> None:
        super().__init__(runtime, "operating_mode")

    @property
    def current_option(self) -> str | None:
        """Return currently active logical operating mode."""
        return self._runtime.device.live.derived_operating_mode.value

    async def async_select_option(self, option: str) -> None:
        """Execute selected operating mode safely."""
        mode = OperatingMode(option)
        if mode == OperatingMode.IDLE:
            res = await self._runtime.commands.execute_stop(source="select.operating_mode")
        else:
            live = self._runtime.device.live
            target = (
                99
                if mode in (OperatingMode.BOIL, OperatingMode.BOIL_WITH_KEEP)
                else live.target_temperature
            )
            if target >= 99 and mode in (OperatingMode.WARM, OperatingMode.WARM_WITH_KEEP):
                target = live.keep_warm_temperature
            res = await self._runtime.commands.execute_heating(
                CommandRequest(
                    mode=mode,
                    target_temp=target,
                    keep_warm_temp=live.keep_warm_temperature,
                    keep_warm_time=live.keep_warm_time,
                    source="select.operating_mode",
                )
            )
        await self._runtime.coordinator.async_request_refresh()
        if not res.success:
            raise HomeAssistantError(res.error or f"Failed to select mode {option}")
class KettleTargetModeSelect(KettleBaseEntity, SelectEntity):
    """Low-level hardware target-mode selector (disabled by default in UI)."""

    _attr_translation_key = "target_mode"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_entity_registry_enabled_default = False
    _attr_options = list(TARGET_MODE_MAP.keys())

    def __init__(self, runtime: KettleRuntimeData) -> None:
        super().__init__(runtime, "target_mode_select")

    @property
    def current_option(self) -> str | None:
        """Return mapped hardware target mode."""
        raw_val = self._runtime.device.live.target_mode
        return REVERSE_TARGET_MODE_MAP.get(raw_val)

    async def async_select_option(self, option: str) -> None:
        """Write target-mode integer value to device."""
        mode_val = TARGET_MODE_MAP[option]
        results = await self._runtime.device.miot.set_properties(
            [(SIID_FUNCTION, PIID_TARGET_MODE, mode_val)], retries=1
        )
        if not results or not results[0].ok:
            raise HomeAssistantError(f"Failed to set target_mode to {option}")
        self.async_write_ha_state()

class KettleExtendedPresetSelect(KettleBaseEntity, SelectEntity):
    """Dynamic selector for configured physical knob presets (SIID 4)."""

    _attr_translation_key = "active_extended_preset"
    _attr_icon = "mdi:knob"

    def __init__(self, runtime: KettleRuntimeData) -> None:
        super().__init__(runtime, "active_extended_preset")
        self._selected_slot: int | None = None
        self._was_active: bool = False
        self._optimistic_until: float = 0.0

    def _lang(self) -> str:
        return getattr(self._runtime.coordinator.hass.config, "language", "en")

    def _none_label(self) -> str:
        return "Не выбран" if self._lang().lower().startswith("ru") else "Not selected"

    def _slot_label(self, slot: int) -> str | None:
        preset = self._runtime.device.config.presets.get(slot)
        if not preset or not preset.target_temp or preset.target_temp <= 0:
            return None
        name = localize_preset_name(preset.name, slot, self._lang())
        return f"{slot}: {name} ({preset.target_temp}°C)"

    def _match_slot_by_temp(self, temp: int) -> int | None:
        for slot in range(1, KNOB_PRESET_COUNT + 1):
            preset = self._runtime.device.config.presets.get(slot)
            if preset and preset.target_temp == temp and temp > 0:
                return slot
        return None

    @property
    def options(self) -> list[str]:
        """Return 'Not selected' plus only configured knob preset slots."""
        items: list[str] = [self._none_label()]
        for slot in range(1, KNOB_PRESET_COUNT + 1):
            label = self._slot_label(slot)
            if label is not None:
                items.append(label)
        return items

    @property
    def current_option(self) -> str | None:
        """Return active preset with immediate UI update and safe resume on base return."""
        live = self._runtime.device.live
        now = time.monotonic()

        if live.is_active:
            self._was_active = True
        elif self._was_active:
            self._was_active = False
            self._selected_slot = None
            self._optimistic_until = 0.0

        if self._selected_slot is not None:
            preset = self._runtime.device.config.presets.get(self._selected_slot)
            if preset and preset.target_temp is not None:
                if now < self._optimistic_until or (
                    live.target_temperature == preset.target_temp
                    and live.keep_warm_temperature == preset.target_temp
                ):
                    label = self._slot_label(self._selected_slot)
                    if label is not None:
                        return label
            self._selected_slot = None

        if (
            live.is_active
            and live.target_temperature < 99
            and live.auto_keep_warm
        ):
            matched_slot = self._match_slot_by_temp(live.keep_warm_temperature)
            if matched_slot is not None:
                label = self._slot_label(matched_slot)
                if label is not None:
                    self._selected_slot = matched_slot
                    return label

        if now >= self._optimistic_until:
            t_mode = live.target_mode
            if 10 <= t_mode <= 15:
                slot = t_mode - 9
                label = self._slot_label(slot)
                if label is not None:
                    self._selected_slot = slot
                    return label

        return self._none_label()

    async def async_select_option(self, option: str) -> None:
        """Write optimistic UI state before UDP packet so consecutive clicks take 0.0s."""
        live = self._runtime.device.live

        if option == self._none_label():
            self._selected_slot = None
            self._was_active = False
            self._optimistic_until = time.monotonic() + 8.0
            self.async_write_ha_state()
            results = await self._runtime.device.miot.set_properties(
                [(SIID_FUNCTION, PIID_TARGET_MODE, int(TargetMode.HEATING))], retries=1
            )
            if not results or not results[0].ok:
                raise HomeAssistantError("Failed to reset knob preset selection")
            return

        try:
            slot = int(option.split(":", 1)[0].strip())
        except (ValueError, IndexError) as err:
            raise HomeAssistantError(f"Invalid preset option: {option}") from err

        preset = self._runtime.device.config.presets.get(slot)
        writes: list[tuple[int, int, int]] = []
        if preset and preset.target_temp is not None and preset.target_temp > 0:
            writes.append((SIID_KETTLE, PIID_TARGET_TEMP, preset.target_temp))
            writes.append((SIID_KETTLE, PIID_KEEP_WARM_TEMP, preset.target_temp))
            live.target_temperature = preset.target_temp
            live.keep_warm_temperature = preset.target_temp

        self._selected_slot = slot
        self._was_active = live.is_active
        self._optimistic_until = time.monotonic() + 8.0
        self.async_write_ha_state()

        if writes:
            results = await self._runtime.device.miot.set_properties(writes, retries=1)
            if not results or any(not r.ok for r in results):
                raise HomeAssistantError(f"Failed to activate knob preset {option}")
