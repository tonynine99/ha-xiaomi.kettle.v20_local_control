"""Number platform for Xiaomi Smart Kettle 2 Pro."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.number import (
    NumberDeviceClass,
    NumberEntity,
    NumberEntityDescription,
    NumberMode,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfTemperature, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import KettleRuntimeData
from .const import (
    DOMAIN,
    KEEP_WARM_TEMP_MAX,
    KEEP_WARM_TEMP_MIN,
    KEEP_WARM_TIME_MAX,
    KEEP_WARM_TIME_MIN,
    PIID_KEEP_WARM_TEMP,
    PIID_KEEP_WARM_TIME,
    PIID_TARGET_TEMP,
    SIID_FUNCTION,
    SIID_KETTLE,
    TEMP_MAX_CELSIUS,
    TEMP_MIN_CELSIUS,
)
from .entity import KettleBaseEntity

@dataclass(frozen=True, kw_only=True)
class KettleNumberDescription(NumberEntityDescription):
    """Describes a Xiaomi Kettle number entity."""

    siid: int
    piid: int
    value_fn: Callable[[KettleRuntimeData], float | None]

NUMBERS: tuple[KettleNumberDescription, ...] = (
    KettleNumberDescription(
        key="target_temperature",
        translation_key="target_temperature",
        device_class=NumberDeviceClass.TEMPERATURE,
        icon="mdi:thermometer",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        native_min_value=TEMP_MIN_CELSIUS,
        native_max_value=TEMP_MAX_CELSIUS,
        native_step=1,
        mode=NumberMode.BOX,
        siid=SIID_KETTLE,
        piid=PIID_TARGET_TEMP,
        value_fn=lambda rt: float(rt.device.live.target_temperature),
    ),
    KettleNumberDescription(
        key="keep_warm_temperature",
        translation_key="keep_warm_temperature",
        device_class=NumberDeviceClass.TEMPERATURE,
        icon="mdi:thermometer-check",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        native_min_value=KEEP_WARM_TEMP_MIN,
        native_max_value=KEEP_WARM_TEMP_MAX,
        native_step=1,
        mode=NumberMode.BOX,
        siid=SIID_KETTLE,
        piid=PIID_KEEP_WARM_TEMP,
        value_fn=lambda rt: float(rt.device.live.keep_warm_temperature),
    ),
    KettleNumberDescription(
        key="keep_warm_duration",
        translation_key="keep_warm_duration",
        device_class=NumberDeviceClass.DURATION,
        icon="mdi:timer-outline",
        native_unit_of_measurement=UnitOfTime.MINUTES,
        native_min_value=KEEP_WARM_TIME_MIN,
        native_max_value=KEEP_WARM_TIME_MAX,
        native_step=15,
        mode=NumberMode.BOX,
        siid=SIID_FUNCTION,
        piid=PIID_KEEP_WARM_TIME,
        value_fn=lambda rt: float(rt.device.live.keep_warm_time),
    ),
)

async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Xiaomi Kettle number entities."""
    runtime: KettleRuntimeData = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(KettleNumberEntity(runtime, desc) for desc in NUMBERS)

class KettleNumberEntity(KettleBaseEntity, NumberEntity):
    """Representation of a Xiaomi Kettle numeric control."""

    entity_description: KettleNumberDescription

    def __init__(
        self, runtime: KettleRuntimeData, description: KettleNumberDescription
    ) -> None:
        super().__init__(runtime, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> float | None:
        """Return current numeric parameter."""
        return self.entity_description.value_fn(self._runtime)

    async def async_set_native_value(self, value: float) -> None:
        """Write integer value and apply optimistic state immediately."""
        int_val = int(round(value))
        results = await self._runtime.device.miot.set_properties(
            [(self.entity_description.siid, self.entity_description.piid, int_val)],
            retries=1,
        )
        if not results or not results[0].ok:
            raise HomeAssistantError(
                f"Device rejected {self.entity_description.key}={int_val}"
            )

        live = self._runtime.device.live
        if self.entity_description.key == "target_temperature":
            live.target_temperature = int_val
        elif self.entity_description.key == "keep_warm_temperature":
            live.keep_warm_temperature = int_val
        elif self.entity_description.key == "keep_warm_duration":
            live.keep_warm_time = int_val

        self.async_write_ha_state()
        await self._runtime.coordinator.async_request_refresh()
