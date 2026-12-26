"""Select entity for the internal room ventilation fan level (Lasian Eriste)."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import LasianRuntimeData, async_apply_fan_level, build_device_info
from .const import (
    DOMAIN,
    FAN_LEVEL_TO_OPTION,
    FAN_OPTION_TO_LEVEL,
    FAN_SELECT_OPTIONS,
    SIGNAL_UPDATE,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the room fan level selector entity."""
    runtime_data: LasianRuntimeData = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([LasianFanSelectEntity(runtime_data)])


class LasianFanSelectEntity(SelectEntity):
    """Selectable internal room fan level (V1..V6 or Auto) on register 030E023F."""

    _attr_should_poll = False
    _attr_has_entity_name = True
    _attr_name = "Ventilation"
    _attr_icon = "mdi:fan"
    _attr_options = list(FAN_SELECT_OPTIONS)

    def __init__(self, runtime_data: LasianRuntimeData) -> None:
        self._runtime_data = runtime_data
        self._attr_unique_id = f"{runtime_data.host}_{runtime_data.port}_fan_level"
        self._attr_device_info = build_device_info(runtime_data)

    async def async_added_to_hass(self) -> None:
        """Subscribe to stove state updates."""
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
    def current_option(self) -> str | None:
        """Return currently known fan level option."""
        level = self._runtime_data.fan_level
        if level is None:
            return None
        return FAN_LEVEL_TO_OPTION.get(level)

    async def async_select_option(self, option: str) -> None:
        """Apply the selected ventilation level on the stove."""
        level = FAN_OPTION_TO_LEVEL.get(option)
        if level is None:
            return
        await async_apply_fan_level(
            self.hass,
            self._runtime_data,
            level,
            source="select",
        )
