"""Time entities for adjustable schedule slots (Lasian Eriste)."""

from __future__ import annotations

from datetime import time as dt_time

from homeassistant.components.time import TimeEntity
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
    """Set up adjustable schedule time entities."""
    runtime_data: LasianRuntimeData = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        [
            LasianScheduleTimeEntity(runtime_data, slot_key)
            for slot_key in runtime_data.slots
        ]
    )


class LasianScheduleTimeEntity(TimeEntity):
    """Adjustable trigger time for one schedule slot."""

    _attr_should_poll = False
    _attr_has_entity_name = True
    _attr_icon = "mdi:clock-outline"

    def __init__(self, runtime_data: LasianRuntimeData, slot_key: str) -> None:
        self._runtime_data = runtime_data
        self._slot_key = slot_key
        slot = runtime_data.slots[slot_key]
        self._attr_name = f"Heure {slot.label}"
        self._attr_unique_id = f"{runtime_data.host}_{runtime_data.port}_time_{slot_key}"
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
    def native_value(self) -> dt_time:
        """Return the configured trigger time."""
        slot = self._runtime_data.slots[self._slot_key]
        return dt_time(hour=slot.hour, minute=slot.minute, second=0)

    async def async_set_value(self, value: dt_time) -> None:
        """Update trigger time, persist options, and re-arm schedule timers."""
        slot = self._runtime_data.slots[self._slot_key]
        slot.hour = value.hour
        slot.minute = value.minute
        await async_update_schedule_config(self.hass, self._runtime_data)
