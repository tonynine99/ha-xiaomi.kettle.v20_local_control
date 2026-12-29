"""Sensor platform for Xiaomi Smart Kettle 2 Pro."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    EntityCategory,
    UnitOfTemperature,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.typing import StateType

from . import KettleRuntimeData
from .const import DOMAIN
from .entity import KettleBaseEntity
from .select import localize_preset_name

@dataclass(frozen=True, kw_only=True)
class KettleSensorDescription(SensorEntityDescription):
    """Describes a Xiaomi Kettle sensor entity."""

    value_fn: Callable[[KettleRuntimeData], StateType | datetime]
    attrs_fn: Callable[[KettleRuntimeData], dict[str, Any]] | None = None
    icon_fn: Callable[[KettleRuntimeData], str] | None = None

SENSORS: tuple[KettleSensorDescription, ...] = (
    KettleSensorDescription(
        key="current_temperature",
        translation_key="current_temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        value_fn=lambda rt: rt.device.live.temperature,
    ),
    KettleSensorDescription(
        key="target_temperature",
        translation_key="target_temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        value_fn=lambda rt: rt.device.live.target_temperature,
    ),
    KettleSensorDescription(
        key="keep_warm_temperature",
        translation_key="keep_warm_temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        value_fn=lambda rt: rt.device.live.keep_warm_temperature,
    ),
    KettleSensorDescription(
        key="keep_warm_duration",
        translation_key="keep_warm_duration",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        value_fn=lambda rt: rt.device.live.keep_warm_time,
    ),
    KettleSensorDescription(
        key="warming_duration",
        translation_key="warming_duration",
        device_class=SensorDeviceClass.DURATION,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        value_fn=lambda rt: rt.device.live.warming_time,
    ),
    KettleSensorDescription(
        key="device_status",
        translation_key="device_status",
        device_class=SensorDeviceClass.ENUM,
        options=["standby", "heating", "boiling", "cooling", "keeping_warm"],
        value_fn=lambda rt: rt.device.live.status.name.lower(),
    ),
    KettleSensorDescription(
        key="base_status",
        translation_key="base_status",
        device_class=SensorDeviceClass.ENUM,
        options=["on_base", "lifted"],
        value_fn=lambda rt: "lifted" if rt.device.live.kettle_lifted else "on_base",
        icon_fn=lambda rt: (
            "mdi:kettle-off-outline" if rt.device.live.kettle_lifted else "mdi:kettle"
        ),
    ),
    KettleSensorDescription(
        key="active_heating_mode",
        translation_key="active_heating_mode",
        device_class=SensorDeviceClass.ENUM,
        options=["idle", "boil", "warm", "warm_with_keep", "boil_with_keep"],
        value_fn=lambda rt: rt.device.live.derived_operating_mode.value,
    ),
    KettleSensorDescription(
        key="device_fault",
        translation_key="device_fault",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda rt: rt.device.live.fault,
        attrs_fn=lambda rt: {
            "has_fault": rt.device.live.has_fault,
            "known_display_codes": "E1=Temp sensor fault, E2=Heating error (numeric mapping unconfirmed)",
        },
    ),
    KettleSensorDescription(
        key="target_mode",
        translation_key="target_mode",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda rt: rt.device.live.target_mode,
    ),
    KettleSensorDescription(
        key="current_knob_preset",
        translation_key="current_knob_preset",
        icon="mdi:knob",
        value_fn=lambda rt: _resolve_current_knob_preset(rt),
        attrs_fn=lambda rt: {
            "knob_sequence": rt.device.config.knob_sequence,
            "presets": {
                str(slot): preset.raw_value
                for slot, preset in rt.device.config.presets.items()
            },
        },
    ),
    KettleSensorDescription(
        key="available_presets_count",
        translation_key="available_presets_count",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda rt: sum(
            1 for p in rt.device.config.presets.values() if p.raw_value and p.raw_value != ",0,0,0"
        ),
    ),
    KettleSensorDescription(
        key="firmware_version",
        translation_key="firmware_version",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda rt: rt.device.identity.firmware or None,
    ),
    KettleSensorDescription(
        key="hardware_version",
        translation_key="hardware_version",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda rt: rt.device.identity.hardware or None,
    ),
    KettleSensorDescription(
        key="device_model",
        translation_key="device_model",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda rt: rt.device.identity.model or None,
    ),
    KettleSensorDescription(
        key="connection_latency",
        translation_key="connection_latency",
        device_class=SensorDeviceClass.DURATION,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTime.MILLISECONDS,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda rt: rt.transport.metrics.last_latency_ms,
        attrs_fn=lambda rt: {
            "avg_latency_ms": rt.transport.metrics.avg_latency_ms,
            "requests_sent": rt.transport.metrics.requests_sent,
            "requests_failed": rt.transport.metrics.requests_failed,
            "timeouts": rt.transport.metrics.timeouts,
            "reconnections": rt.transport.metrics.reconnections,
        },
    ),
    KettleSensorDescription(
        key="last_successful_update",
        translation_key="last_successful_update",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda rt: rt.transport.metrics.last_success_at,
    ),

    KettleSensorDescription(
        key="heat_mode_config",
        translation_key="heat_mode_config",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda rt: rt.device.config.heat_mode or None,
    ),
    KettleSensorDescription(
        key="boil_mode_config",
        translation_key="boil_mode_config",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda rt: rt.device.config.boil_mode or None,
    ),
    KettleSensorDescription(
        key="extended_mode_config",
        translation_key="extended_mode_config",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda rt: rt.device.config.extended_mode or None,
    ),
    KettleSensorDescription(
        key="local_scenes_config",
        translation_key="local_scenes_config",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda rt: rt.device.config.scene_sequence or "none",
        attrs_fn=lambda rt: {
            f"scene_{slot}": scene.raw_value
            for slot, scene in rt.device.config.scenes.items()
        },
    ),
    KettleSensorDescription(
        key="last_diagnostic_result",
        translation_key="last_diagnostic_result",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda rt: (
            "warnings"
            if rt.diagnostics.has_warnings
            else ("ok" if rt.diagnostics.last_report else "not_run")
        ),
        attrs_fn=lambda rt: (
            {
                "timestamp": rt.diagnostics.last_report.get("timestamp"),
                "warnings": rt.diagnostics.last_report.get("warnings", []),
                "test_results": rt.diagnostics.last_report.get("test_results", {}),
            }
            if rt.diagnostics.last_report
            else {}
        ),
    ),
)

def _resolve_current_knob_preset(rt: KettleRuntimeData) -> str | None:
    """Match current target temperature or extended mode to a localized knob slot."""
    lang = getattr(rt.coordinator.hass.config, "language", "en")
    is_ru = lang.lower().startswith("ru")

    t_mode = rt.device.live.target_mode
    if 10 <= t_mode <= 15:
        slot = t_mode - 9
        preset = rt.device.config.presets.get(slot)
        if preset:
            label = localize_preset_name(preset.name, slot, lang)
            return f"{label} ({preset.target_temp}°C)" if preset.target_temp else label
    target = rt.device.live.target_temperature
    for slot, preset in rt.device.config.presets.items():
        if preset.target_temp == target:
            label = localize_preset_name(preset.name, slot, lang)
            return f"{label} ({target}°C)"
    custom_word = "Пользовательская" if is_ru else "Custom"
    return f"{custom_word} ({target}°C)"

async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Xiaomi Kettle sensor entities."""
    runtime: KettleRuntimeData = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        KettleSensorEntity(runtime, desc) for desc in SENSORS
    )

class KettleSensorEntity(KettleBaseEntity, SensorEntity):
    """Representation of a Xiaomi Kettle sensor."""

    entity_description: KettleSensorDescription

    def __init__(
        self, runtime: KettleRuntimeData, description: KettleSensorDescription
    ) -> None:
        super().__init__(runtime, description.key)
        self.entity_description = description

    @property
    def icon(self) -> str | None:
        """Return dynamic icon when defined."""
        if self.entity_description.icon_fn is not None:
            return self.entity_description.icon_fn(self._runtime)
        return self.entity_description.icon

    @property
    def native_value(self) -> StateType | datetime:
        """Return current sensor value."""
        return self.entity_description.value_fn(self._runtime)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return optional diagnostic/context attributes."""
        if self.entity_description.attrs_fn is None:
            return None
        return self.entity_description.attrs_fn(self._runtime)
