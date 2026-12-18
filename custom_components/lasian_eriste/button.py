"""On-demand read button for Lasian Eriste (zero automatic polling)."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import LasianRuntimeData, async_refresh_status, build_device_info
from .const import DOMAIN


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the manual read button."""
    runtime_data: LasianRuntimeData = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([LasianRefreshButton(runtime_data)])


class LasianRefreshButton(ButtonEntity):
    """Button triggering a single read-only 0310 + 0312005A poll."""

    _attr_should_poll = False
    _attr_has_entity_name = True
    _attr_name = "Lire le poêle maintenant"
    _attr_icon = "mdi:refresh"

    def __init__(self, runtime_data: LasianRuntimeData) -> None:
        self._runtime_data = runtime_data
        self._attr_unique_id = f"{runtime_data.host}_{runtime_data.port}_refresh_now"
        self._attr_device_info = build_device_info(runtime_data)

    async def async_press(self) -> None:
        """Read current stove status and setpoint on demand."""
        await async_refresh_status(self.hass, self._runtime_data)
