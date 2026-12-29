"""The Xiaomi Smart Kettle 2 Pro (xiaomi.kettle.v20) local integration."""

from __future__ import annotations

from dataclasses import dataclass
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_NAME, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady

from .commands import CommandEngine
from .const import CONF_TOKEN, DEFAULT_PORT, DOMAIN
from .coordinator import KettleUpdateCoordinator
from .device import KettleDevice, UnsupportedModelError
from .diagnostics import KettleDiagnosticEngine
from .events import KettleEventManager
from .miot import MiotClient
from .presets import PresetManager
from .protocol import InvalidTokenError
from .repairs import (
    ISSUE_AUTH_FAILED,
    ISSUE_DEVICE_UNAVAILABLE,
    ISSUE_MODEL_MISMATCH,
    clear_all_entry_issues,
    create_repair_issue,
)
from .services import async_register_services, async_unregister_services
from .transport import DeviceUnreachableError, MiioUdpTransport

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
    Platform.SWITCH,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.BUTTON,
]

@dataclass(slots=True)
class KettleRuntimeData:
    """Runtime container bound to a single ConfigEntry (supports multi-device)."""

    entry: ConfigEntry
    transport: MiioUdpTransport
    miot: MiotClient
    device: KettleDevice
    commands: CommandEngine
    presets: PresetManager
    events: KettleEventManager
    coordinator: KettleUpdateCoordinator
    diagnostics: KettleDiagnosticEngine

async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Xiaomi Smart Kettle 2 Pro from a config entry."""
    hass.data.setdefault(DOMAIN, {})

    host: str = entry.data[CONF_HOST]
    token: str = entry.data[CONF_TOKEN]
    title: str = entry.data.get(CONF_NAME, entry.title)

    try:
        transport = MiioUdpTransport(host=host, token=token, port=DEFAULT_PORT)
    except InvalidTokenError as err:
        create_repair_issue(
            hass,
            entry.entry_id,
            ISSUE_AUTH_FAILED,
            translation_key="auth_failed",
            translation_placeholders={"host": host},
        )
        raise ConfigEntryAuthFailed("Invalid token format") from err

    miot = MiotClient(transport)
    device = KettleDevice(miot)
    try:
        await device.identify(strict_model=True)
    except InvalidTokenError as err:
        create_repair_issue(
            hass,
            entry.entry_id,
            ISSUE_AUTH_FAILED,
            translation_key="auth_failed",
            translation_placeholders={"host": host},
        )
        raise ConfigEntryAuthFailed("Device rejected token") from err
    except UnsupportedModelError as err:
        create_repair_issue(
            hass,
            entry.entry_id,
            ISSUE_MODEL_MISMATCH,
            translation_key="model_mismatch",
            translation_placeholders={"model": device.identity.model},
        )
        raise ConfigEntryNotReady(str(err)) from err
    except DeviceUnreachableError as err:
        create_repair_issue(
            hass,
            entry.entry_id,
            ISSUE_DEVICE_UNAVAILABLE,
            translation_key="device_unavailable",
            translation_placeholders={"host": host},
        )
        raise ConfigEntryNotReady(str(err)) from err

    clear_all_entry_issues(hass, entry.entry_id)

    commands = CommandEngine(device)
    presets = PresetManager(device)
    events = KettleEventManager(hass, entry.entry_id, title)
    coordinator = KettleUpdateCoordinator(
        hass=hass,
        entry=entry,
        device=device,
        command_engine=commands,
        preset_manager=presets,
        event_manager=events,
    )
    diagnostics = KettleDiagnosticEngine(coordinator)

    await coordinator.async_config_entry_first_refresh()

    hass.data[DOMAIN][entry.entry_id] = KettleRuntimeData(
        entry=entry,
        transport=transport,
        miot=miot,
        device=device,
        commands=commands,
        presets=presets,
        events=events,
        coordinator=coordinator,
        diagnostics=diagnostics,
    )

    await async_register_services(hass)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    return True

async def _async_update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload config entry when options are updated."""
    await hass.config_entries.async_reload(entry.entry_id)

async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry cleanly."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        hass.data[DOMAIN].pop(entry.entry_id, None)
        if not hass.data[DOMAIN]:
            await async_unregister_services(hass)
    return unload_ok
