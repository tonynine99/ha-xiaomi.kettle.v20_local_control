"""Config flow for Xiaomi Smart Kettle 2 Pro (local IP + 32-char token)."""

from __future__ import annotations

import ipaddress
import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_HOST, CONF_NAME
from homeassistant.core import callback

from .const import CONF_TOKEN, DEFAULT_PORT, DOMAIN
from .device import KettleDevice, UnsupportedModelError
from .miot import MiotClient
from .models import DeviceIdentity
from .protocol import InvalidTokenError, validate_token
from .transport import DeviceUnreachableError, MiioUdpTransport

_LOGGER = logging.getLogger(__name__)

STEP_USER_DATA_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_HOST): str,
        vol.Required(CONF_TOKEN): str,
        vol.Optional(CONF_NAME, default="Xiaomi Smart Kettle 2 Pro"): str,
    }
)


def _validate_ip(host: str) -> str:
    """Validate that host is a clean IPv4 address."""
    cleaned = host.strip()
    try:
        addr = ipaddress.ip_address(cleaned)
    except ValueError as err:
        raise ValueError("invalid_ip") from err
    if addr.version != 4:
        raise ValueError("invalid_ip")
    return cleaned


async def _validate_and_probe(host: str, token: str) -> tuple[str, str, DeviceIdentity]:
    """Validate inputs and perform live local handshake + model identification."""
    clean_host = _validate_ip(host)
    clean_token = token.strip().lower()
    validate_token(clean_token)

    transport = MiioUdpTransport(host=clean_host, token=clean_token, port=DEFAULT_PORT)
    miot = MiotClient(transport)
    device = KettleDevice(miot)
    identity = await device.identify(strict_model=True)
    return clean_host, clean_token, identity


class XiaomiKettleConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Xiaomi Smart Kettle 2 Pro."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry):
        """Return the options flow handler."""
        from .options_flow import XiaomiKettleOptionsFlow

        return XiaomiKettleOptionsFlow()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the initial step where user enters IP and 32-char token."""
        errors: dict[str, str] = {}

        if user_input is not None:
            try:
                clean_host, clean_token, identity = await _validate_and_probe(
                    user_input[CONF_HOST], user_input[CONF_TOKEN]
                )
            except ValueError:
                errors["base"] = "invalid_ip"
            except InvalidTokenError:
                errors["base"] = "invalid_token"
            except DeviceUnreachableError:
                errors["base"] = "cannot_connect"
            except UnsupportedModelError:
                errors["base"] = "unsupported_model"
            except Exception:
                _LOGGER.exception("Unexpected error during kettle config flow")
                errors["base"] = "unknown"
            else:
                unique_id = (
                    identity.mac.lower()
                    if identity.mac
                    else (
                        str(identity.device_id)
                        if identity.device_id is not None
                        else clean_host
                    )
                )
                await self.async_set_unique_id(unique_id)
                self._abort_if_unique_id_configured(updates={CONF_HOST: clean_host})

                title = user_input.get(CONF_NAME, "").strip() or "Xiaomi Smart Kettle 2 Pro"
                return self.async_create_entry(
                    title=title,
                    data={
                        CONF_HOST: clean_host,
                        CONF_TOKEN: clean_token,
                        CONF_NAME: title,
                    },
                )

        return self.async_show_form(
            step_id="user",
            data_schema=STEP_USER_DATA_SCHEMA,
            errors=errors,
        )
    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Allow changing IP address or token in-place without deleting integration."""
        errors: dict[str, str] = {}
        reconfigure_entry = self._get_reconfigure_entry()

        if user_input is not None:
            try:
                clean_host, clean_token, _ = await _validate_and_probe(
                    user_input[CONF_HOST], user_input[CONF_TOKEN]
                )
            except ValueError:
                errors["base"] = "invalid_ip"
            except InvalidTokenError:
                errors["base"] = "invalid_token"
            except DeviceUnreachableError:
                errors["base"] = "cannot_connect"
            except UnsupportedModelError:
                errors["base"] = "unsupported_model"
            except Exception:
                _LOGGER.exception("Unexpected error during kettle reconfigure")
                errors["base"] = "unknown"
            else:
                return self.async_update_reload_and_abort(
                    reconfigure_entry,
                    data_updates={
                        CONF_HOST: clean_host,
                        CONF_TOKEN: clean_token,
                    },
                )

        schema = vol.Schema(
            {
                vol.Required(
                    CONF_HOST, default=reconfigure_entry.data.get(CONF_HOST, "")
                ): str,
                vol.Required(CONF_TOKEN): str,
            }
        )
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=schema,
            errors=errors,
        )

    async def async_step_reauth(
        self, entry_data: dict[str, Any]
    ) -> ConfigFlowResult:
        """Handle reauthentication when token becomes invalid."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Prompt user for updated token after auth failure."""
        errors: dict[str, str] = {}
        reauth_entry = self._get_reauth_entry()

        if user_input is not None:
            host = reauth_entry.data[CONF_HOST]
            try:
                clean_host, clean_token, _ = await _validate_and_probe(
                    host, user_input[CONF_TOKEN]
                )
            except InvalidTokenError:
                errors["base"] = "invalid_token"
            except DeviceUnreachableError:
                errors["base"] = "cannot_connect"
            except Exception:
                errors["base"] = "unknown"
            else:
                return self.async_update_reload_and_abort(
                    reauth_entry,
                    data_updates={
                        CONF_HOST: clean_host,
                        CONF_TOKEN: clean_token,
                    },
                )

        schema = vol.Schema({vol.Required(CONF_TOKEN): str})
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=schema,
            errors=errors,
        )
    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Allow changing IP address or token in-place without deleting integration."""
        errors: dict[str, str] = {}
        reconfigure_entry = self._get_reconfigure_entry()

        if user_input is not None:
            try:
                clean_host, clean_token, _ = await _validate_and_probe(
                    user_input[CONF_HOST], user_input[CONF_TOKEN]
                )
            except ValueError:
                errors["base"] = "invalid_ip"
            except InvalidTokenError:
                errors["base"] = "invalid_token"
            except DeviceUnreachableError:
                errors["base"] = "cannot_connect"
            except UnsupportedModelError:
                errors["base"] = "unsupported_model"
            except Exception:
                _LOGGER.exception("Unexpected error during kettle reconfigure")
                errors["base"] = "unknown"
            else:
                return self.async_update_reload_and_abort(
                    reconfigure_entry,
                    data_updates={
                        CONF_HOST: clean_host,
                        CONF_TOKEN: clean_token,
                    },
                )

        schema = vol.Schema(
            {
                vol.Required(
                    CONF_HOST, default=reconfigure_entry.data.get(CONF_HOST, "")
                ): str,
                vol.Required(CONF_TOKEN): str,
            }
        )
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=schema,
            errors=errors,
        )

    async def async_step_reauth(
        self, entry_data: dict[str, Any]
    ) -> ConfigFlowResult:
        """Handle reauthentication when token becomes invalid."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Prompt user for updated token after auth failure."""
        errors: dict[str, str] = {}
        reauth_entry = self._get_reauth_entry()

        if user_input is not None:
            host = reauth_entry.data[CONF_HOST]
            try:
                clean_host, clean_token, _ = await _validate_and_probe(
                    host, user_input[CONF_TOKEN]
                )
            except InvalidTokenError:
                errors["base"] = "invalid_token"
            except DeviceUnreachableError:
                errors["base"] = "cannot_connect"
            except Exception:
                errors["base"] = "unknown"
            else:
                return self.async_update_reload_and_abort(
                    reauth_entry,
                    data_updates={
                        CONF_HOST: clean_host,
                        CONF_TOKEN: clean_token,
                    },
                )

        schema = vol.Schema({vol.Required(CONF_TOKEN): str})
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=schema,
            errors=errors,
        )
