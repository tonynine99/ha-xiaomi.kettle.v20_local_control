"""Switch platform for Xiaomi Smart Kettle 2 Pro."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.switch import (
    SwitchDeviceClass,
    SwitchEntity,
    SwitchEntityDescription,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import KettleRuntimeData
from .const import (
    DOMAIN,
    OperatingMode,
    PIID_AUTO_KEEP_WARM,
    PIID_BOILING_REMINDER,
    PIID_CUSTOM_KNOB_TEMP,
    PIID_KEEP_WARM_REMINDER,
    PIID_LIFT_REMEMBER_TEMP,
    PIID_NO_DISTURB,
    SIID_FUNCTION,
    SIID_KETTLE,
    SIID_NO_DISTURB,
    TEMP_BOIL_CELSIUS,
)
from .entity import KettleBaseEntity
from .models import CommandRequest


@dataclass(frozen=True, kw_only=True)
class KettleConfigSwitchDescription(SwitchEntityDescription):
    """Describes a boolean configuration switch backed by a single MIoT property."""

    siid: int
    piid: int
    is_on_fn: Callable[[KettleRuntimeData], bool]


CONFIG_SWITCHES: tuple[KettleConfigSwitchDescription, ...] = (
    KettleConfigSwitchDescription(
        key="auto_keep_warm",
        translation_key="auto_keep_warm",
        siid=SIID_KETTLE,
        piid=PIID_AUTO_KEEP_WARM,
        is_on_fn=lambda rt: rt.device.live.auto_keep_warm,
    ),
    KettleConfigSwitchDescription(
        key="no_disturb",
        translation_key="no_disturb",
        entity_category=EntityCategory.CONFIG,
        siid=SIID_NO_DISTURB,
        piid=PIID_NO_DISTURB,
        is_on_fn=lambda rt: rt.device.config.no_disturb,
    ),
    KettleConfigSwitchDescription(
        key="custom_knob_temp",
        translation_key="custom_knob_temp",
        entity_category=EntityCategory.CONFIG,
        siid=SIID_FUNCTION,
        piid=PIID_CUSTOM_KNOB_TEMP,
        is_on_fn=lambda rt: rt.device.config.custom_knob_temp,
    ),
    KettleConfigSwitchDescription(
        key="lift_remember_temp",
        translation_key="lift_remember_temp",
        entity_category=EntityCategory.CONFIG,
        siid=SIID_FUNCTION,
        piid=PIID_LIFT_REMEMBER_TEMP,
        is_on_fn=lambda rt: rt.device.config.lift_remember_temp,
    ),
    KettleConfigSwitchDescription(
        key="boiling_reminder",
        translation_key="boiling_reminder",
        entity_category=EntityCategory.CONFIG,
        siid=SIID_FUNCTION,
        piid=PIID_BOILING_REMINDER,
        is_on_fn=lambda rt: rt.device.config.boiling_reminder,
    ),
    KettleConfigSwitchDescription(
        key="keep_warm_reminder",
        translation_key="keep_warm_reminder",
        entity_category=EntityCategory.CONFIG,
        siid=SIID_FUNCTION,
        piid=PIID_KEEP_WARM_REMINDER,
        is_on_fn=lambda rt: rt.device.config.keep_warm_reminder,
    ),
)
async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Xiaomi Kettle switch entities."""
    runtime: KettleRuntimeData = hass.data[DOMAIN][entry.entry_id]
    entities: list[SwitchEntity] = [KettlePowerSwitch(runtime)]
    entities.extend(KettleConfigSwitch(runtime, desc) for desc in CONFIG_SWITCHES)
    async_add_entities(entities)


class KettlePowerSwitch(KettleBaseEntity, SwitchEntity):
    """Primary kettle power switch backed by safe CommandEngine boil/stop."""

    _attr_translation_key = "power"
    _attr_device_class = SwitchDeviceClass.SWITCH

    def __init__(self, runtime: KettleRuntimeData) -> None:
        super().__init__(runtime, "power")

    @property
    def is_on(self) -> bool:
        """Return True if kettle is actively heating, boiling, or keeping warm."""
        return self._runtime.device.live.is_active

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Start safe boil cycle (with keep-warm if currently enabled)."""
        live = self._runtime.device.live
        mode = (
            OperatingMode.BOIL_WITH_KEEP
            if live.auto_keep_warm
            else OperatingMode.BOIL
        )
        res = await self._runtime.commands.execute_heating(
            CommandRequest(
                mode=mode,
                target_temp=TEMP_BOIL_CELSIUS,
                keep_warm_temp=live.keep_warm_temperature,
                keep_warm_time=live.keep_warm_time,
                source="switch.power",
            )
        )
        await self._runtime.coordinator.async_request_refresh()
        if not res.success:
            raise HomeAssistantError(res.error or "Failed to start kettle")

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Stop active heating/keep-warm via confirmed SIID 3 / AIID 1 action."""
        res = await self._runtime.commands.execute_stop(source="switch.power")
        await self._runtime.coordinator.async_request_refresh()
        if not res.success:
            raise HomeAssistantError(res.error or "Failed to stop kettle")


class KettleConfigSwitch(KettleBaseEntity, SwitchEntity):
    """Boolean configuration switch for device settings."""

    entity_description: KettleConfigSwitchDescription

    def __init__(
        self, runtime: KettleRuntimeData, description: KettleConfigSwitchDescription
    ) -> None:
        super().__init__(runtime, description.key)
        self.entity_description = description

    @property
    def is_on(self) -> bool:
        """Return current boolean state."""
        return self.entity_description.is_on_fn(self._runtime)

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Enable boolean setting."""
        await self._async_set_value(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Disable boolean setting."""
        await self._async_set_value(False)

    async def _async_set_value(self, value: bool) -> None:
        ok = await self._runtime.device.set_boolean_setting(
            self.entity_description.siid,
            self.entity_description.piid,
            value,
        )
        await self._runtime.coordinator.async_refresh_all()
        if not ok:
            raise HomeAssistantError(
                f"Device rejected switch '{self.entity_description.key}' update"
            )
