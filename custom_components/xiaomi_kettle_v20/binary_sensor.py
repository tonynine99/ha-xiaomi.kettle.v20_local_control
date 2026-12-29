"""Binary sensor platform for Xiaomi Smart Kettle 2 Pro."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import KettleRuntimeData
from .const import DOMAIN
from .entity import KettleBaseEntity


@dataclass(frozen=True, kw_only=True)
class KettleBinarySensorDescription(BinarySensorEntityDescription):
    """Describes a Xiaomi Kettle binary sensor entity."""

    is_on_fn: Callable[[KettleRuntimeData], bool]


BINARY_SENSORS: tuple[KettleBinarySensorDescription, ...] = (
    KettleBinarySensorDescription(
        key="device_connected",
        translation_key="device_connected",
        device_class=BinarySensorDeviceClass.CONNECTIVITY,
        entity_category=EntityCategory.DIAGNOSTIC,
        is_on_fn=lambda rt: rt.coordinator.last_update_success
        and rt.transport.is_handshaked,
    ),
    KettleBinarySensorDescription(
        key="heating",
        translation_key="heating",
        device_class=BinarySensorDeviceClass.HEAT,
        is_on_fn=lambda rt: rt.device.live.is_heating,
    ),
    KettleBinarySensorDescription(
        key="boiling",
        translation_key="boiling",
        device_class=BinarySensorDeviceClass.HEAT,
        is_on_fn=lambda rt: rt.device.live.is_boiling,
    ),
    KettleBinarySensorDescription(
        key="cooling",
        translation_key="cooling",
        is_on_fn=lambda rt: rt.device.live.is_cooling,
    ),
    KettleBinarySensorDescription(
        key="keeping_warm",
        translation_key="keeping_warm",
        device_class=BinarySensorDeviceClass.HEAT,
        is_on_fn=lambda rt: rt.device.live.is_keeping_warm,
    ),
    KettleBinarySensorDescription(
        key="kettle_lifted",
        translation_key="kettle_lifted",
        device_class=BinarySensorDeviceClass.PROBLEM,
        is_on_fn=lambda rt: rt.device.live.kettle_lifted,
    ),
    KettleBinarySensorDescription(
        key="hardware_fault",
        translation_key="hardware_fault",
        device_class=BinarySensorDeviceClass.PROBLEM,
        entity_category=EntityCategory.DIAGNOSTIC,
        is_on_fn=lambda rt: rt.device.live.has_fault,
    ),
    KettleBinarySensorDescription(
        key="command_pending",
        translation_key="command_pending",
        device_class=BinarySensorDeviceClass.RUNNING,
        entity_category=EntityCategory.DIAGNOSTIC,
        is_on_fn=lambda rt: rt.commands.is_pending,
    ),
    KettleBinarySensorDescription(
        key="diagnostic_warning",
        translation_key="diagnostic_warning",
        device_class=BinarySensorDeviceClass.PROBLEM,
        entity_category=EntityCategory.DIAGNOSTIC,
        is_on_fn=lambda rt: rt.diagnostics.has_warnings,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Xiaomi Kettle binary sensor entities."""
    runtime: KettleRuntimeData = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        KettleBinarySensorEntity(runtime, desc) for desc in BINARY_SENSORS
    )


class KettleBinarySensorEntity(KettleBaseEntity, BinarySensorEntity):
    """Representation of a Xiaomi Kettle binary sensor."""

    entity_description: KettleBinarySensorDescription

    def __init__(
        self, runtime: KettleRuntimeData, description: KettleBinarySensorDescription
    ) -> None:
        super().__init__(runtime, description.key)
        self.entity_description = description

    @property
    def is_on(self) -> bool:
        """Return True if binary sensor condition is active."""
        return self.entity_description.is_on_fn(self._runtime)
