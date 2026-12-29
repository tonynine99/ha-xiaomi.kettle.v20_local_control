"""First-class diagnostic laboratory and sanitized JSON report exporter."""

from __future__ import annotations

from dataclasses import asdict
from datetime import datetime, timezone
import logging
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, __version__ as HA_VERSION
from homeassistant.core import HomeAssistant

from .const import (
    CONF_TOKEN,
    DOMAIN,
    DiagnosticLevel,
    INTEGRATION_VERSION,
    PIID_AUTO_KEEP_WARM,
    PIID_BOILING_REMINDER,
    PIID_BOIL_MODE,
    PIID_CUSTOM_KNOB_TEMP,
    PIID_EXTENDED_MODE,
    PIID_FAULT,
    PIID_HEAT_MODE,
    PIID_KEEP_WARM_REMINDER,
    PIID_KEEP_WARM_TEMP,
    PIID_KEEP_WARM_TIME,
    PIID_KETTLE_LIFTING,
    PIID_KNOB_FIVE,
    PIID_KNOB_FOUR,
    PIID_KNOB_ONE,
    PIID_KNOB_SEQUENCE,
    PIID_KNOB_SIX,
    PIID_KNOB_THREE,
    PIID_KNOB_TWO,
    PIID_LIFT_REMEMBER_TEMP,
    PIID_NO_DISTURB,
    PIID_ON,
    PIID_SCENE_FIVE,
    PIID_SCENE_FOUR,
    PIID_SCENE_ONE,
    PIID_SCENE_SEQUENCE,
    PIID_SCENE_THREE,
    PIID_SCENE_TWO,
    PIID_STATUS,
    PIID_TARGET_MODE,
    PIID_TARGET_TEMP,
    PIID_TEMPERATURE,
    PIID_WARMING_TIME,
    SIID_FUNCTION,
    SIID_KETTLE,
    SIID_KNOB,
    SIID_NO_DISTURB,
    SIID_TIMING,
)
from .coordinator import KettleUpdateCoordinator
from .models import MiotPropertySpec

_LOGGER = logging.getLogger(__name__)

TO_REDACT = {CONF_TOKEN, "token", "password", "secret"}

KNOWN_PROPERTY_REGISTRY: list[tuple[int, int, str, str, bool]] = [
    (SIID_KETTLE, PIID_STATUS, "status", "uint8", False),
    (SIID_KETTLE, PIID_FAULT, "fault", "uint8", False),
    (SIID_KETTLE, PIID_TEMPERATURE, "temperature", "int8", False),
    (SIID_KETTLE, PIID_TARGET_TEMP, "target-temperature", "uint8", True),
    (SIID_KETTLE, PIID_AUTO_KEEP_WARM, "auto-keep-warm", "bool", True),
    (SIID_KETTLE, PIID_KEEP_WARM_TEMP, "keep-warm-temperature", "uint8", True),
    (SIID_KETTLE, PIID_ON, "on", "bool", True),
    (SIID_FUNCTION, PIID_KEEP_WARM_TIME, "keep-warm-time", "uint16", True),
    (SIID_FUNCTION, PIID_CUSTOM_KNOB_TEMP, "custom-knob-temp", "bool", True),
    (SIID_FUNCTION, PIID_LIFT_REMEMBER_TEMP, "lift-remember-temp", "bool", True),
    (SIID_FUNCTION, PIID_BOILING_REMINDER, "boiling-reminder", "bool", True),
    (SIID_FUNCTION, PIID_KEEP_WARM_REMINDER, "keep-warm-reminder", "bool", True),
    (SIID_FUNCTION, PIID_KETTLE_LIFTING, "kettle-lifting", "bool", False),
    (SIID_FUNCTION, PIID_EXTENDED_MODE, "extended-mode", "string", True),
    (SIID_FUNCTION, PIID_WARMING_TIME, "warming-time", "uint16", False),
    (SIID_FUNCTION, PIID_TARGET_MODE, "target-mode", "uint8", True),
    (SIID_FUNCTION, PIID_HEAT_MODE, "heat-mode", "string", True),
    (SIID_FUNCTION, PIID_BOIL_MODE, "boil-mode", "string", True),
    (SIID_KNOB, PIID_KNOB_SEQUENCE, "knob-sequence", "string", False),
    (SIID_KNOB, PIID_KNOB_ONE, "knob-one", "string", True),
    (SIID_KNOB, PIID_KNOB_TWO, "knob-two", "string", True),
    (SIID_KNOB, PIID_KNOB_THREE, "knob-three", "string", True),
    (SIID_KNOB, PIID_KNOB_FOUR, "knob-four", "string", True),
    (SIID_KNOB, PIID_KNOB_FIVE, "knob-five", "string", True),
    (SIID_KNOB, PIID_KNOB_SIX, "knob-six", "string", True),
    (SIID_TIMING, PIID_SCENE_SEQUENCE, "scene-sequence", "string", False),
    (SIID_TIMING, PIID_SCENE_ONE, "scene-one", "string", True),
    (SIID_TIMING, PIID_SCENE_TWO, "scene-two", "string", True),
    (SIID_TIMING, PIID_SCENE_THREE, "scene-three", "string", True),
    (SIID_TIMING, PIID_SCENE_FOUR, "scene-four", "string", True),
    (SIID_TIMING, PIID_SCENE_FIVE, "scene-five", "string", True),
    (SIID_NO_DISTURB, PIID_NO_DISTURB, "no-disturb", "bool", True),
]

