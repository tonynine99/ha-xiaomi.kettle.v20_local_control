"""Button platform for Xiaomi Smart Kettle 2 Pro actions and diagnostics."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any

from homeassistant.components.button import (
    ButtonDeviceClass,
    ButtonEntity,
    ButtonEntityDescription,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import KettleRuntimeData
from .const import (
    DOMAIN,
    DiagnosticLevel,
    OperatingMode,
    TEMP_BOIL_CELSIUS,
)
from .entity import KettleBaseEntity
from .models import CommandRequest

@dataclass(frozen=True, kw_only=True)
class KettleButtonDescription(ButtonEntityDescription):
    """Describes a Xiaomi Kettle action or diagnostic button."""

    press_fn: Callable[[KettleRuntimeData], Awaitable[None]]

async def _run_heating_mode(rt: KettleRuntimeData, mode: OperatingMode) -> None:
    """Execute a heating mode using current target/keep-warm parameters."""
    live = rt.device.live
    target = (
        TEMP_BOIL_CELSIUS
        if mode in (OperatingMode.BOIL, OperatingMode.BOIL_WITH_KEEP)
        else live.target_temperature
    )
    if target >= TEMP_BOIL_CELSIUS and mode in (
        OperatingMode.WARM,
        OperatingMode.WARM_WITH_KEEP,
    ):
        target = live.keep_warm_temperature

    res = await rt.commands.execute_heating(
        CommandRequest(
            mode=mode,
            target_temp=target,
            keep_warm_temp=live.keep_warm_temperature,
            keep_warm_time=live.keep_warm_time,
            source=f"button.{mode.value}",
        )
    )
    await rt.coordinator.async_request_refresh()
    if not res.success:
        raise HomeAssistantError(res.error or f"Failed to start {mode.value}")

async def _run_stop(rt: KettleRuntimeData) -> None:
    """Execute confirmed stop-work action."""
    res = await rt.commands.execute_stop(source="button.stop")
    await rt.coordinator.async_request_refresh()
    if not res.success:
        raise HomeAssistantError(res.error or "Failed to stop kettle")

async def _run_diagnostics_only(rt: KettleRuntimeData) -> None:
    """Execute read-only diagnostics and refresh coordinator state."""
    await rt.diagnostics.run_diagnostics(
        level=DiagnosticLevel.READ_ONLY, mask_ip_address=True
    )
    await rt.coordinator.async_request_refresh()

async def _run_export_diagnostics(rt: KettleRuntimeData) -> None:
    """Run read-only diagnostics and write sanitized JSON report to HA storage."""
    report = await rt.diagnostics.run_diagnostics(
        level=DiagnosticLevel.READ_ONLY, mask_ip_address=True
    )
    await rt.coordinator.async_request_refresh()

    out_dir = Path(rt.coordinator.hass.config.path(".storage"))
    out_file = out_dir / f"{DOMAIN}_{rt.entry.entry_id}_diagnostics.json"

    def _write_json(path: Path, payload: dict[str, Any]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    await rt.coordinator.hass.async_add_executor_job(_write_json, out_file, report)

BUTTONS: tuple[KettleButtonDescription, ...] = (
    KettleButtonDescription(
        key="start_boil",
        translation_key="start_boil",
        icon="mdi:kettle-steam",
        press_fn=lambda rt: _run_heating_mode(rt, OperatingMode.BOIL),
    ),
    KettleButtonDescription(
        key="start_heat",
        translation_key="start_heat",
        icon="mdi:kettle",
        press_fn=lambda rt: _run_heating_mode(rt, OperatingMode.WARM),
    ),
    KettleButtonDescription(
        key="start_heat_keep_warm",
        translation_key="start_heat_keep_warm",
        icon="mdi:kettle-outline",
        press_fn=lambda rt: _run_heating_mode(rt, OperatingMode.WARM_WITH_KEEP),
    ),
    KettleButtonDescription(
        key="start_boil_keep_warm",
        translation_key="start_boil_keep_warm",
        icon="mdi:kettle-steam-outline",
        press_fn=lambda rt: _run_heating_mode(rt, OperatingMode.BOIL_WITH_KEEP),
    ),
    KettleButtonDescription(
        key="stop",
        translation_key="stop",
        icon="mdi:kettle-off",
        press_fn=_run_stop,
    ),
    KettleButtonDescription(
        key="refresh",
        translation_key="refresh",
        device_class=ButtonDeviceClass.UPDATE,
        entity_category=EntityCategory.DIAGNOSTIC,
        press_fn=lambda rt: rt.coordinator.async_refresh_all(),
    ),
    KettleButtonDescription(
        key="run_diagnostics",
        translation_key="run_diagnostics",
        icon="mdi:stethoscope",
        entity_category=EntityCategory.DIAGNOSTIC,
        press_fn=_run_diagnostics_only,
    ),
    KettleButtonDescription(
        key="export_diagnostics",
        translation_key="export_diagnostics",
        icon="mdi:file-export-outline",
        entity_category=EntityCategory.DIAGNOSTIC,
        press_fn=_run_export_diagnostics,
    ),
)

async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Xiaomi Kettle button entities."""
    runtime: KettleRuntimeData = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(KettleButtonEntity(runtime, desc) for desc in BUTTONS)

class KettleButtonEntity(KettleBaseEntity, ButtonEntity):
    """Representation of a Xiaomi Kettle action button."""

    entity_description: KettleButtonDescription

    def __init__(
        self, runtime: KettleRuntimeData, description: KettleButtonDescription
    ) -> None:
        super().__init__(runtime, description.key)
        self.entity_description = description

    async def async_press(self) -> None:
        """Handle button press."""
        await self.entity_description.press_fn(self._runtime)
