"""Home Assistant Repairs integration for connection, auth, and protocol issues."""

from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir

from .const import DOMAIN

ISSUE_AUTH_FAILED = "auth_failed"
ISSUE_DEVICE_UNAVAILABLE = "device_unavailable"
ISSUE_MODEL_MISMATCH = "model_mismatch"
ISSUE_PROTOCOL_ERROR = "protocol_error"

def create_repair_issue(
    hass: HomeAssistant,
    entry_id: str,
    issue_key: str,
    *,
    translation_key: str,
    translation_placeholders: dict[str, str] | None = None,
    severity: ir.IssueSeverity = ir.IssueSeverity.ERROR,
) -> None:
    """Create or update a persistent repair issue for a config entry."""
    ir.async_create_issue(
        hass,
        DOMAIN,
        f"{entry_id}_{issue_key}",
        is_fixable=False,
        is_persistent=False,
        severity=severity,
        translation_key=translation_key,
        translation_placeholders=translation_placeholders or {},
    )

def clear_repair_issue(hass: HomeAssistant, entry_id: str, issue_key: str) -> None:
    """Clear a previously raised repair issue once recovered."""
    ir.async_delete_issue(hass, DOMAIN, f"{entry_id}_{issue_key}")

def clear_all_entry_issues(hass: HomeAssistant, entry_id: str) -> None:
    """Remove all repair issues associated with a config entry."""
    for key in (
        ISSUE_AUTH_FAILED,
        ISSUE_DEVICE_UNAVAILABLE,
        ISSUE_MODEL_MISMATCH,
        ISSUE_PROTOCOL_ERROR,
    ):
        clear_repair_issue(hass, entry_id, key)
