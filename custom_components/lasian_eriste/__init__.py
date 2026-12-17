"""The Lasian Eriste (local 2WC) integration."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PORT, Platform
from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_track_time_change
from homeassistant.util import dt as dt_util

from .api import Lasian2WCClient, LasianError
from .const import (
    ATTR_ENTRY_ID,
    ATTR_TEMPERATURE,
    CONF_ENABLE_SCHEDULE,
    DEFAULT_PORT,
    DEFAULT_SCHEDULE,
    DOMAIN,
    MAX_TEMP,
    MIN_TEMP,
    SERVICE_SET_TEMPERATURE,
    SIGNAL_UPDATE,
)

_LOGGER = logging.getLogger(__name__)

PLATFORMS: tuple[Platform, ...] = (Platform.SENSOR,)

SERVICE_SET_TEMPERATURE_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_TEMPERATURE): vol.All(
            vol.Coerce(float),
            vol.Range(min=MIN_TEMP, max=MAX_TEMP),
        ),
        vol.Optional(ATTR_ENTRY_ID): cv.string,
    }
)


@dataclass(slots=True)
class LasianRuntimeData:
    """Runtime state for a configured Lasian Eriste stove."""

    entry_id: str
    client: Lasian2WCClient
    host: str
    port: int
    firmware: str | None
    enable_schedule: bool
    last_setpoint_c: float | None = None
    last_updated_at: str | None = None
    last_source: str | None = None
    last_status: str = "idle"
    unsubscribers: list[Callable[[], None]] = field(default_factory=list)


async def async_apply_setpoint(
    hass: HomeAssistant,
    runtime_data: LasianRuntimeData,
    temperature_c: float,
    *,
    source: str,
) -> None:
    """Apply a target temperature to the stove and notify passive sensor."""
    try:
        result = await runtime_data.client.async_set_setpoint(temperature_c)
        runtime_data.last_setpoint_c = result.applied_c
        runtime_data.last_updated_at = dt_util.utcnow().isoformat()
        runtime_data.last_source = source
        runtime_data.last_status = (
            f"applied ({result.previous_c:.1f} -> {result.applied_c:.1f} °C, attempts={result.attempts})"
            if result.changed
            else f"unchanged ({result.applied_c:.1f} °C)"
        )
        _LOGGER.info(
            "Lasian Eriste (%s) [%s]: %s",
            runtime_data.host,
            source,
            runtime_data.last_status,
        )
    except LasianError as err:
        runtime_data.last_updated_at = dt_util.utcnow().isoformat()
        runtime_data.last_source = source
        runtime_data.last_status = f"error: {err}"
        _LOGGER.error(
            "Failed setting Lasian Eriste (%s) to %.1f °C [%s]: %s",
            runtime_data.host,
            temperature_c,
            source,
            err,
        )
        raise
    finally:
        async_dispatcher_send(
            hass,
            SIGNAL_UPDATE.format(entry_id=runtime_data.entry_id),
        )


def _register_services(hass: HomeAssistant) -> None:
    """Register domain-level services once."""
    if hass.services.has_service(DOMAIN, SERVICE_SET_TEMPERATURE):
        return

    async def handle_set_temperature(call: ServiceCall) -> None:
        temperature = float(call.data[ATTR_TEMPERATURE])
        target_entry_id: str | None = call.data.get(ATTR_ENTRY_ID)
        entries: dict[str, LasianRuntimeData] = hass.data.get(DOMAIN, {})
        if not entries:
            raise HomeAssistantError("No Lasian Eriste device configured")

        if target_entry_id is not None:
            runtime_data = entries.get(target_entry_id)
            if runtime_data is None:
                raise HomeAssistantError(f"Unknown entry_id: {target_entry_id}")
            targets = [runtime_data]
        else:
            targets = list(entries.values())

        for runtime_data in targets:
            try:
                await async_apply_setpoint(
                    hass,
                    runtime_data,
                    temperature,
                    source="service",
                )
            except LasianError as err:
                raise HomeAssistantError(str(err)) from err

    hass.services.async_register(
        DOMAIN,
        SERVICE_SET_TEMPERATURE,
        handle_set_temperature,
        schema=SERVICE_SET_TEMPERATURE_SCHEMA,
    )


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Lasian Eriste from a config entry without automatic polling."""
    host: str = entry.data[CONF_HOST]
    port: int = entry.data.get(CONF_PORT, DEFAULT_PORT)
    enable_schedule: bool = entry.data.get(CONF_ENABLE_SCHEDULE, True)
    firmware: str | None = entry.data.get("firmware")
    initial_setpoint: float | None = entry.data.get("initial_setpoint")

    client = Lasian2WCClient(host=host, port=port)
    runtime_data = LasianRuntimeData(
        entry_id=entry.entry_id,
        client=client,
        host=host,
        port=port,
        firmware=firmware,
        enable_schedule=enable_schedule,
        last_setpoint_c=initial_setpoint,
        last_source="initial_probe" if initial_setpoint is not None else None,
        last_status="ready (zero polling)" if initial_setpoint is not None else "idle",
    )

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = runtime_data

    if enable_schedule:
        for hour, minute, target_c in DEFAULT_SCHEDULE:
            @callback
            def _schedule_callback(
                _now: Any,
                target_hour: int = hour,
                target_minute: int = minute,
                temp_c: float = target_c,
            ) -> None:
                source = f"schedule_{target_hour:02d}:{target_minute:02d}"

                async def _run_scheduled() -> None:
                    try:
                        await async_apply_setpoint(
                            hass,
                            runtime_data,
                            temp_c,
                            source=source,
                        )
                    except LasianError:
                        # Already logged and stored in runtime_data.last_status
                        pass

                hass.async_create_task(_run_scheduled())

            unsub = async_track_time_change(
                hass,
                _schedule_callback,
                hour=hour,
                minute=minute,
                second=0,
            )
            runtime_data.unsubscribers.append(unsub)

    _register_services(hass)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry and clean up scheduled callbacks."""
    runtime_data: LasianRuntimeData | None = hass.data.get(DOMAIN, {}).get(entry.entry_id)
    if runtime_data is not None:
        for unsub in runtime_data.unsubscribers:
            unsub()
        runtime_data.unsubscribers.clear()

    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        domain_data: dict[str, LasianRuntimeData] = hass.data.get(DOMAIN, {})
        domain_data.pop(entry.entry_id, None)
        if not domain_data:
            hass.data.pop(DOMAIN, None)
            if hass.services.has_service(DOMAIN, SERVICE_SET_TEMPERATURE):
                hass.services.async_remove(DOMAIN, SERVICE_SET_TEMPERATURE)

    return unload_ok
