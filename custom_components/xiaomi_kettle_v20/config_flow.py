"""Config flow and options flow for Xiaomi Smart Kettle 2 Pro (Local)."""

from __future__ import annotations

import re
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import CONF_HOST, CONF_NAME
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    BooleanSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .const import (
    CONF_ACTIVE_POLL_INTERVAL,
    CONF_ALLOW_UNATTENDED_HEATING,
    CONF_DEVICE_ID,
    CONF_ENABLE_LAB_SERVICE,
    CONF_IDLE_POLL_INTERVAL,
    CONF_KEEP_WARM_POLL_INTERVAL,
    CONF_MODEL,
    CONF_TOKEN,
    DEFAULT_ACTIVE_POLL_INTERVAL,
    DEFAULT_IDLE_POLL_INTERVAL,
    DEFAULT_KEEP_WARM_POLL_INTERVAL,
    DOMAIN,
    MODEL,
    MODEL_FRIENDLY,
    PIID_FIRMWARE_VERSION,
    PIID_MODEL,
    SIID_DEVICE_INFO,
)
from .miot import MiotDeviceClient, MiotProtocolError

IPV4_RE = re.compile(
    r"^(?:(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)\.){3}(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)$"
)
HEX32_RE = re.compile(r"^[0-9a-fA-F]{32}$")

def _validate_host(host: str) -> bool:
    return bool(IPV4_RE.match(host.strip()))

def _validate_token(token: str) -> bool:
    return bool(HEX32_RE.match(token.strip()))

class XiaomiKettleConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle initial setup config flow for Xiaomi Smart Kettle 2 Pro."""

    VERSION = 1

    async def _async_probe_device(
        self, host: str, token: str
    ) -> tuple[dict[str, Any] | None, str | None]:
        """Perform live handshake and verify model identity."""
        client = MiotDeviceClient(host=host, token=token, timeout=3.0, retries=2)
        try:
            await client.handshake()
            props = await client.get_properties(
                [(SIID_DEVICE_INFO, PIID_MODEL), (SIID_DEVICE_INFO, PIID_FIRMWARE_VERSION)],
                retries=1,
            )
            prop_map = {(p.siid, p.piid): p for p in props}
            model_res = prop_map.get((SIID_DEVICE_INFO, PIID_MODEL))
            fw_res = prop_map.get((SIID_DEVICE_INFO, PIID_FIRMWARE_VERSION))

            detected_model = (
                str(model_res.value).strip()
                if model_res and model_res.ok and model_res.value is not None
                else MODEL
            )
            if detected_model and detected_model != MODEL:
                return None, "unsupported_model"

            fw = (
                str(fw_res.value).strip()
                if fw_res and fw_res.ok and fw_res.value is not None
                else ""
            )
            return {
                "device_id": client.device_id,
                "model": detected_model or MODEL,
                "fw_version": fw,
            }, None
        except MiotProtocolError as err:
            msg = str(err).lower()
            if "decrypt" in msg or "token" in msg or "padding" in msg:
                return None, "invalid_auth"
            return None, "cannot_connect"
        except Exception:
            return None, "unknown"
        finally:
            await client.close()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the initial configuration step."""
        errors: dict[str, str] = {}

        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            token = user_input[CONF_TOKEN].strip().lower()
            name = (user_input.get(CONF_NAME) or MODEL_FRIENDLY).strip()

            if not _validate_host(host):
                errors[CONF_HOST] = "invalid_host"
            elif not _validate_token(token):
                errors[CONF_TOKEN] = "invalid_token"
            else:
                info, err = await self._async_probe_device(host, token)
                if err is not None:
                    errors["base"] = err
                else:
                    assert info is not None
                    unique_id = f"{MODEL}_{info['device_id']:08x}"
                    await self.async_set_unique_id(unique_id)
                    self._abort_if_unique_id_configured(updates={CONF_HOST: host})

                    return self.async_create_entry(
                        title=name,
                        data={
                            CONF_HOST: host,
                            CONF_TOKEN: token,
                            CONF_NAME: name,
                            CONF_DEVICE_ID: info["device_id"],
                            CONF_MODEL: info["model"],
                        },
                        options={
                            CONF_ALLOW_UNATTENDED_HEATING: False,
                            CONF_ACTIVE_POLL_INTERVAL: DEFAULT_ACTIVE_POLL_INTERVAL,
                            CONF_KEEP_WARM_POLL_INTERVAL: DEFAULT_KEEP_WARM_POLL_INTERVAL,
                            CONF_IDLE_POLL_INTERVAL: DEFAULT_IDLE_POLL_INTERVAL,
                            CONF_ENABLE_LAB_SERVICE: False,
                        },
                    )

        schema = vol.Schema(
            {
                vol.Required(CONF_HOST): TextSelector(
                    TextSelectorConfig(type=TextSelectorType.TEXT)
                ),
                vol.Required(CONF_TOKEN): TextSelector(
                    TextSelectorConfig(type=TextSelectorType.PASSWORD)
                ),
                vol.Optional(CONF_NAME, default=MODEL_FRIENDLY): TextSelector(
                    TextSelectorConfig(type=TextSelectorType.TEXT)
                ),
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Return options flow handler."""
        return XiaomiKettleOptionsFlow()

class XiaomiKettleOptionsFlow(OptionsFlow):
    """Handle runtime options for Xiaomi Smart Kettle 2 Pro."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manage polling intervals and safety toggles."""
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)

        opts = self.config_entry.options
        schema = vol.Schema(
            {
                vol.Optional(
                    CONF_ACTIVE_POLL_INTERVAL,
                    default=opts.get(
                        CONF_ACTIVE_POLL_INTERVAL, DEFAULT_ACTIVE_POLL_INTERVAL
                    ),
                ): NumberSelector(
                    NumberSelectorConfig(min=1, max=30, step=1, mode=NumberSelectorMode.SLIDER)
                ),
                vol.Optional(
                    CONF_KEEP_WARM_POLL_INTERVAL,
                    default=opts.get(
                        CONF_KEEP_WARM_POLL_INTERVAL, DEFAULT_KEEP_WARM_POLL_INTERVAL
                    ),
                ): NumberSelector(
                    NumberSelectorConfig(min=1, max=60, step=1, mode=NumberSelectorMode.SLIDER)
                ),
                vol.Optional(
                    CONF_IDLE_POLL_INTERVAL,
                    default=opts.get(
                        CONF_IDLE_POLL_INTERVAL, DEFAULT_IDLE_POLL_INTERVAL
                    ),
                ): NumberSelector(
                    NumberSelectorConfig(min=1, max=300, step=1, mode=NumberSelectorMode.BOX)
                ),
                vol.Optional(
                    CONF_ALLOW_UNATTENDED_HEATING,
                    default=opts.get(CONF_ALLOW_UNATTENDED_HEATING, False),
                ): BooleanSelector(),
                vol.Optional(
                    CONF_ENABLE_LAB_SERVICE,
                    default=opts.get(CONF_ENABLE_LAB_SERVICE, False),
                ): BooleanSelector(),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
