"""The Lasian Eriste (local 2WC) integration."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
import logging
from pathlib import Path
from time import monotonic
from typing import Any

import voluptuous as vol

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PORT, EVENT_HOMEASSISTANT_STARTED, Platform
from homeassistant.core import CoreState, HomeAssistant, ServiceCall, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_call_later, async_track_time_change
from homeassistant.util import dt as dt_util

from .api import Lasian2WCClient, LasianError, StoveStatus, parse_status_record
from .const import (
    ATTR_ENTRY_ID,
    ATTR_FAN_LEVEL,
    ATTR_TEMPERATURE,
    CONF_ENABLE_FAN_AUTO,
    CONF_ENABLE_POLLING,
    CONF_ENABLE_SCHEDULE,
    DEFAULT_PORT,
    DOMAIN,
    FAN_AUTO_LEVEL,
    FAN_LEVEL_TO_OPTION,
    FAN_MIN_LEVEL,
    FAN_REGULATION_ACTIVE_STATES,
    FRONTEND_CARD_FILENAME,
    FRONTEND_CARD_URL,
    FRONTEND_URL_BASE,
    MAX_TEMP,
    MIN_TEMP,
    POLL_INTERVAL_IDLE_S,
    POLL_STARTUP_DELAY_S,
    SERVICE_SET_FAN_LEVEL,
    SERVICE_SET_TEMPERATURE,
    SIGNAL_UPDATE,
)
from .fan_control import compute_poll_interval, decide_fan_level
from .schedule import ScheduleSlot, build_slots_from_options, slots_to_options

_LOGGER = logging.getLogger(__name__)

PLATFORMS: tuple[Platform, ...] = (
    Platform.SENSOR,
    Platform.TIME,
    Platform.NUMBER,
    Platform.SELECT,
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

SERVICE_SET_FAN_LEVEL_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_FAN_LEVEL): vol.All(
            vol.Coerce(int),
            vol.Range(min=FAN_MIN_LEVEL, max=FAN_AUTO_LEVEL),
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
    polling_enabled: bool = True
    fan_auto_enabled: bool = False
    last_setpoint_c: float | None = None
    ambient_c: float | None = None
    flue_c: int | None = None
    fan_level: int | None = None
    standby_enabled: bool | None = None
    stove_status: StoveStatus | None = None
    fan_auto_status: str = "idle"
    last_fan_change_mono: float | None = None
    poll_interval_s: int = POLL_INTERVAL_IDLE_S
    poll_unsub: Callable[[], None] | None = None
    unloaded: bool = False
    last_updated_at: str | None = None
    last_poll_at: str | None = None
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


def arm_polling_timer(
    hass: HomeAssistant,
    runtime_data: LasianRuntimeData,
    *,
    delay_s: int | None = None,
) -> None:
    """Cancel any pending poll timer and re-arm adaptive read-only polling."""
    if runtime_data.poll_unsub is not None:
        runtime_data.poll_unsub()
        runtime_data.poll_unsub = None

    if runtime_data.unloaded or not runtime_data.polling_enabled:
        return

    state_code = (
        runtime_data.stove_status.state_code
        if runtime_data.stove_status is not None
        else None
    )
    cadence_s = compute_poll_interval(state_code)
    delay = delay_s if delay_s is not None else cadence_s
    runtime_data.poll_interval_s = cadence_s

    @callback
    def _poll_callback(_now: Any) -> None:
        runtime_data.poll_unsub = None
        if runtime_data.unloaded or not runtime_data.polling_enabled:
            return
        hass.async_create_task(_async_poll_cycle(hass, runtime_data))

    runtime_data.poll_unsub = async_call_later(hass, delay, _poll_callback)


async def _async_poll_cycle(
    hass: HomeAssistant,
    runtime_data: LasianRuntimeData,
) -> None:
    """Execute one adaptive read-only telemetry poll and optional fan regulation."""
    if runtime_data.unloaded or not runtime_data.polling_enabled:
        return

    try:
        ok = await async_refresh_status(
            hass,
            runtime_data,
            source="poll",
            raise_on_error=False,
        )

        if (
            ok
            and not runtime_data.unloaded
            and runtime_data.fan_auto_enabled
            and runtime_data.stove_status is not None
        ):
            if runtime_data.stove_status.state_code not in FAN_REGULATION_ACTIVE_STATES:
                runtime_data.last_fan_change_mono = None
            decision = decide_fan_level(
                runtime_data.stove_status.state_code,
                runtime_data.stove_status.flue_c,
                runtime_data.fan_level,
                runtime_data.last_fan_change_mono,
                monotonic(),
            )
            runtime_data.fan_auto_status = f"{decision.action}: {decision.reason}"
            if decision.action == "apply" and decision.target_level is not None:
                await async_apply_fan_level(
                    hass,
                    runtime_data,
                    decision.target_level,
                    source="fan_auto",
                    raise_on_error=False,
                )
            elif decision.action == "park" and decision.target_level is not None:
                await async_apply_fan_level(
                    hass,
                    runtime_data,
                    decision.target_level,
                    source="fan_auto_park",
                    raise_on_error=False,
                    update_cooldown=False,
                )
            else:
                async_dispatcher_send(
                    hass,
                    SIGNAL_UPDATE.format(entry_id=runtime_data.entry_id),
                )
    finally:
        if (
            not runtime_data.unloaded
            and runtime_data.polling_enabled
            and runtime_data.poll_unsub is None
        ):
            prev_interval = runtime_data.poll_interval_s
            arm_polling_timer(hass, runtime_data)
            if runtime_data.poll_interval_s != prev_interval:
                async_dispatcher_send(
                    hass,
                    SIGNAL_UPDATE.format(entry_id=runtime_data.entry_id),
                )


async def async_update_schedule_config(
    hass: HomeAssistant,
    runtime_data: LasianRuntimeData,
    *,
    poll_delay_s: int | None = None,
) -> None:
    """Persist schedule/polling/fan options, re-arm timers, and notify UI."""
    options = slots_to_options(
        runtime_data.schedule_enabled,
        list(runtime_data.slots.values()),
        polling_enabled=runtime_data.polling_enabled,
        fan_auto_enabled=runtime_data.fan_auto_enabled,
    )
    hass.config_entries.async_update_entry(runtime_data.entry, options=options)
    arm_schedule_timers(hass, runtime_data)
    arm_polling_timer(hass, runtime_data, delay_s=poll_delay_s)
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
    raise_on_error: bool = True,
) -> bool:
    """Read 0310 + 0312005A + 030E023F + 030E02B9 in one batch and update telemetry."""
    try:
        (
            status,
            setpoint_c,
            fan_level,
            standby_enabled,
        ) = await runtime_data.client.async_read_telemetry()
        runtime_data.stove_status = status
        runtime_data.poll_interval_s = compute_poll_interval(status.state_code)
        runtime_data.ambient_c = status.ambient_c
        runtime_data.flue_c = status.flue_c
        runtime_data.fan_level = fan_level
        runtime_data.standby_enabled = standby_enabled
        runtime_data.last_setpoint_c = setpoint_c
        now_iso = dt_util.utcnow().isoformat()
        runtime_data.last_updated_at = now_iso
        runtime_data.last_poll_at = now_iso
        runtime_data.last_source = source
        fan_label = FAN_LEVEL_TO_OPTION.get(fan_level, str(fan_level))
        sb_label = "ON" if standby_enabled else "OFF"
        runtime_data.last_status = (
            f"refreshed ({status.state_label}, fumées={status.flue_c} °C, "
            f"ambiante={status.ambient_c:.1f} °C, consigne={setpoint_c:.1f} °C, "
            f"ventilation={fan_label}, standby={sb_label})"
        )
        _LOGGER.info(
            "Lasian Eriste (%s) [%s]: %s",
            runtime_data.host,
            source,
            runtime_data.last_status,
        )
        return True
    except LasianError as err:
        runtime_data.last_updated_at = dt_util.utcnow().isoformat()
        runtime_data.last_source = source
        runtime_data.last_status = f"refresh error: {err}"
        _LOGGER.error(
            "Failed refreshing Lasian Eriste (%s): %s",
            runtime_data.host,
            err,
        )
        if raise_on_error:
            raise HomeAssistantError(str(err)) from err
        return False
    finally:
        async_dispatcher_send(
            hass,
            SIGNAL_UPDATE.format(entry_id=runtime_data.entry_id),
        )


async def async_apply_fan_level(
    hass: HomeAssistant,
    runtime_data: LasianRuntimeData,
    level: int,
    *,
    source: str,
    raise_on_error: bool = True,
    update_cooldown: bool = True,
) -> None:
    """Apply a target room ventilation level (030E023F) and notify entities."""
    try:
        result = await runtime_data.client.async_set_fan_level(level)
        runtime_data.fan_level = result.applied_level
        runtime_data.last_updated_at = dt_util.utcnow().isoformat()
        runtime_data.last_source = source
        prev_label = FAN_LEVEL_TO_OPTION.get(result.previous_level, str(result.previous_level))
        applied_label = FAN_LEVEL_TO_OPTION.get(result.applied_level, str(result.applied_level))
        if result.changed:
            if update_cooldown:
                runtime_data.last_fan_change_mono = monotonic()
            runtime_data.last_status = (
                f"fan applied ({prev_label} -> {applied_label}, attempts={result.attempts})"
            )
            if source == "fan_auto":
                runtime_data.fan_auto_status = f"applied: {prev_label} -> {applied_label}"
            elif source == "fan_auto_park":
                runtime_data.fan_auto_status = f"parked: {prev_label} -> {applied_label}"
        else:
            runtime_data.last_status = f"fan unchanged ({applied_label})"
            if source == "fan_auto":
                runtime_data.fan_auto_status = f"unchanged: {applied_label}"
            elif source == "fan_auto_park":
                runtime_data.fan_auto_status = f"parked: {applied_label}"
        _LOGGER.info(
            "Lasian Eriste (%s) [%s]: %s",
            runtime_data.host,
            source,
            runtime_data.last_status,
        )
    except LasianError as err:
        runtime_data.last_updated_at = dt_util.utcnow().isoformat()
        runtime_data.last_source = source
        runtime_data.last_status = f"fan error: {err}"
        if source in ("fan_auto", "fan_auto_park"):
            runtime_data.fan_auto_status = f"error: {err}"
        _LOGGER.error(
            "Failed setting Lasian Eriste (%s) fan level to %s [%s]: %s",
            runtime_data.host,
            level,
            source,
            err,
        )
        if raise_on_error:
            raise HomeAssistantError(str(err)) from err
    finally:
        async_dispatcher_send(
            hass,
            SIGNAL_UPDATE.format(entry_id=runtime_data.entry_id),
        )


async def async_apply_standby(
    hass: HomeAssistant,
    runtime_data: LasianRuntimeData,
    enabled: bool,
    *,
    source: str,
    raise_on_error: bool = True,
) -> None:
    """Toggle Stand-by mode (030E02B9) on the stove and notify entities."""
    try:
        result = await runtime_data.client.async_set_standby(enabled)
        runtime_data.standby_enabled = result.applied
        runtime_data.last_updated_at = dt_util.utcnow().isoformat()
        runtime_data.last_source = source
        prev_label = "ON" if result.previous else "OFF"
        applied_label = "ON" if result.applied else "OFF"
        runtime_data.last_status = (
            f"standby applied ({prev_label} -> {applied_label}, attempts={result.attempts})"
            if result.changed
            else f"standby unchanged ({applied_label})"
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
        runtime_data.last_status = f"standby error: {err}"
        _LOGGER.error(
            "Failed setting Lasian Eriste (%s) standby=%s [%s]: %s",
            runtime_data.host,
            enabled,
            source,
            err,
        )
        if raise_on_error:
            raise HomeAssistantError(str(err)) from err
    finally:
        async_dispatcher_send(
            hass,
            SIGNAL_UPDATE.format(entry_id=runtime_data.entry_id),
        )


def _resolve_service_targets(
    hass: HomeAssistant,
    target_entry_id: str | None,
) -> list[LasianRuntimeData]:
    """Return configured runtime entries targeted by a domain service call."""
    entries: dict[str, LasianRuntimeData] = hass.data.get(DOMAIN, {})
    if not entries:
        raise HomeAssistantError("No Lasian Eriste device configured")
    if target_entry_id is not None:
        runtime_data = entries.get(target_entry_id)
        if runtime_data is None:
            raise HomeAssistantError(f"Unknown entry_id: {target_entry_id}")
        return [runtime_data]
    return list(entries.values())


def _register_services(hass: HomeAssistant) -> None:
    """Register domain-level services once."""
    if not hass.services.has_service(DOMAIN, SERVICE_SET_TEMPERATURE):
        async def handle_set_temperature(call: ServiceCall) -> None:
            temperature = float(call.data[ATTR_TEMPERATURE])
            targets = _resolve_service_targets(hass, call.data.get(ATTR_ENTRY_ID))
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

    if not hass.services.has_service(DOMAIN, SERVICE_SET_FAN_LEVEL):
        async def handle_set_fan_level(call: ServiceCall) -> None:
            level = int(call.data[ATTR_FAN_LEVEL])
            targets = _resolve_service_targets(hass, call.data.get(ATTR_ENTRY_ID))
            for runtime_data in targets:
                await async_apply_fan_level(
                    hass,
                    runtime_data,
                    level,
                    source="service",
                )

        hass.services.async_register(
            DOMAIN,
            SERVICE_SET_FAN_LEVEL,
            handle_set_fan_level,
            schema=SERVICE_SET_FAN_LEVEL_SCHEMA,
        )


async def _async_register_lovelace_resource(hass: HomeAssistant) -> bool:
    """Register or update the bundled card in Lovelace storage resources (HA 2026.x safe)."""
    base_url = f"{FRONTEND_URL_BASE}/{FRONTEND_CARD_FILENAME}"
    lovelace = hass.data.get("lovelace")
    resources = getattr(lovelace, "resources", None)
    if resources is None and isinstance(lovelace, dict):
        resources = lovelace.get("resources")

    # Only Storage collections expose async_create_item (ResourceYAMLCollection does not).
    if (
        resources is not None
        and hasattr(resources, "async_items")
        and hasattr(resources, "async_create_item")
    ):
        try:
            if hasattr(resources, "async_get_info"):
                await resources.async_get_info()
            elif getattr(resources, "loaded", True) is False and hasattr(resources, "async_load"):
                await resources.async_load()
            matches = [
                item
                for item in resources.async_items()
                if str(item.get("url", "")).startswith(base_url)
            ]
            if matches:
                primary = matches[0]
                if primary.get("url") != FRONTEND_CARD_URL and hasattr(
                    resources, "async_update_item"
                ):
                    await resources.async_update_item(
                        primary["id"],
                        {"res_type": "module", "url": FRONTEND_CARD_URL},
                    )
                if hasattr(resources, "async_delete_item"):
                    for duplicate in matches[1:]:
                        await resources.async_delete_item(duplicate["id"])
                return True
            await resources.async_create_item(
                {"res_type": "module", "url": FRONTEND_CARD_URL}
            )
            return True
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning(
                "Could not register Lovelace storage resource (%s), falling back to add_extra_js_url",
                err,
            )

    add_extra_js_url(hass, FRONTEND_CARD_URL)
    return False


async def _async_register_frontend(hass: HomeAssistant) -> None:
    """Serve the bundled card and register it once Lovelace is ready."""
    flag_key = f"{DOMAIN}_frontend_registered"
    if hass.data.get(flag_key):
        return
    if getattr(hass, "http", None) is not None:
        frontend_dir = Path(__file__).parent / "frontend"
        await hass.http.async_register_static_paths(
            [
                StaticPathConfig(
                    FRONTEND_URL_BASE,
                    str(frontend_dir),
                    cache_headers=False,
                )
            ]
        )

    if hass.state == CoreState.running:
        await _async_register_lovelace_resource(hass)
    else:
        async def _on_ha_started(_event: Any) -> None:
            await _async_register_lovelace_resource(hass)

        hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STARTED, _on_ha_started)

    hass.data[flag_key] = True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Lasian Eriste from a config entry."""
    host: str = entry.data[CONF_HOST]
    port: int = entry.data.get(CONF_PORT, DEFAULT_PORT)
    schedule_enabled: bool = bool(
        entry.options.get(
            CONF_ENABLE_SCHEDULE,
            entry.data.get(CONF_ENABLE_SCHEDULE, True),
        )
    )
    polling_enabled: bool = bool(entry.options.get(CONF_ENABLE_POLLING, True))
    fan_auto_enabled: bool = bool(entry.options.get(CONF_ENABLE_FAN_AUTO, False))
    firmware: str | None = entry.data.get("firmware")
    initial_setpoint: float | None = entry.data.get("initial_setpoint")
    initial_ambient: float | None = entry.data.get("initial_ambient")
    initial_flue: int | None = entry.data.get("initial_flue")
    initial_fan_level: int | None = entry.data.get("initial_fan_level")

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
        polling_enabled=polling_enabled,
        fan_auto_enabled=fan_auto_enabled,
        last_setpoint_c=initial_setpoint,
        ambient_c=initial_status.ambient_c if initial_status else initial_ambient,
        flue_c=initial_status.flue_c if initial_status else initial_flue,
        fan_level=initial_fan_level,
        stove_status=initial_status,
        poll_interval_s=compute_poll_interval(
            initial_status.state_code if initial_status is not None else None
        ),
        last_source="initial_probe" if initial_setpoint is not None else None,
        last_status="ready" if initial_setpoint is not None else "idle",
    )

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = runtime_data
    arm_schedule_timers(hass, runtime_data)
    _register_services(hass)
    await _async_register_frontend(hass)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    arm_polling_timer(hass, runtime_data, delay_s=POLL_STARTUP_DELAY_S)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry and clean up scheduled and polling callbacks."""
    runtime_data: LasianRuntimeData | None = hass.data.get(DOMAIN, {}).get(entry.entry_id)
    if runtime_data is not None:
        runtime_data.unloaded = True
        if runtime_data.poll_unsub is not None:
            runtime_data.poll_unsub()
            runtime_data.poll_unsub = None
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
            if hass.services.has_service(DOMAIN, SERVICE_SET_FAN_LEVEL):
                hass.services.async_remove(DOMAIN, SERVICE_SET_FAN_LEVEL)

    return unload_ok
