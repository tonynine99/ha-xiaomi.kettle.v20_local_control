"""Base entity class for Xiaomi Smart Kettle 2 Pro."""

from __future__ import annotations

from homeassistant.helpers.device_registry import CONNECTION_NETWORK_MAC, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import KettleRuntimeData
from .const import CONFIRMED_MODEL, DOMAIN
from .coordinator import KettleDataUpdateCoordinator

class KettleBaseEntity(CoordinatorEntity[KettleDataUpdateCoordinator]):
    """Common base entity wired to KettleDataUpdateCoordinator."""

    _attr_has_entity_name = True

    def __init__(self, runtime: KettleRuntimeData, key: str) -> None:
        super().__init__(runtime.coordinator)
        self._runtime = runtime
        entry_uid = runtime.entry.unique_id or runtime.entry.entry_id
        self._attr_unique_id = f"{entry_uid}_{key}"

    @property
    def device_info(self) -> DeviceInfo:
        """Return device registry metadata matching reference design."""
        identity = self._runtime.device.identity
        entry_uid = self._runtime.entry.unique_id or runtime.entry.entry_id
        connections = (
            {(CONNECTION_NETWORK_MAC, identity.mac)} if identity.mac else set()
        )
        raw_model = identity.model or CONFIRMED_MODEL
        hw_platform = f"Xiaomi • {identity.hardware}" if identity.hardware else "Xiaomi"

        return DeviceInfo(
            identifiers={(DOMAIN, entry_uid)},
            connections=connections,
            name=self._runtime.entry.title,
            manufacturer="TN9",
            model=f"Smart Kettle 2 Pro ({raw_model}) • Local",
            sw_version=identity.firmware or None,
            hw_version=hw_platform,
            configuration_url="https://github.com",
        )
