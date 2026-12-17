"""Passive diagnostic sensor for Lasian Eriste (zero polling)."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfTemperature
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import LasianRuntimeData
from .const import DEFAULT_SCHEDULE, DOMAIN, SIGNAL_UPDATE


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the passive setpoint sensor for Lasian Eriste."""
    runtime_data: LasianRuntimeData = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([LasianLastSetpointSensor(runtime_data)])


class LasianLastSetpointSensor(SensorEntity):
    """Diagnostic sensor showing the last setpoint applied (never polls the stove)."""

    _attr_should_poll = False
    _attr_has_entity_name = True
    _attr_name = "Dernière consigne appliquée"
    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS

    def __init__(self, runtime_data: LasianRuntimeData) -> None:
        self._runtime_data = runtime_data
        self._attr_unique_id = f"{runtime_data.host}_{runtime_data.port}_last_setpoint"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{runtime_data.host}:{runtime_data.port}")},
            name=f"Lasian Eriste ({runtime_data.host})",
            manufacturer="Lasian (TiEmme 2WC)",
            model="Eriste",
            sw_version=runtime_data.firmware,
        )

    async def async_added_to_hass(self) -> None:
        """Subscribe to local state updates pushed by the scheduler or service."""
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

    @property
    def native_value(self) -> float | None:
        """Return the last known setpoint temperature in °C."""
        return self._runtime_data.last_setpoint_c

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return schedule and last execution details."""
        return {
            "schedule_enabled": self._runtime_data.enable_schedule,
            "schedule": [
                f"{hour:02d}:{minute:02d} -> {temp:.1f} °C"
                for hour, minute, temp in DEFAULT_SCHEDULE
            ],
            "last_source": self._runtime_data.last_source,
            "last_status": self._runtime_data.last_status,
            "last_updated_at": self._runtime_data.last_updated_at,
        }
