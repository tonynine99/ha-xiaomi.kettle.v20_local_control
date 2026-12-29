"""Adaptive DataUpdateCoordinator for Xiaomi Smart Kettle 2 Pro."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .commands import CommandEngine
from .const import (
    BACKOFF_BASE_SECONDS,
    BACKOFF_MAX_SECONDS,
    CONF_SCAN_INTERVAL_ACTIVE,
    CONF_SCAN_INTERVAL_STANDBY,
    CONF_SCAN_INTERVAL_WARM,
    DEFAULT_POLL_ACTIVE,
    DEFAULT_POLL_STANDBY,
    DEFAULT_POLL_WARM,
    DOMAIN,
    KettleStatus,
)
from .device import KettleDevice
from .events import KettleEventManager
from .models import DeviceIdentity, KettleConfigState, KettleLiveState, ProtocolMetrics
from .presets import PresetManager
from .protocol import InvalidTokenError
from .transport import DeviceUnreachableError, TransportError

_LOGGER = logging.getLogger(__name__)

@dataclass(slots=True)
class KettleCoordinatorData:
    """Snapshot exposed to all Home Assistant entities."""

    identity: DeviceIdentity
    live: KettleLiveState
    config: KettleConfigState
    metrics: ProtocolMetrics

class KettleUpdateCoordinator(DataUpdateCoordinator[KettleCoordinatorData]):
    """Coordinates adaptive polling, state transitions, and config caching."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        device: KettleDevice,
        command_engine: CommandEngine,
        preset_manager: PresetManager,
        event_manager: KettleEventManager,
    ) -> None:
        self.entry = entry
        self.device = device
        self.command_engine = command_engine
        self.preset_manager = preset_manager
        self.event_manager = event_manager

        self._consecutive_failures = 0
        self._config_initialized = False

        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_{entry.entry_id}",
            update_interval=timedelta(seconds=self._standby_interval),
        )

    @property
    def _active_interval(self) -> int:
        return int(
            self.entry.options.get(CONF_SCAN_INTERVAL_ACTIVE, DEFAULT_POLL_ACTIVE)
        )

    @property
    def _warm_interval(self) -> int:
        return int(
            self.entry.options.get(CONF_SCAN_INTERVAL_WARM, DEFAULT_POLL_WARM)
        )

    @property
    def _standby_interval(self) -> int:
        return int(
            self.entry.options.get(CONF_SCAN_INTERVAL_STANDBY, DEFAULT_POLL_STANDBY)
        )
    def _adjust_polling_interval(self, status: KettleStatus | None) -> None:
        """Dynamically adjust polling cadence based on device operating state."""
        if self._consecutive_failures > 0:
            backoff = min(
                BACKOFF_MAX_SECONDS,
                BACKOFF_BASE_SECONDS * (2 ** min(self._consecutive_failures - 1, 5)),
            )
            self.update_interval = timedelta(seconds=backoff)
            return

        if status in (KettleStatus.HEATING, KettleStatus.BOILING):
            target = self._active_interval
        elif status == KettleStatus.KEEPING_WARM:
            target = self._warm_interval
        else:
            target = self._standby_interval

        self.update_interval = timedelta(seconds=max(2, target))

    async def _async_update_data(self) -> KettleCoordinatorData:
        """Fetch fast live telemetry and initial cached configuration."""
        try:
            if not self._config_initialized:
                await self.device.poll_config_state()
                self.preset_manager.take_snapshot()
                self._config_initialized = True

            live = await self.device.poll_live_state()
            self.event_manager.evaluate_transitions(live)

            self._consecutive_failures = 0
            self._adjust_polling_interval(live.status)

            return KettleCoordinatorData(
                identity=self.device.identity,
                live=live,
                config=self.device.config,
                metrics=self.device.miot.transport.metrics,
            )

        except InvalidTokenError as err:
            raise ConfigEntryAuthFailed(
                "Authentication failed: invalid 32-character device token"
            ) from err
        except (DeviceUnreachableError, TransportError) as err:
            self._consecutive_failures += 1
            self._adjust_polling_interval(None)
            raise UpdateFailed(f"Communication error with kettle: {err}") from err
        except Exception as err:
            self._consecutive_failures += 1
            self._adjust_polling_interval(None)
            raise UpdateFailed(f"Unexpected kettle polling error: {err}") from err

    async def async_refresh_all(self) -> None:
        """Force full refresh of both slow configuration and fast live state."""
        await self.device.poll_config_state()
        await self.async_request_refresh()
