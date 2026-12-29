"""Pytest fixtures and lightweight HA shims for standalone unit testing."""

from __future__ import annotations

import sys
import types
from unittest.mock import MagicMock

import pytest

# Provide minimal Home Assistant module shims when running fast unit tests
# without full Home Assistant core installed in CI.
if "homeassistant" not in sys.modules:
    ha_mod = types.ModuleType("homeassistant")
    sys.modules["homeassistant"] = ha_mod

    for sub in (
        "core",
        "const",
        "config_entries",
        "exceptions",
        "helpers",
        "helpers.update_coordinator",
        "helpers.device_registry",
        "helpers.entity_platform",
        "helpers.issue_registry",
        "helpers.typing",
        "components",
        "components.diagnostics",
        "components.sensor",
        "components.binary_sensor",
        "components.switch",
        "components.number",
        "components.select",
        "components.button",
    ):
        mod = types.ModuleType(f"homeassistant.{sub}")
        sys.modules[f"homeassistant.{sub}"] = mod

    sys.modules["homeassistant.const"].CONF_HOST = "host"  # type: ignore[attr-defined]
    sys.modules["homeassistant.const"].CONF_NAME = "name"  # type: ignore[attr-defined]
    sys.modules["homeassistant.const"].__version__ = "2025.1.0"  # type: ignore[attr-defined]
    sys.modules["homeassistant.core"].HomeAssistant = MagicMock  # type: ignore[attr-defined]
    sys.modules["homeassistant.components.diagnostics"].async_redact_data = (  # type: ignore[attr-defined]
        lambda data, to_redact: {
            k: ("**REDACTED**" if k in to_redact else v) for k, v in data.items()
        }
    )

@pytest.fixture
def sample_token() -> str:
    """Return a valid 32-character hexadecimal test token."""
    return "0123456789abcdef0123456789abcdef"
