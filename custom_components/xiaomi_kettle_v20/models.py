"""Typed data models for Xiaomi Smart Kettle 2 Pro."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from .const import (
    CONFIRMED_FIRMWARE,
    CONFIRMED_HARDWARE,
    CONFIRMED_MODEL,
    DEFAULT_KEEP_WARM_TEMP,
    DEFAULT_KEEP_WARM_TIME,
    FAULT_NO_FAULT,
    KettleStatus,
    OperatingMode,
    TargetMode,
)


@dataclass(slots=True, frozen=True)
class DeviceIdentity:
    """Hardware and firmware identity retrieved via miIO.info."""

    model: str = CONFIRMED_MODEL
    firmware: str = CONFIRMED_FIRMWARE
    hardware: str = CONFIRMED_HARDWARE
    mac: str | None = None
    device_id: int | None = None
    wifi_rssi: int | None = None
    uptime_seconds: int | None = None


@dataclass(slots=True)
class MiotPropertySpec:
    """Metadata and runtime value for a single MIoT property."""

    siid: int
    piid: int
    name: str
    data_type: str
    writable: bool
    value: Any = None
    read_ok: bool = False
    write_verified: bool | None = None
    error_code: int | None = None


@dataclass(slots=True)
class KnobPreset:
    """Parsed representation of a physical knob preset (SIID 4)."""

    slot: int  # 1..6
    piid: int
    raw_value: str
    name: str = ""
    target_temp: int | None = None
    keep_warm_temp: int | None = None
    keep_warm_time: int | None = None
    auto_keep_warm: bool = False
    extra_fields: list[str] = field(default_factory=list)


@dataclass(slots=True)
class LocalScene:
    """Raw and partially parsed local timing scene (SIID 5)."""

    slot: int  # 1..5
    piid: int
    raw_value: str
    fields: list[str] = field(default_factory=list)


@dataclass(slots=True)
class KettleLiveState:
    """Fast-changing operational telemetry polled frequently."""

    status: KettleStatus = KettleStatus.STANDBY
    fault: int = FAULT_NO_FAULT
    temperature: int | None = None
    target_temperature: int = 99
    auto_keep_warm: bool = False
    keep_warm_temperature: int = DEFAULT_KEEP_WARM_TEMP
    on: bool = False
    keep_warm_time: int = DEFAULT_KEEP_WARM_TIME
    kettle_lifted: bool = False
    warming_time: int = 0
    target_mode: int = TargetMode.BOILING
    last_updated: datetime | None = None

    @property
    def is_heating(self) -> bool:
        """Return True when actively heating water."""
        return self.status == KettleStatus.HEATING

    @property
    def is_boiling(self) -> bool:
        """Return True when actively boiling water."""
        return self.status == KettleStatus.BOILING

    @property
    def is_cooling(self) -> bool:
        """Return True when cooling down."""
        return self.status == KettleStatus.COOLING

    @property
    def is_keeping_warm(self) -> bool:
        """Return True when holding target temperature."""
        return self.status == KettleStatus.KEEPING_WARM

    @property
    def is_active(self) -> bool:
        """Return True if any heating or keep-warm cycle is running."""
        return self.status in (
            KettleStatus.HEATING,
            KettleStatus.BOILING,
            KettleStatus.KEEPING_WARM,
        )

    @property
    def has_fault(self) -> bool:
        """Return True if device reports a non-zero fault code."""
        return self.fault != FAULT_NO_FAULT

    @property
    def derived_operating_mode(self) -> OperatingMode:
        """Infer current logical operating mode from device properties."""
        if not self.is_active and self.status == KettleStatus.STANDBY:
            return OperatingMode.IDLE
        if self.target_mode == TargetMode.BOILING or self.target_temperature >= 99:
            return (
                OperatingMode.BOIL_WITH_KEEP
                if self.auto_keep_warm
                else OperatingMode.BOIL
            )
        return (
            OperatingMode.WARM_WITH_KEEP
            if self.auto_keep_warm
            else OperatingMode.WARM
        )


@dataclass(slots=True)
class KettleConfigState:
    """Slow-changing device configuration and presets (cached)."""

    custom_knob_temp: bool = False
    lift_remember_temp: bool = False
    boiling_reminder: bool = True
    keep_warm_reminder: bool = True
    no_disturb: bool = False
    extended_mode: str = ""
    heat_mode: str = ""
    boil_mode: str = ""
    knob_sequence: str = ""
    presets: dict[int, KnobPreset] = field(default_factory=dict)
    scene_sequence: str = ""
    scenes: dict[int, LocalScene] = field(default_factory=dict)
    last_synced: datetime | None = None


@dataclass(slots=True)
class ProtocolMetrics:
    """Network, encryption, and MIoT protocol telemetry for diagnostics."""

    requests_sent: int = 0
    requests_succeeded: int = 0
    requests_failed: int = 0
    timeouts: int = 0
    checksum_errors: int = 0
    decode_errors: int = 0
    reconnections: int = 0
    last_latency_ms: float | None = None
    avg_latency_ms: float | None = None
    last_error: str | None = None
    last_success_at: datetime | None = None
    connected_since: datetime | None = None
    _latency_samples: list[float] = field(default_factory=list, repr=False)

    def record_success(self, latency_ms: float, now: datetime) -> None:
        """Record a successful round-trip request."""
        self.requests_sent += 1
        self.requests_succeeded += 1
        self.last_latency_ms = round(latency_ms, 2)
        self.last_success_at = now
        self._latency_samples.append(latency_ms)
        if len(self._latency_samples) > 50:
            self._latency_samples.pop(0)
        self.avg_latency_ms = round(
            sum(self._latency_samples) / len(self._latency_samples), 2
        )

    def record_failure(self, error_msg: str, is_timeout: bool = False) -> None:
        """Record a failed request."""
        self.requests_sent += 1
        self.requests_failed += 1
        if is_timeout:
            self.timeouts += 1
        self.last_error = error_msg


@dataclass(slots=True)
class CommandRequest:
    """Validated command payload passed to the CommandEngine."""

    mode: OperatingMode
    target_temp: int = 99
    keep_warm_temp: int = DEFAULT_KEEP_WARM_TEMP
    keep_warm_time: int = DEFAULT_KEEP_WARM_TIME
    source: str = "entity"


@dataclass(slots=True)
class CommandResult:
    """Outcome of a serialized command execution."""

    success: bool
    command: str
    verified: bool = False
    error: str | None = None
    duration_ms: float = 0.0
    state_after: KettleLiveState | None = None