def mask_ip(ip_addr: str) -> str:
    """Mask last two octets of an IPv4 address for privacy-safe reports."""
    parts = ip_addr.strip().split(".")
    if len(parts) == 4:
        return f"{parts[0]}.{parts[1]}.***.***"
    return "***masked***"
class KettleDiagnosticEngine:
    """Runs non-destructive or explicitly authorized diagnostic suites."""

    def __init__(self, coordinator: KettleUpdateCoordinator) -> None:
        self._coordinator = coordinator
        self._last_report: dict[str, Any] | None = None

    @property
    def last_report(self) -> dict[str, Any] | None:
        """Return most recent diagnostic JSON report."""
        return self._last_report

    @property
    def has_warnings(self) -> bool:
        """Return True if latest report contains warnings or failed checks."""
        if not self._last_report:
            return False
        return bool(self._last_report.get("warnings"))

    async def discover_properties(self) -> list[MiotPropertySpec]:
        """Read all 32 documented MIoT properties and build capability map."""
        device = self._coordinator.device
        pairs = [(siid, piid) for siid, piid, _, _, _ in KNOWN_PROPERTY_REGISTRY]
        raw_results = await device.miot.get_properties(pairs)

        specs: list[MiotPropertySpec] = []
        for siid, piid, name, dtype, writable in KNOWN_PROPERTY_REGISTRY:
            res = raw_results.get((siid, piid))
            ok = bool(res and res.ok)
            specs.append(
                MiotPropertySpec(
                    siid=siid,
                    piid=piid,
                    name=name,
                    data_type=dtype,
                    writable=writable,
                    value=res.value if ok else None,
                    read_ok=ok,
                    error_code=None if ok else (res.code if res else -1),
                )
            )
        return specs

    async def run_diagnostics(
        self,
        level: DiagnosticLevel = DiagnosticLevel.READ_ONLY,
        *,
        mask_ip_address: bool = True,
    ) -> dict[str, Any]:
        """Execute diagnostic suite at requested safety depth and build report."""
        device = self._coordinator.device
        transport = device.miot.transport
        metrics = transport.metrics
        warnings: list[str] = []
        test_results: dict[str, Any] = {"level": level.value}

        # 1. Protocol & Handshake check
        auth_ok = False
        try:
            await device.identify(strict_model=False)
            auth_ok = True
            test_results["handshake_and_auth"] = "passed"
        except Exception as err:
            test_results["handshake_and_auth"] = f"failed: {type(err).__name__}"
            warnings.append(f"Authentication or handshake check failed: {err}")

        # 2. MIoT Property Discovery
        property_specs: list[MiotPropertySpec] = []
        unsupported: list[str] = []
        if auth_ok and level in (
            DiagnosticLevel.READ_ONLY,
            DiagnosticLevel.PROPERTY,
            DiagnosticLevel.WRITE_TEST,
            DiagnosticLevel.ACTIVE_TEST,
        ):
            property_specs = await self.discover_properties()
            for spec in property_specs:
                if not spec.read_ok:
                    unsupported.append(
                        f"SIID {spec.siid}/PIID {spec.piid} ({spec.name}) code={spec.error_code}"
                    )
            test_results["property_discovery"] = {
                "total_checked": len(property_specs),
                "readable": sum(1 for s in property_specs if s.read_ok),
                "unreadable": len(unsupported),
            }

        # 3. Explicitly authorized harmless write test (toggle and restore no-disturb)
        if auth_ok and level == DiagnosticLevel.WRITE_TEST:
            orig_nd = device.config.no_disturb
            try:
                w1 = await device.set_boolean_setting(
                    SIID_NO_DISTURB, PIID_NO_DISTURB, not orig_nd
                )
                w2 = await device.set_boolean_setting(
                    SIID_NO_DISTURB, PIID_NO_DISTURB, orig_nd
                )
                test_results["write_test_no_disturb"] = (
                    "passed" if (w1 and w2) else "partial_or_failed"
                )
            except Exception as err:
                test_results["write_test_no_disturb"] = f"error: {type(err).__name__}"
                warnings.append(f"Authorized write test failed: {err}")

        if device.live.has_fault:
            warnings.append(f"Active hardware fault reported: code {device.live.fault}")
        if metrics.timeouts > 0:
            warnings.append(f"Detected {metrics.timeouts} UDP request timeouts")

        host_display = mask_ip(transport.host) if mask_ip_address else transport.host
        report: dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "integration_version": INTEGRATION_VERSION,
            "home_assistant_version": HA_VERSION,
            "device": {
                "host": host_display,
                "port": transport.port,
                "model": device.identity.model,
                "firmware": device.identity.firmware,
                "hardware": device.identity.hardware,
                "wifi_rssi": device.identity.wifi_rssi,
                "uptime_seconds": device.identity.uptime_seconds,
            },
            "connection": {
                "connected": transport.is_handshaked and auth_ok,
                "auth_ok": auth_ok,
                "last_latency_ms": metrics.last_latency_ms,
                "avg_latency_ms": metrics.avg_latency_ms,
                "requests_sent": metrics.requests_sent,
                "requests_succeeded": metrics.requests_succeeded,
                "requests_failed": metrics.requests_failed,
                "timeouts": metrics.timeouts,
                "reconnections": metrics.reconnections,
                "last_error": metrics.last_error,
            },
            "protocol_errors": {
                "checksum_errors": metrics.checksum_errors,
                "decode_errors": metrics.decode_errors,
            },
            "device_state": {
                "status": device.live.status.name.lower(),
                "fault": device.live.fault,
                "temperature": device.live.temperature,
                "target_temperature": device.live.target_temperature,
                "auto_keep_warm": device.live.auto_keep_warm,
                "keep_warm_temperature": device.live.keep_warm_temperature,
                "keep_warm_time": device.live.keep_warm_time,
                "kettle_lifted": device.live.kettle_lifted,
                "target_mode": device.live.target_mode,
            },
            "miot_property_map": [asdict(spec) for spec in property_specs],
            "unsupported_capabilities": unsupported,
            "test_results": test_results,
            "warnings": warnings,
        }
        self._last_report = report
        return report

async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ConfigEntry
) -> dict[str, Any]:
    """Return sanitized diagnostic data for Home Assistant UI download."""
    runtime = hass.data[DOMAIN][entry.entry_id]
    diag_engine: KettleDiagnosticEngine = runtime.diagnostics
    report = await diag_engine.run_diagnostics(
        level=DiagnosticLevel.READ_ONLY, mask_ip_address=True
    )
    return {
        "entry": async_redact_data(entry.as_dict(), TO_REDACT),
        "diagnostic_report": async_redact_data(report, TO_REDACT),
    }

