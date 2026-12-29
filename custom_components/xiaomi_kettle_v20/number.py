"""Number platform for Xiaomi Smart Kettle 2 Pro."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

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
    PIID_BOIL_MODE,
    PIID_HEAT_MODE,
    PIID_KEEP_WARM_TEMP,
    PIID_KEEP_WARM_TIME,
    PIID_TARGET_TEMP,
    SIID_FUNCTION,
    SIID_KETTLE,
    TEMP_BOIL_CELSIUS,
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
        """Write integer value and sync composite boil-mode / heat-mode strings."""
        int_val = int(round(value))
        live = self._runtime.device.live

        t_temp = int_val if self.entity_description.key == "target_temperature" else live.target_temperature
        k_temp = int_val if self.entity_description.key == "keep_warm_temperature" else live.keep_warm_temperature
        k_time = int_val if self.entity_description.key == "keep_warm_duration" else live.keep_warm_time
        auto_flag = 1 if live.auto_keep_warm else 0

        heat_t = t_temp if t_temp < TEMP_BOIL_CELSIUS else k_temp
        writes: list[tuple[int, int, Any]] = [
            (self.entity_description.siid, self.entity_description.piid, int_val),
            (SIID_FUNCTION, PIID_HEAT_MODE, f"{heat_t},{auto_flag},{k_temp},{k_time}"),
            (SIID_FUNCTION, PIID_BOIL_MODE, f"{TEMP_BOIL_CELSIUS},{auto_flag},{k_temp},{k_time}"),
        ]

        results = await self._runtime.device.miot.set_properties(writes, retries=1)
        await self._runtime.coordinator.async_refresh_all()
        if not results or not results[0].ok:
            raise HomeAssistantError(
                f"Device rejected {self.entity_description.key}={int_val}"
            )
