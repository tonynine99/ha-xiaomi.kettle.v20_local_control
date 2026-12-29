"""Options flow for Xiaomi Smart Kettle 2 Pro polling, safety, and diagnostics."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlowResult, OptionsFlow

from .const import (
    CONF_ENABLE_DEV_LAB,
    CONF_SCAN_INTERVAL_ACTIVE,
    CONF_SCAN_INTERVAL_STANDBY,
    CONF_SCAN_INTERVAL_WARM,
    CONF_UNATTENDED_AUTOMATION,
    DEFAULT_POLL_ACTIVE,
    DEFAULT_POLL_STANDBY,
    DEFAULT_POLL_WARM,
)

class XiaomiKettleOptionsFlow(OptionsFlow):
    """Handle options flow for polling intervals, safety, and developer lab."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manage integration options."""
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)

        opts = self.config_entry.options
        schema = vol.Schema(
            {
                vol.Optional(
                    CONF_SCAN_INTERVAL_ACTIVE,
                    default=opts.get(CONF_SCAN_INTERVAL_ACTIVE, DEFAULT_POLL_ACTIVE),
                ): vol.All(vol.Coerce(int), vol.Range(min=2, max=30)),
                vol.Optional(
                    CONF_SCAN_INTERVAL_WARM,
                    default=opts.get(CONF_SCAN_INTERVAL_WARM, DEFAULT_POLL_WARM),
                ): vol.All(vol.Coerce(int), vol.Range(min=3, max=60)),
                vol.Optional(
                    CONF_SCAN_INTERVAL_STANDBY,
                    default=opts.get(CONF_SCAN_INTERVAL_STANDBY, DEFAULT_POLL_STANDBY),
                ): vol.All(vol.Coerce(int), vol.Range(min=5, max=300)),
                vol.Optional(
                    CONF_UNATTENDED_AUTOMATION,
                    default=opts.get(CONF_UNATTENDED_AUTOMATION, False),
                ): bool,
                vol.Optional(
                    CONF_ENABLE_DEV_LAB,
                    default=opts.get(CONF_ENABLE_DEV_LAB, False),
                ): bool,
            }
        )

        return self.async_show_form(step_id="init", data_schema=schema)
