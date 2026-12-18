"""Number entities for adjustable schedule temperatures (Lasian Eriste)."""

from __future__ import annotations

from homeassistant.components.number import NumberDeviceClass, NumberEntity, NumberMode
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfTemperature
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import LasianRuntimeData, async_update_schedule_config, build_device_info
from .const import DOMAIN, SIGNAL_UPDATE, UI_MAX_TEMP, UI_MIN_TEMP, UI_STEP_TEMP


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up adjustable schedule temperature number entities."""
    runtime_data: LasianRuntimeData = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        [
            LasianScheduleTempEntity(runtime_data, slot_key)
            for slot_key in runtime_data.slots
        ]
    )


class LasianScheduleTempEntity(NumberEntity):
    """Adjustable target temperature for one schedule slot."""

    _attr_should_poll = False
    _attr_has_entity_name = True
    _attr_device_class = NumberDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_native_min_value = UI_MIN_TEMP
    _attr_native_max_value = UI_MAX_TEMP
    _attr_native_step = UI_STEP_TEMP
    _attr_mode = NumberMode.BOX
    _attr_icon = "mdi:thermometer"

    def __init__(self, runtime_data: LasianRuntimeData, slot_key: str) -> None:
        self._runtime_data = runtime_data
        self._slot_key = slot_key
        slot = runtime_data.slots[slot_key]
        self._attr_name = f"Consigne {slot.label}"
        self._attr_unique_id = f"{runtime_data.host}_{runtime_data.port}_temp_{slot_key}"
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
    def native_value(self) -> float:
        """Return the configured setpoint temperature for this slot."""
        return self._runtime_data.slots[self._slot_key].temperature_c

    async def async_set_native_value(self, value: float) -> None:
        """Update slot temperature, persist options, and refresh next-slot sensor."""
        slot = self._runtime_data.slots[self._slot_key]
        slot.temperature_c = round(float(value), 1)
        await async_update_schedule_config(self.hass, self._runtime_data)
