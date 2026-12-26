"""Config flow for Lasian Eriste (local 2WC)."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.data_entry_flow import FlowResult

from .api import Lasian2WCClient, LasianConnectionError, LasianProtocolError
from .const import CONF_ENABLE_SCHEDULE, DEFAULT_HOST, DEFAULT_PORT, DOMAIN

_LOGGER = logging.getLogger(__name__)

STEP_USER_DATA_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_HOST, default=DEFAULT_HOST): str,
        vol.Required(CONF_PORT, default=DEFAULT_PORT): vol.All(
            vol.Coerce(int), vol.Range(min=1, max=65535)
        ),
        vol.Required(CONF_ENABLE_SCHEDULE, default=True): bool,
    }
)


class LasianEristeConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Lasian Eriste."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Handle the initial step."""
        errors: dict[str, str] = {}

        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            port = int(user_input[CONF_PORT])
            enable_schedule = bool(user_input[CONF_ENABLE_SCHEDULE])

            await self.async_set_unique_id(f"{host}:{port}")
            self._abort_if_unique_id_configured()

            client = Lasian2WCClient(host=host, port=port)
            try:
                probe = await client.async_probe()
            except LasianConnectionError:
                errors["base"] = "cannot_connect"
            except LasianProtocolError:
                errors["base"] = "invalid_response"
            except Exception:  # noqa: BLE001
                _LOGGER.exception("Unexpected exception probing Lasian Eriste")
                errors["base"] = "unknown"
            else:
                data: dict[str, Any] = {
                    CONF_HOST: host,
                    CONF_PORT: port,
                    CONF_ENABLE_SCHEDULE: enable_schedule,
                    "firmware": probe.firmware,
                    "initial_setpoint": probe.setpoint_c,
                }
                if probe.status is not None:
                    data["initial_ambient"] = probe.status.ambient_c
                    data["initial_flue"] = probe.status.flue_c
                    data["initial_status_hex"] = probe.status.raw_hex
                if probe.fan_level is not None:
                    data["initial_fan_level"] = probe.fan_level

                return self.async_create_entry(
                    title=f"Lasian Eriste ({host})",
                    data=data,
                )

        return self.async_show_form(
            step_id="user",
            data_schema=STEP_USER_DATA_SCHEMA,
            errors=errors,
        )
