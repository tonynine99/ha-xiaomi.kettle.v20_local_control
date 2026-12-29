"""Constants for the Xiaomi Smart Kettle 2 Pro integration."""

from __future__ import annotations

from enum import IntEnum, StrEnum
from typing import Final

DOMAIN: Final = "xiaomi_kettle_v20"
INTEGRATION_VERSION: Final = "1.0.0"

# Hardware & Firmware baseline
CONFIRMED_MODEL: Final = "xiaomi.kettle.v20"
CONFIRMED_HARDWARE: Final = "ESP32"
CONFIRMED_FIRMWARE: Final = "2.2.7_0016"
HARDWARE_MODEL_CODE: Final = "BHR9107EU"
PRODUCT_MODEL_CODE: Final = "MJJYSH01-A"
DEVICE_URN: Final = "urn:miot-spec-v2:device:kettle:0000A009:xiaomi-v20:1"

# Physical specifications
CAPACITY_LITERS: Final = 1.7
MIN_WATER_LEVEL_LITERS: Final = 0.5
RATED_POWER_WATTS: Final = 1800

# Network & Protocol defaults
DEFAULT_PORT: Final = 54321
DEFAULT_TIMEOUT: Final = 5.0
MAX_RETRIES: Final = 3
TOKEN_LENGTH: Final = 32
HELLO_PACKET_HEX: Final = "21310020ffffffffffffffffffffffffffffffffffffffffffffffffffffffff"

# Config & Options keys
CONF_TOKEN: Final = "token"
CONF_SCAN_INTERVAL_ACTIVE: Final = "scan_interval_active"
CONF_SCAN_INTERVAL_WARM: Final = "scan_interval_warm"
CONF_SCAN_INTERVAL_STANDBY: Final = "scan_interval_standby"
CONF_ENABLE_DEV_LAB: Final = "enable_dev_lab"
CONF_UNATTENDED_AUTOMATION: Final = "allow_unattended_automation"

# Default polling intervals (seconds)
DEFAULT_POLL_ACTIVE: Final = 3
DEFAULT_POLL_WARM: Final = 5
DEFAULT_POLL_STANDBY: Final = 15
BACKOFF_BASE_SECONDS: Final = 5
BACKOFF_MAX_SECONDS: Final = 120

# Safe operational limits
TEMP_MIN_CELSIUS: Final = 40
TEMP_MAX_CELSIUS: Final = 99
TEMP_BOIL_CELSIUS: Final = 99
TEMP_READ_MIN_CELSIUS: Final = -30
TEMP_READ_MAX_CELSIUS: Final = 100

KEEP_WARM_TEMP_MIN: Final = 40
KEEP_WARM_TEMP_MAX: Final = 90
KEEP_WARM_TIME_MIN: Final = 60
KEEP_WARM_TIME_MAX: Final = 1440
DEFAULT_KEEP_WARM_TEMP: Final = 55
DEFAULT_KEEP_WARM_TIME: Final = 720
WARMING_TIME_MAX: Final = 720

KNOB_PRESET_COUNT: Final = 6
LOCAL_SCENE_COUNT: Final = 5


class KettleStatus(IntEnum):
    """Confirmed MIoT kettle status codes (SIID 2, PIID 1)."""

    STANDBY = 0
    HEATING = 1
    BOILING = 2
    COOLING = 3
    KEEPING_WARM = 4


class TargetMode(IntEnum):
    """Confirmed MIoT target mode values (SIID 3, PIID 11)."""

    HEATING = 0
    BOILING = 1
    EXTENDED_1 = 10
    EXTENDED_2 = 11
    EXTENDED_3 = 12
    EXTENDED_4 = 13
    EXTENDED_5 = 14
    EXTENDED_6 = 15


class OperatingMode(StrEnum):
    """High-level logical operating modes for command engine and UI."""

    IDLE = "idle"
    BOIL = "boil"
    WARM = "warm"
    WARM_WITH_KEEP = "warm_with_keep"
    BOIL_WITH_KEEP = "boil_with_keep"


class DiagnosticLevel(StrEnum):
    """Diagnostic execution depth levels."""

    READ_ONLY = "read_only"
    PROTOCOL = "protocol"
    PROPERTY = "property"
    WRITE_TEST = "write_test"
    ACTIVE_TEST = "active_test"


# MIoT Service IDs (SIID)
SIID_DEVICE_INFO: Final = 1
SIID_KETTLE: Final = 2
SIID_FUNCTION: Final = 3
SIID_KNOB: Final = 4
SIID_TIMING: Final = 5
SIID_NO_DISTURB: Final = 6

