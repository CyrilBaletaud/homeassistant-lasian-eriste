"""Switch entity to enable or pause the built-in schedule (Lasian Eriste)."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import LasianRuntimeData, async_update_schedule_config, build_device_info
from .const import DOMAIN, SIGNAL_UPDATE


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the schedule enable switch."""
    runtime_data: LasianRuntimeData = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([LasianScheduleSwitch(runtime_data)])


class LasianScheduleSwitch(SwitchEntity):
    """Switch enabling or pausing the daily schedule."""

    _attr_should_poll = False
    _attr_has_entity_name = True
    _attr_name = "Programmation active"
    _attr_icon = "mdi:calendar-clock"

    def __init__(self, runtime_data: LasianRuntimeData) -> None:
        self._runtime_data = runtime_data
        self._attr_unique_id = f"{runtime_data.host}_{runtime_data.port}_schedule_enabled"
        self._attr_device_info = build_device_info(runtime_data)

    async def async_added_to_hass(self) -> None:
        """Subscribe to schedule config updates."""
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
    def is_on(self) -> bool:
        """Return True if the built-in schedule is enabled."""
        return self._runtime_data.schedule_enabled

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Enable the daily schedule and arm timers."""
        self._runtime_data.schedule_enabled = True
        await async_update_schedule_config(self.hass, self._runtime_data)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Pause the daily schedule and clear timers."""
        self._runtime_data.schedule_enabled = False
        await async_update_schedule_config(self.hass, self._runtime_data)
