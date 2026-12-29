"""Switch platform for Xiaomi Smart Kettle 2 Pro."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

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
class KettleSwitchDescription(SwitchEntityDescription):
    """Describes a Xiaomi Kettle switch entity."""

    is_on_fn: Callable[[KettleRuntimeData], bool]
    turn_on_fn: Callable[[KettleRuntimeData], Awaitable[bool]]
    turn_off_fn: Callable[[KettleRuntimeData], Awaitable[bool]]

async def _power_turn_on(rt: KettleRuntimeData) -> bool:
    """Safely start boiling (with keep-warm if enabled) via CommandEngine."""
    mode = (
        OperatingMode.BOIL_WITH_KEEP
        if rt.device.live.auto_keep_warm
        else OperatingMode.BOIL
    )
    res = await rt.commands.execute_heating(
        CommandRequest(
            mode=mode,
            target_temp=TEMP_BOIL_CELSIUS,
            keep_warm_temp=rt.device.live.keep_warm_temperature,
            keep_warm_time=rt.device.live.keep_warm_time,
            source="switch.power",
        )
    )
    if not res.success:
        raise HomeAssistantError(res.error or "Failed to start kettle")
    return True

async def _power_turn_off(rt: KettleRuntimeData) -> bool:
    """Safely stop active heating via confirmed stop-work action."""
    res = await rt.commands.execute_stop(source="switch.power")
    if not res.success:
        raise HomeAssistantError(res.error or "Failed to stop kettle")
    return True

SWITCHES: tuple[KettleSwitchDescription, ...] = (
    KettleSwitchDescription(
        key="power",
        translation_key="power",
        device_class=SwitchDeviceClass.SWITCH,
        icon="mdi:power",
        is_on_fn=lambda rt: rt.device.live.is_active,
        turn_on_fn=_power_turn_on,
        turn_off_fn=_power_turn_off,
    ),
    KettleSwitchDescription(
        key="auto_keep_warm",
        translation_key="auto_keep_warm",
        icon="mdi:heat-wave",
        is_on_fn=lambda rt: rt.device.live.auto_keep_warm,
        turn_on_fn=lambda rt: rt.device.set_boolean_setting(
            SIID_KETTLE, PIID_AUTO_KEEP_WARM, True
        ),
        turn_off_fn=lambda rt: rt.device.set_boolean_setting(
            SIID_KETTLE, PIID_AUTO_KEEP_WARM, False
        ),
    ),
    KettleSwitchDescription(
        key="no_disturb",
        translation_key="no_disturb",
        icon="mdi:volume-off",
        entity_category=EntityCategory.CONFIG,
        is_on_fn=lambda rt: rt.device.config.no_disturb,
        turn_on_fn=lambda rt: rt.device.set_boolean_setting(
            SIID_NO_DISTURB, PIID_NO_DISTURB, True
        ),
        turn_off_fn=lambda rt: rt.device.set_boolean_setting(
            SIID_NO_DISTURB, PIID_NO_DISTURB, False
        ),
    ),
    KettleSwitchDescription(
        key="custom_knob_temp",
        translation_key="custom_knob_temp",
        icon="mdi:knob",
        entity_category=EntityCategory.CONFIG,
        is_on_fn=lambda rt: rt.device.config.custom_knob_temp,
        turn_on_fn=lambda rt: rt.device.set_boolean_setting(
            SIID_FUNCTION, PIID_CUSTOM_KNOB_TEMP, True
        ),
        turn_off_fn=lambda rt: rt.device.set_boolean_setting(
            SIID_FUNCTION, PIID_CUSTOM_KNOB_TEMP, False
        ),
    ),
    KettleSwitchDescription(
        key="lift_remember_temp",
        translation_key="lift_remember_temp",
        icon="mdi:kettle-alert-outline",
        entity_category=EntityCategory.CONFIG,
        is_on_fn=lambda rt: rt.device.config.lift_remember_temp,
        turn_on_fn=lambda rt: rt.device.set_boolean_setting(
            SIID_FUNCTION, PIID_LIFT_REMEMBER_TEMP, True
        ),
        turn_off_fn=lambda rt: rt.device.set_boolean_setting(
            SIID_FUNCTION, PIID_LIFT_REMEMBER_TEMP, False
        ),
    ),
    KettleSwitchDescription(
        key="boiling_reminder",
        translation_key="boiling_reminder",
        icon="mdi:bell-ring-outline",
        entity_category=EntityCategory.CONFIG,
        is_on_fn=lambda rt: rt.device.config.boiling_reminder,
        turn_on_fn=lambda rt: rt.device.set_boolean_setting(
            SIID_FUNCTION, PIID_BOILING_REMINDER, True
        ),
        turn_off_fn=lambda rt: rt.device.set_boolean_setting(
            SIID_FUNCTION, PIID_BOILING_REMINDER, False
        ),
    ),
    KettleSwitchDescription(
        key="keep_warm_reminder",
        translation_key="keep_warm_reminder",
        icon="mdi:bell-outline",
        entity_category=EntityCategory.CONFIG,
        is_on_fn=lambda rt: rt.device.config.keep_warm_reminder,
        turn_on_fn=lambda rt: rt.device.set_boolean_setting(
            SIID_FUNCTION, PIID_KEEP_WARM_REMINDER, True
        ),
        turn_off_fn=lambda rt: rt.device.set_boolean_setting(
            SIID_FUNCTION, PIID_KEEP_WARM_REMINDER, False
        ),
    ),
)

async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Xiaomi Kettle switch entities."""
    runtime: KettleRuntimeData = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(KettleSwitchEntity(runtime, desc) for desc in SWITCHES)

class KettleSwitchEntity(KettleBaseEntity, SwitchEntity):
    """Representation of a Xiaomi Kettle switch."""

    entity_description: KettleSwitchDescription

    def __init__(
        self, runtime: KettleRuntimeData, description: KettleSwitchDescription
    ) -> None:
        super().__init__(runtime, description.key)
        self.entity_description = description

    @property
    def is_on(self) -> bool:
        """Return True if switch is on."""
        return self.entity_description.is_on_fn(self._runtime)

    async def async_turn_on(self, **kwargs: object) -> None:
        """Turn the switch on."""
        ok = await self.entity_description.turn_on_fn(self._runtime)
        await self._runtime.coordinator.async_refresh_all()
        if not ok:
            raise HomeAssistantError(f"Failed to turn on {self.entity_description.key}")

    async def async_turn_off(self, **kwargs: object) -> None:
        """Turn the switch off."""
        ok = await self.entity_description.turn_off_fn(self._runtime)
        await self._runtime.coordinator.async_refresh_all()
        if not ok:
            raise HomeAssistantError(f"Failed to turn off {self.entity_description.key}")