# SIID 2: Kettle Properties (PIID)
PIID_STATUS: Final = 1
PIID_FAULT: Final = 2
PIID_TEMPERATURE: Final = 3
PIID_TARGET_TEMP: Final = 4
PIID_AUTO_KEEP_WARM: Final = 5
PIID_KEEP_WARM_TEMP: Final = 6
PIID_ON: Final = 7

# SIID 3: Function Properties (PIID)
PIID_KEEP_WARM_TIME: Final = 1
PIID_CUSTOM_KNOB_TEMP: Final = 2
PIID_LIFT_REMEMBER_TEMP: Final = 4
PIID_BOILING_REMINDER: Final = 5
PIID_KEEP_WARM_REMINDER: Final = 6
PIID_KETTLE_LIFTING: Final = 7
PIID_EXTENDED_MODE: Final = 8
PIID_WARMING_TIME: Final = 10
PIID_TARGET_MODE: Final = 11
PIID_HEAT_MODE: Final = 12
PIID_BOIL_MODE: Final = 13

# SIID 3: Actions (AIID)
AIID_STOP_WORK: Final = 1

# SIID 3: Events (EIID)
EIID_FAULT_HAPPEN: Final = 1
EIID_BOILING_REMINDER: Final = 2
EIID_KEEP_WARM_REMINDER: Final = 3
EIID_START_BOILING: Final = 4
EIID_START_KEEP_WARM: Final = 5
EIID_BOILING_COMPLETE: Final = 6
EIID_KEEP_WARM_COMPLETE: Final = 7
EIID_START_HEATING: Final = 8

# SIID 4: Knob Setting Properties (PIID)
PIID_KNOB_SEQUENCE: Final = 1
PIID_KNOB_ONE: Final = 2
PIID_KNOB_TWO: Final = 3
PIID_KNOB_THREE: Final = 4
PIID_KNOB_FOUR: Final = 5
PIID_KNOB_FIVE: Final = 6
PIID_KNOB_SIX: Final = 7

KNOB_PIIDS: Final[tuple[int, ...]] = (
    PIID_KNOB_ONE,
    PIID_KNOB_TWO,
    PIID_KNOB_THREE,
    PIID_KNOB_FOUR,
    PIID_KNOB_FIVE,
    PIID_KNOB_SIX,
)

# SIID 5: Local Timing Properties, Actions & Events
PIID_SCENE_SEQUENCE: Final = 1
PIID_SCENE_ONE: Final = 2
PIID_SCENE_TWO: Final = 3
PIID_SCENE_THREE: Final = 4
PIID_SCENE_FOUR: Final = 5
PIID_SCENE_FIVE: Final = 6

SCENE_PIIDS: Final[tuple[int, ...]] = (
    PIID_SCENE_ONE,
    PIID_SCENE_TWO,
    PIID_SCENE_THREE,
    PIID_SCENE_FOUR,
    PIID_SCENE_FIVE,
)

AIID_PUSH_WATER_REMINDER: Final = 1
EIID_DRINK_NOTIFY: Final = 1

# SIID 6: No Disturb Properties
PIID_NO_DISTURB: Final = 1

# Known fault descriptions (numeric mapping unconfirmed except 0)
FAULT_NO_FAULT: Final = 0
KNOWN_DISPLAY_FAULTS: Final[dict[str, str]] = {
    "E1": "Temperature sensor fault",
    "E2": "Heating error",
}

# Event names for Home Assistant event bus
EVENT_DEVICE_EVENT: Final = f"{DOMAIN}_device_event"
EVENT_INFERRED_TRANSITION: Final = f"{DOMAIN}_state_transition"
EVENT_FAULT_DETECTED: Final = f"{DOMAIN}_fault_detected"

# Custom HA Services
SERVICE_BOIL: Final = "boil"
SERVICE_HEAT: Final = "heat"
SERVICE_KEEP_WARM: Final = "keep_warm"
SERVICE_BOIL_WITH_KEEP_WARM: Final = "boil_with_keep_warm"
SERVICE_STOP: Final = "stop"
SERVICE_SET_PRESET: Final = "set_preset"
SERVICE_REFRESH: Final = "refresh"
SERVICE_RUN_DIAGNOSTICS: Final = "run_diagnostics"
SERVICE_EXPORT_DIAGNOSTICS: Final = "export_diagnostics"
