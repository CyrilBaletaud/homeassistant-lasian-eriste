"""Passive diagnostic and telemetry sensors for Lasian Eriste (zero polling)."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfTemperature
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from . import LasianRuntimeData, build_device_info
from .const import DOMAIN, SIGNAL_UPDATE
from .schedule import compute_next_slot


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up passive sensors for Lasian Eriste."""
    runtime_data: LasianRuntimeData = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        [
            LasianLastSetpointSensor(runtime_data),
            LasianNextScheduleSensor(runtime_data),
            LasianAmbientTempSensor(runtime_data),
            LasianFlueTempSensor(runtime_data),
            LasianStoveStateSensor(runtime_data),
        ]
    )


class LasianBaseSensor(SensorEntity):
    """Shared base class for passive Lasian Eriste sensors."""

    _attr_should_poll = False
    _attr_has_entity_name = True

    def __init__(self, runtime_data: LasianRuntimeData) -> None:
        self._runtime_data = runtime_data
        self._attr_device_info = build_device_info(runtime_data)

    async def async_added_to_hass(self) -> None:
        """Subscribe to local state updates pushed by scheduler, button, or service."""
        @callback
        def _handle_update() -> None:
            self.async_write_ha_state()

        self.async_on_remove(
            async_dispatcher_connect(
                self.hass,
                SIGNAL_UPDATE.format(entry_id=self._runtime_data.entry_id),
                _handle_update,
            )
        )


class LasianLastSetpointSensor(LasianBaseSensor):
    """Last setpoint temperature applied or read from the stove."""

    _attr_name = "Dernière consigne appliquée"
    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS

    def __init__(self, runtime_data: LasianRuntimeData) -> None:
        super().__init__(runtime_data)
        self._attr_unique_id = f"{runtime_data.host}_{runtime_data.port}_last_setpoint"

    @property
    def native_value(self) -> float | None:
        """Return the last known setpoint temperature in °C."""
        return self._runtime_data.last_setpoint_c

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return schedule and last execution details."""
        return {
            "schedule_enabled": self._runtime_data.schedule_enabled,
            "schedule": [
                f"{slot.label} {slot.hour:02d}:{slot.minute:02d} -> {slot.temperature_c:.1f} °C"
                for slot in self._runtime_data.slots.values()
            ],
            "last_source": self._runtime_data.last_source,
            "last_status": self._runtime_data.last_status,
            "last_updated_at": self._runtime_data.last_updated_at,
        }


class LasianNextScheduleSensor(LasianBaseSensor):
    """Next scheduled slot summary."""

    _attr_name = "Prochain créneau"
    _attr_icon = "mdi:calendar-arrow-right"

    def __init__(self, runtime_data: LasianRuntimeData) -> None:
        super().__init__(runtime_data)
        self._attr_unique_id = f"{runtime_data.host}_{runtime_data.port}_next_schedule"

    @property
    def native_value(self) -> str:
        """Return formatted next scheduled event or 'Désactivé'."""
        if not self._runtime_data.schedule_enabled:
            return "Désactivé"
        nxt = compute_next_slot(
            list(self._runtime_data.slots.values()),
            dt_util.now(),
        )
        if nxt is None:
            return "Aucun"
        dt, slot = nxt
        return f"{dt.hour:02d}:{dt.minute:02d} → {slot.temperature_c:.1f} °C"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return next slot details."""
        if not self._runtime_data.schedule_enabled:
            return {"schedule_enabled": False}
        nxt = compute_next_slot(
            list(self._runtime_data.slots.values()),
            dt_util.now(),
        )
        if nxt is None:
            return {"schedule_enabled": True}
        dt, slot = nxt
        return {
            "schedule_enabled": True,
            "next_at": dt.isoformat(),
            "slot_key": slot.key,
            "slot_label": slot.label,
            "target_temperature_c": slot.temperature_c,
        }


class LasianAmbientTempSensor(LasianBaseSensor):
    """Ambient temperature from 0310 (updated by adaptive poll / button / probe)."""

    _attr_name = "Température ambiante"
    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS

    def __init__(self, runtime_data: LasianRuntimeData) -> None:
        super().__init__(runtime_data)
        self._attr_unique_id = f"{runtime_data.host}_{runtime_data.port}_ambient_temp"

    @property
    def native_value(self) -> float | None:
        """Return last read ambient temperature in °C."""
        return self._runtime_data.ambient_c


class LasianFlueTempSensor(LasianBaseSensor):
    """Flue gas temperature from 0310 (updated by adaptive poll / button / probe)."""

    _attr_name = "Température fumées"
    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_icon = "mdi:fire"

    def __init__(self, runtime_data: LasianRuntimeData) -> None:
        super().__init__(runtime_data)
        self._attr_unique_id = f"{runtime_data.host}_{runtime_data.port}_flue_temp"

    @property
    def native_value(self) -> int | None:
        """Return last read flue gas temperature in °C."""
        return self._runtime_data.flue_c

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return adaptive polling and fan regulation diagnostics."""
        return {
            "fan_auto_enabled": self._runtime_data.fan_auto_enabled,
            "fan_auto_status": self._runtime_data.fan_auto_status,
            "polling_enabled": self._runtime_data.polling_enabled,
            "poll_interval_s": self._runtime_data.poll_interval_s,
            "last_poll_at": self._runtime_data.last_poll_at,
        }


class LasianStoveStateSensor(LasianBaseSensor):
    """Stove operating state from 0310 byte b5 (updated on demand / probe)."""

    _attr_name = "État du poêle"
    _attr_icon = "mdi:stove"

    def __init__(self, runtime_data: LasianRuntimeData) -> None:
        super().__init__(runtime_data)
        self._attr_unique_id = f"{runtime_data.host}_{runtime_data.port}_stove_state"

    @property
    def native_value(self) -> str | None:
        """Return human-readable stove state label."""
        status = self._runtime_data.stove_status
        return status.state_label if status is not None else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return raw diagnostic fields from 0310."""
        status = self._runtime_data.stove_status
        if status is None:
            return {}
        return {
            "state_code": status.state_code,
            "b2": status.b2,
            "stove_clock": status.stove_clock,
            "raw_hex": status.raw_hex,
        }
