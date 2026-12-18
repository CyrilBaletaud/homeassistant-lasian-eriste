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
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_track_time_change
from homeassistant.util import dt as dt_util

from .api import Lasian2WCClient, LasianError, StoveStatus, parse_status_record
from .const import (
    ATTR_ENTRY_ID,
    ATTR_TEMPERATURE,
    CONF_ENABLE_SCHEDULE,
    DEFAULT_PORT,
    DOMAIN,
    MAX_TEMP,
    MIN_TEMP,
    SERVICE_SET_TEMPERATURE,
    SIGNAL_UPDATE,
)
from .schedule import ScheduleSlot, build_slots_from_options, slots_to_options

_LOGGER = logging.getLogger(__name__)

PLATFORMS: tuple[Platform, ...] = (
    Platform.SENSOR,
    Platform.TIME,
    Platform.NUMBER,
    Platform.SWITCH,
    Platform.BUTTON,
)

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

    entry: ConfigEntry
    entry_id: str
    client: Lasian2WCClient
    host: str
    port: int
    firmware: str | None
    schedule_enabled: bool
    slots: dict[str, ScheduleSlot]
    last_setpoint_c: float | None = None
    ambient_c: float | None = None
    stove_status: StoveStatus | None = None
    last_updated_at: str | None = None
    last_source: str | None = None
    last_status: str = "idle"
    unsubscribers: list[Callable[[], None]] = field(default_factory=list)


def build_device_info(runtime_data: LasianRuntimeData) -> DeviceInfo:
    """Return shared DeviceInfo for all Lasian Eriste entities."""
    return DeviceInfo(
        identifiers={(DOMAIN, f"{runtime_data.host}:{runtime_data.port}")},
        name=f"Lasian Eriste ({runtime_data.host})",
        manufacturer="Lasian (TiEmme 2WC)",
        model="Eriste",
        sw_version=runtime_data.firmware,
    )


def arm_schedule_timers(hass: HomeAssistant, runtime_data: LasianRuntimeData) -> None:
    """Clear existing time-change listeners and re-arm active schedule slots."""
    for unsub in runtime_data.unsubscribers:
        unsub()
    runtime_data.unsubscribers.clear()

    if not runtime_data.schedule_enabled:
        return

    for slot in runtime_data.slots.values():
        @callback
        def _schedule_callback(
            _now: Any,
            slot_key: str = slot.key,
        ) -> None:
            current_slot = runtime_data.slots.get(slot_key)
            if current_slot is None or not runtime_data.schedule_enabled:
                return
            source = (
                f"schedule_{current_slot.key}_"
                f"{current_slot.hour:02d}:{current_slot.minute:02d}"
            )

            async def _run_scheduled() -> None:
                try:
                    await async_apply_setpoint(
                        hass,
                        runtime_data,
                        current_slot.temperature_c,
                        source=source,
                    )
                except LasianError:
                    # Already logged and stored in runtime_data.last_status
                    pass

            hass.async_create_task(_run_scheduled())

        unsub = async_track_time_change(
            hass,
            _schedule_callback,
            hour=slot.hour,
            minute=slot.minute,
            second=0,
        )
        runtime_data.unsubscribers.append(unsub)


async def async_update_schedule_config(
    hass: HomeAssistant,
    runtime_data: LasianRuntimeData,
) -> None:
    """Persist schedule slots/enabled state in entry options, re-arm timers, notify UI."""
    options = slots_to_options(
        runtime_data.schedule_enabled,
        list(runtime_data.slots.values()),
    )
    hass.config_entries.async_update_entry(runtime_data.entry, options=options)
    arm_schedule_timers(hass, runtime_data)
    async_dispatcher_send(
        hass,
        SIGNAL_UPDATE.format(entry_id=runtime_data.entry_id),
    )


async def async_apply_setpoint(
    hass: HomeAssistant,
    runtime_data: LasianRuntimeData,
    temperature_c: float,
    *,
    source: str,
) -> None:
    """Apply a target temperature to the stove and notify passive entities."""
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


async def async_refresh_status(
    hass: HomeAssistant,
    runtime_data: LasianRuntimeData,
    *,
    source: str = "manual_refresh",
) -> None:
    """Read 0310 + 0312005A once on demand and update passive telemetry sensors."""
    try:
        status, setpoint_c, _, _ = await runtime_data.client.async_read_status_and_setpoint()
        runtime_data.stove_status = status
        runtime_data.ambient_c = status.ambient_c
        runtime_data.last_setpoint_c = setpoint_c
        runtime_data.last_updated_at = dt_util.utcnow().isoformat()
        runtime_data.last_source = source
        runtime_data.last_status = (
            f"refreshed ({status.state_label}, ambiante={status.ambient_c:.1f} °C, "
            f"consigne={setpoint_c:.1f} °C)"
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
        runtime_data.last_status = f"refresh error: {err}"
        _LOGGER.error(
            "Failed refreshing Lasian Eriste (%s): %s",
            runtime_data.host,
            err,
        )
        raise HomeAssistantError(str(err)) from err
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
    schedule_enabled: bool = bool(
        entry.options.get(
            CONF_ENABLE_SCHEDULE,
            entry.data.get(CONF_ENABLE_SCHEDULE, True),
        )
    )
    firmware: str | None = entry.data.get("firmware")
    initial_setpoint: float | None = entry.data.get("initial_setpoint")
    initial_ambient: float | None = entry.data.get("initial_ambient")

    initial_status: StoveStatus | None = None
    raw_status_hex: str | None = entry.data.get("initial_status_hex")
    if isinstance(raw_status_hex, str) and raw_status_hex:
        try:
            initial_status = parse_status_record(raw_status_hex)
        except LasianError:
            initial_status = None

    slot_list = build_slots_from_options(entry.options)
    slots = {slot.key: slot for slot in slot_list}

    client = Lasian2WCClient(host=host, port=port)
    runtime_data = LasianRuntimeData(
        entry=entry,
        entry_id=entry.entry_id,
        client=client,
        host=host,
        port=port,
        firmware=firmware,
        schedule_enabled=schedule_enabled,
        slots=slots,
        last_setpoint_c=initial_setpoint,
        ambient_c=initial_status.ambient_c if initial_status else initial_ambient,
        stove_status=initial_status,
        last_source="initial_probe" if initial_setpoint is not None else None,
        last_status="ready (zero polling)" if initial_setpoint is not None else "idle",
    )

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = runtime_data
    arm_schedule_timers(hass, runtime_data)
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
