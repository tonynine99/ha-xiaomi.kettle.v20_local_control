"""Unit tests for CommandEngine batches, SafetyEngine, presets, and diagnostics."""

from __future__ import annotations

import pytest

from custom_components.xiaomi_kettle_v20.commands import (
    CommandValidationError,
    SafetyBlockError,
    SafetyEngine,
    build_command_batch,
)
from custom_components.xiaomi_kettle_v20.const import (
    OperatingMode,
    PIID_AUTO_KEEP_WARM,
    PIID_BOIL_MODE,
    PIID_HEAT_MODE,
    PIID_KEEP_WARM_TEMP,
    PIID_KEEP_WARM_TIME,
    PIID_TARGET_MODE,
    PIID_TARGET_TEMP,
    SIID_FUNCTION,
    SIID_KETTLE,
)
from custom_components.xiaomi_kettle_v20.diagnostics import mask_ip
from custom_components.xiaomi_kettle_v20.models import (
    CommandRequest,
    KettleLiveState,
    KnobPreset,
)
from custom_components.xiaomi_kettle_v20.presets import (
    PresetValidationError,
    serialize_knob_preset,
)


def test_boil_with_keep_batch_exact_order() -> None:
    """Verify confirmed BOIL_WITH_KEEP property write sequence."""
    batch = build_command_batch(
        CommandRequest(
            mode=OperatingMode.BOIL_WITH_KEEP,
            keep_warm_temp=65,
            keep_warm_time=180,
        )
    )
    assert batch == [
        (SIID_KETTLE, PIID_TARGET_TEMP, 99),
        (SIID_KETTLE, PIID_AUTO_KEEP_WARM, True),
        (SIID_KETTLE, PIID_KEEP_WARM_TEMP, 65),
        (SIID_FUNCTION, PIID_KEEP_WARM_TIME, 180),
        (SIID_FUNCTION, PIID_TARGET_MODE, 1),
        (SIID_FUNCTION, PIID_BOIL_MODE, "99,1,65,180"),
    ]


def test_warm_batch_exact_order() -> None:
    """Verify confirmed WARM property write sequence."""
    batch = build_command_batch(
        CommandRequest(
            mode=OperatingMode.WARM,
            target_temp=75,
            keep_warm_temp=55,
            keep_warm_time=120,
        )
    )
    assert batch == [
        (SIID_KETTLE, PIID_TARGET_TEMP, 75),
        (SIID_KETTLE, PIID_AUTO_KEEP_WARM, False),
        (SIID_KETTLE, PIID_KEEP_WARM_TEMP, 55),
        (SIID_FUNCTION, PIID_KEEP_WARM_TIME, 120),
        (SIID_FUNCTION, PIID_TARGET_MODE, 0),
        (SIID_FUNCTION, PIID_HEAT_MODE, "75,0,55,120"),
    ]


@pytest.mark.parametrize("bad_temp", [39, 100])
def test_command_rejects_out_of_range_temp(bad_temp: int) -> None:
    """Ensure out-of-range target temperature raises CommandValidationError."""
    with pytest.raises(CommandValidationError):
        build_command_batch(CommandRequest(mode=OperatingMode.WARM, target_temp=bad_temp))


@pytest.mark.parametrize("bad_duration", [59, 1441])
def test_command_rejects_out_of_range_duration(bad_duration: int) -> None:
    """Ensure keep-warm duration outside 60..1440 min is rejected without rounding."""
    with pytest.raises(CommandValidationError):
        build_command_batch(
            CommandRequest(mode=OperatingMode.BOIL, keep_warm_time=bad_duration)
        )


def test_safety_engine_blocks_lifted_and_faulted_kettle() -> None:
    """SafetyEngine must block heating when lifted or when hardware fault is active."""
    SafetyEngine.assert_safe_to_heat(KettleLiveState(kettle_lifted=False, fault=0))

    with pytest.raises(SafetyBlockError):
        SafetyEngine.assert_safe_to_heat(KettleLiveState(kettle_lifted=True, fault=0))

    with pytest.raises(SafetyBlockError):
        SafetyEngine.assert_safe_to_heat(KettleLiveState(kettle_lifted=False, fault=2))


def test_preset_serialization_preserves_unicode_and_extra_fields() -> None:
    """Verify Unicode preset names and trailing unknown fields are preserved."""
    preset = KnobPreset(
        slot=2,
        piid=3,
        raw_value="",
        name="Зелёный чай",
        target_temp=80,
        auto_keep_warm=True,
        keep_warm_temp=70,
        keep_warm_time=120,
        extra_fields=["ext1", "99"],
    )
    assert serialize_knob_preset(preset) == "Зелёный чай,80,1,70,120,ext1,99"

    with pytest.raises(PresetValidationError):
        serialize_knob_preset(KnobPreset(slot=1, piid=2, raw_value="", target_temp=25))


def test_ip_masking() -> None:
    """Verify IPv4 masking hides last two octets."""
    assert mask_ip("192.168.1.55") == "192.168.***.***"
