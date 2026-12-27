"""Switch entities for schedule, adaptive polling, and fan auto-regulation."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import (
    LasianRuntimeData,
    async_apply_standby,
    async_update_schedule_config,
    build_device_info,
)
from .const import DOMAIN, SIGNAL_UPDATE


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Lasian Eriste control switches."""
    runtime_data: LasianRuntimeData = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        [
            LasianScheduleSwitch(runtime_data),
            LasianPollingSwitch(runtime_data),
            LasianFanAutoSwitch(runtime_data),
            LasianStandbySwitch(runtime_data),
        ]
    )


class LasianBaseSwitch(SwitchEntity):
    """Shared base class for passive Lasian Eriste switches."""

    _attr_should_poll = False
    _attr_has_entity_name = True

    def __init__(self, runtime_data: LasianRuntimeData) -> None:
        self._runtime_data = runtime_data
        self._attr_device_info = build_device_info(runtime_data)

    async def async_added_to_hass(self) -> None:
        """Subscribe to runtime state updates."""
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


class LasianScheduleSwitch(LasianBaseSwitch):
    """Switch enabling or pausing the daily schedule."""

    _attr_name = "Programmation active"
    _attr_icon = "mdi:calendar-clock"

    def __init__(self, runtime_data: LasianRuntimeData) -> None:
        super().__init__(runtime_data)
        self._attr_unique_id = f"{runtime_data.host}_{runtime_data.port}_schedule_enabled"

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


class LasianPollingSwitch(LasianBaseSwitch):
    """Switch enabling or pausing adaptive read-only telemetry polling."""

    _attr_name = "Suivi temps réel"
    _attr_icon = "mdi:pulse"

    def __init__(self, runtime_data: LasianRuntimeData) -> None:
        super().__init__(runtime_data)
        self._attr_unique_id = f"{runtime_data.host}_{runtime_data.port}_polling_enabled"

    @property
    def is_on(self) -> bool:
        """Return True if adaptive polling is enabled."""
        return self._runtime_data.polling_enabled

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Enable adaptive read-only polling."""
        self._runtime_data.polling_enabled = True
        await async_update_schedule_config(self.hass, self._runtime_data, poll_delay_s=5)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Disable adaptive polling and automatic fan regulation."""
        self._runtime_data.polling_enabled = False
        self._runtime_data.fan_auto_enabled = False
        self._runtime_data.fan_auto_status = "disabled"
        await async_update_schedule_config(self.hass, self._runtime_data)


class LasianFanAutoSwitch(LasianBaseSwitch):
    """Switch enabling or pausing flue-temperature fan regulation."""

    _attr_name = "Asservissement ventilation"
    _attr_icon = "mdi:fan-auto"

    def __init__(self, runtime_data: LasianRuntimeData) -> None:
        super().__init__(runtime_data)
        self._attr_unique_id = f"{runtime_data.host}_{runtime_data.port}_fan_auto_enabled"

    @property
    def is_on(self) -> bool:
        """Return True if automatic fan regulation is enabled."""
        return self._runtime_data.fan_auto_enabled

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Enable fan auto-regulation (ensuring polling is active) and evaluate soon."""
        self._runtime_data.fan_auto_enabled = True
        self._runtime_data.polling_enabled = True
        self._runtime_data.last_fan_change_mono = None
        self._runtime_data.fan_auto_status = "armed"
        await async_update_schedule_config(self.hass, self._runtime_data, poll_delay_s=5)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Pause automatic fan regulation so manual V control has priority."""
        self._runtime_data.fan_auto_enabled = False
        self._runtime_data.fan_auto_status = "disabled"
        await async_update_schedule_config(self.hass, self._runtime_data)


class LasianStandbySwitch(LasianBaseSwitch):
    """Switch toggling the stove Stand-by mode (register 030E02B9)."""

    _attr_name = "Stand-by"
    _attr_icon = "mdi:power-standby"

    def __init__(self, runtime_data: LasianRuntimeData) -> None:
        super().__init__(runtime_data)
        self._attr_unique_id = f"{runtime_data.host}_{runtime_data.port}_standby"

    @property
    def is_on(self) -> bool | None:
        """Return True if Stand-by mode is enabled on the stove."""
        return self._runtime_data.standby_enabled

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Enable Stand-by mode (Modulation + Standby)."""
        await async_apply_standby(
            self.hass,
            self._runtime_data,
            True,
            source="switch",
        )

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Disable Stand-by mode (Modulation only)."""
        await async_apply_standby(
            self.hass,
            self._runtime_data,
            False,
            source="switch",
        )
