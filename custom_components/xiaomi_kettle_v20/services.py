"""Custom Home Assistant services for Xiaomi Smart Kettle 2 Pro."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import TYPE_CHECKING, Any

import voluptuous as vol

from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import device_registry as dr

from .const import (
    CONF_UNATTENDED_AUTOMATION,
    DEFAULT_KEEP_WARM_TEMP,
    DEFAULT_KEEP_WARM_TIME,
    DOMAIN,
    DiagnosticLevel,
    KEEP_WARM_TEMP_MAX,
    KEEP_WARM_TEMP_MIN,
    KEEP_WARM_TIME_MAX,
    KEEP_WARM_TIME_MIN,
    KNOB_PRESET_COUNT,
    OperatingMode,
    SERVICE_BOIL,
    SERVICE_BOIL_WITH_KEEP_WARM,
    SERVICE_EXPORT_DIAGNOSTICS,
    SERVICE_HEAT,
    SERVICE_KEEP_WARM,
    SERVICE_REFRESH,
    SERVICE_RUN_DIAGNOSTICS,
    SERVICE_SET_PRESET,
    SERVICE_STOP,
    TEMP_BOIL_CELSIUS,
    TEMP_MAX_CELSIUS,
    TEMP_MIN_CELSIUS,
)
from .models import CommandRequest

if TYPE_CHECKING:
    from . import KettleRuntimeData

_LOGGER = logging.getLogger(__name__)

ATTR_DEVICE_ID = "device_id"
ATTR_TARGET_TEMP = "target_temperature"
ATTR_KEEP_WARM_TEMP = "keep_warm_temperature"
ATTR_KEEP_WARM_TIME = "keep_warm_duration"
ATTR_SLOT = "slot"
ATTR_NAME = "name"
ATTR_AUTO_KEEP_WARM = "auto_keep_warm"
ATTR_LEVEL = "level"
ATTR_MASK_IP = "mask_ip"
ATTR_CONFIRM_WATER = "confirm_water_present"

BASE_SCHEMA = vol.Schema({vol.Optional(ATTR_DEVICE_ID): str})

BOIL_SCHEMA = BASE_SCHEMA.extend(
    {
        vol.Optional(ATTR_CONFIRM_WATER, default=True): bool,
    }
)

HEAT_SCHEMA = BASE_SCHEMA.extend(
    {
        vol.Required(ATTR_TARGET_TEMP): vol.All(
            vol.Coerce(int), vol.Range(min=TEMP_MIN_CELSIUS, max=TEMP_MAX_CELSIUS)
        ),
        vol.Optional(ATTR_CONFIRM_WATER, default=True): bool,
    }
)

KEEP_WARM_SCHEMA = BASE_SCHEMA.extend(
    {
        vol.Required(ATTR_TARGET_TEMP): vol.All(
            vol.Coerce(int), vol.Range(min=TEMP_MIN_CELSIUS, max=TEMP_MAX_CELSIUS)
        ),
        vol.Optional(ATTR_KEEP_WARM_TEMP, default=DEFAULT_KEEP_WARM_TEMP): vol.All(
            vol.Coerce(int), vol.Range(min=KEEP_WARM_TEMP_MIN, max=KEEP_WARM_TEMP_MAX)
        ),
        vol.Optional(ATTR_KEEP_WARM_TIME, default=DEFAULT_KEEP_WARM_TIME): vol.All(
            vol.Coerce(int), vol.Range(min=KEEP_WARM_TIME_MIN, max=KEEP_WARM_TIME_MAX)
        ),
        vol.Optional(ATTR_CONFIRM_WATER, default=True): bool,
    }
)

BOIL_KEEP_SCHEMA = BASE_SCHEMA.extend(
    {
        vol.Optional(ATTR_KEEP_WARM_TEMP, default=DEFAULT_KEEP_WARM_TEMP): vol.All(
            vol.Coerce(int), vol.Range(min=KEEP_WARM_TEMP_MIN, max=KEEP_WARM_TEMP_MAX)
        ),
        vol.Optional(ATTR_KEEP_WARM_TIME, default=DEFAULT_KEEP_WARM_TIME): vol.All(
            vol.Coerce(int), vol.Range(min=KEEP_WARM_TIME_MIN, max=KEEP_WARM_TIME_MAX)
        ),
        vol.Optional(ATTR_CONFIRM_WATER, default=True): bool,
    }
)

SET_PRESET_SCHEMA = BASE_SCHEMA.extend(
    {
        vol.Required(ATTR_SLOT): vol.All(
            vol.Coerce(int), vol.Range(min=1, max=KNOB_PRESET_COUNT)
        ),
        vol.Required(ATTR_TARGET_TEMP): vol.All(
            vol.Coerce(int), vol.Range(min=TEMP_MIN_CELSIUS, max=TEMP_MAX_CELSIUS)
        ),
        vol.Optional(ATTR_NAME): str,
        vol.Optional(ATTR_AUTO_KEEP_WARM): bool,
        vol.Optional(ATTR_KEEP_WARM_TEMP): vol.All(
            vol.Coerce(int), vol.Range(min=KEEP_WARM_TEMP_MIN, max=KEEP_WARM_TEMP_MAX)
        ),
        vol.Optional(ATTR_KEEP_WARM_TIME): vol.All(
            vol.Coerce(int), vol.Range(min=KEEP_WARM_TIME_MIN, max=KEEP_WARM_TIME_MAX)
        ),
    }
)

DIAGNOSTICS_SCHEMA = BASE_SCHEMA.extend(
    {
        vol.Optional(ATTR_LEVEL, default=DiagnosticLevel.READ_ONLY.value): vol.In(
            [lvl.value for lvl in DiagnosticLevel]
        ),
        vol.Optional(ATTR_MASK_IP, default=True): bool,
    }
)
def _resolve_runtimes(hass: HomeAssistant, call: ServiceCall) -> list[KettleRuntimeData]:
    """Resolve target KettleRuntimeData instances from device_id or all entries."""
    domain_data: dict[str, KettleRuntimeData] = hass.data.get(DOMAIN, {})
    if not domain_data:
        raise ServiceValidationError("No Xiaomi Smart Kettle 2 Pro devices configured")

    device_id: str | None = call.data.get(ATTR_DEVICE_ID)
    if not device_id:
        return list(domain_data.values())

    dev_reg = dr.async_get(hass)
    device_entry = dev_reg.async_get(device_id)
    if device_entry is None:
        raise ServiceValidationError(f"Unknown device_id: {device_id}")

    matched: list[KettleRuntimeData] = []
    for entry_id in device_entry.config_entries:
        if entry_id in domain_data:
            matched.append(domain_data[entry_id])

    if not matched:
        raise ServiceValidationError(
            f"Device {device_id} does not belong to {DOMAIN}"
        )
    return matched


def _check_automation_safety(rt: KettleRuntimeData, call: ServiceCall) -> None:
    """Enforce explicit user opt-in for unattended automation heating calls."""
    if not call.data.get(ATTR_CONFIRM_WATER, True):
        raise ServiceValidationError(
            "Heating aborted: confirm_water_present must be True (>= 0.5 L water required)"
        )
    # If triggered by an automation (context.parent_id is set), check opt-in option
    if call.context.parent_id is not None and not rt.entry.options.get(
        CONF_UNATTENDED_AUTOMATION, False
    ):
        raise ServiceValidationError(
            "Unattended automation heating is disabled in integration options. "
            "Enable 'Allow unattended automation heating' after verifying water safety."
        )


async def _execute_heating_service(
    hass: HomeAssistant, call: ServiceCall, mode: OperatingMode
) -> None:
    """Shared handler for boil, heat, keep_warm, and boil_with_keep_warm services."""
    for rt in _resolve_runtimes(hass, call):
        _check_automation_safety(rt, call)
        target = int(call.data.get(ATTR_TARGET_TEMP, TEMP_BOIL_CELSIUS))
        if mode in (OperatingMode.BOIL, OperatingMode.BOIL_WITH_KEEP):
            target = TEMP_BOIL_CELSIUS

        keep_temp = int(
            call.data.get(ATTR_KEEP_WARM_TEMP, rt.device.live.keep_warm_temperature)
        )
        keep_time = int(
            call.data.get(ATTR_KEEP_WARM_TIME, rt.device.live.keep_warm_time)
        )

        res = await rt.commands.execute_heating(
            CommandRequest(
                mode=mode,
                target_temp=target,
                keep_warm_temp=keep_temp,
                keep_warm_time=keep_time,
                source=f"service.{call.service}",
            )
        )
        await rt.coordinator.async_request_refresh()
        if not res.success:
            raise HomeAssistantError(res.error or f"Service {call.service} failed")

async def async_register_services(hass: HomeAssistant) -> None:
    """Register all Xiaomi Smart Kettle 2 Pro domain services once."""
    if hass.services.has_service(DOMAIN, SERVICE_BOIL):
        return

    async def handle_boil(call: ServiceCall) -> None:
        await _execute_heating_service(hass, call, OperatingMode.BOIL)

    async def handle_heat(call: ServiceCall) -> None:
        await _execute_heating_service(hass, call, OperatingMode.WARM)

    async def handle_keep_warm(call: ServiceCall) -> None:
        await _execute_heating_service(hass, call, OperatingMode.WARM_WITH_KEEP)

    async def handle_boil_with_keep_warm(call: ServiceCall) -> None:
        await _execute_heating_service(hass, call, OperatingMode.BOIL_WITH_KEEP)

    async def handle_stop(call: ServiceCall) -> None:
        for rt in _resolve_runtimes(hass, call):
            res = await rt.commands.execute_stop(source="service.stop")
            await rt.coordinator.async_request_refresh()
            if not res.success:
                raise HomeAssistantError(res.error or "Failed to stop kettle")

    async def handle_set_preset(call: ServiceCall) -> None:
        for rt in _resolve_runtimes(hass, call):
            try:
                await rt.presets.update_preset(
                    slot=int(call.data[ATTR_SLOT]),
                    target_temp=int(call.data[ATTR_TARGET_TEMP]),
                    name=call.data.get(ATTR_NAME),
                    auto_keep_warm=call.data.get(ATTR_AUTO_KEEP_WARM),
                    keep_warm_temp=call.data.get(ATTR_KEEP_WARM_TEMP),
                    keep_warm_time=call.data.get(ATTR_KEEP_WARM_TIME),
                )
            except Exception as err:
                raise HomeAssistantError(str(err)) from err
            await rt.coordinator.async_request_refresh()

    async def handle_refresh(call: ServiceCall) -> None:
        for rt in _resolve_runtimes(hass, call):
            await rt.coordinator.async_refresh_all()

    async def handle_run_diagnostics(call: ServiceCall) -> None:
        level = DiagnosticLevel(call.data[ATTR_LEVEL])
        mask_ip_flag = bool(call.data[ATTR_MASK_IP])
        for rt in _resolve_runtimes(hass, call):
            await rt.diagnostics.run_diagnostics(
                level=level, mask_ip_address=mask_ip_flag
            )
            await rt.coordinator.async_request_refresh()

    async def handle_export_diagnostics(call: ServiceCall) -> None:
        level = DiagnosticLevel(call.data[ATTR_LEVEL])
        mask_ip_flag = bool(call.data[ATTR_MASK_IP])
        for rt in _resolve_runtimes(hass, call):
            report = await rt.diagnostics.run_diagnostics(
                level=level, mask_ip_address=mask_ip_flag
            )
            out_dir = Path(hass.config.path(".storage"))
            out_file = out_dir / f"{DOMAIN}_{rt.entry.entry_id}_diagnostics.json"

            def _write_json(path: Path, payload: dict[str, Any]) -> None:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(
                    json.dumps(payload, indent=2, ensure_ascii=False),
                    encoding="utf-8",
                )

            await hass.async_add_executor_job(_write_json, out_file, report)
            await rt.coordinator.async_request_refresh()

    hass.services.async_register(DOMAIN, SERVICE_BOIL, handle_boil, schema=BOIL_SCHEMA)
    hass.services.async_register(DOMAIN, SERVICE_HEAT, handle_heat, schema=HEAT_SCHEMA)
    hass.services.async_register(
        DOMAIN, SERVICE_KEEP_WARM, handle_keep_warm, schema=KEEP_WARM_SCHEMA
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_BOIL_WITH_KEEP_WARM,
        handle_boil_with_keep_warm,
        schema=BOIL_KEEP_SCHEMA,
    )
    hass.services.async_register(DOMAIN, SERVICE_STOP, handle_stop, schema=BASE_SCHEMA)
    hass.services.async_register(
        DOMAIN, SERVICE_SET_PRESET, handle_set_preset, schema=SET_PRESET_SCHEMA
    )
    hass.services.async_register(
        DOMAIN, SERVICE_REFRESH, handle_refresh, schema=BASE_SCHEMA
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_RUN_DIAGNOSTICS,
        handle_run_diagnostics,
        schema=DIAGNOSTICS_SCHEMA,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_EXPORT_DIAGNOSTICS,
        handle_export_diagnostics,
        schema=DIAGNOSTICS_SCHEMA,
    )


async def async_unregister_services(hass: HomeAssistant) -> None:
    """Remove domain services when last config entry is unloaded."""
    for srv in (
        SERVICE_BOIL,
        SERVICE_HEAT,
        SERVICE_KEEP_WARM,
        SERVICE_BOIL_WITH_KEEP_WARM,
        SERVICE_STOP,
        SERVICE_SET_PRESET,
        SERVICE_REFRESH,
        SERVICE_RUN_DIAGNOSTICS,
        SERVICE_EXPORT_DIAGNOSTICS,
    ):
        hass.services.async_remove(DOMAIN, srv)

