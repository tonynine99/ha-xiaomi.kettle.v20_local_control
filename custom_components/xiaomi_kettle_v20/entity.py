"""Base entity class for Xiaomi Smart Kettle 2 Pro."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import KettleRuntimeData
from .const import DOMAIN
from .coordinator import KettleUpdateCoordinator


class KettleBaseEntity(CoordinatorEntity[KettleUpdateCoordinator]):
    """Base entity binding all platforms to a single HA device card."""

    _attr_has_entity_name = True

    def __init__(self, runtime: KettleRuntimeData, key: str) -> None:
        super().__init__(runtime.coordinator)
        self._runtime = runtime
        self._attr_unique_id = f"{runtime.entry.entry_id}_{key}"

        identity = runtime.device.identity
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, runtime.entry.entry_id)},
            name=runtime.entry.title,
            manufacturer="Xiaomi",
            model=identity.model or "xiaomi.kettle.v20",
            sw_version=identity.firmware or None,
            hw_version=identity.hardware or None,
        )
