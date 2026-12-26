"""Pure-Python schedule helpers for Lasian Eriste (zero HA dependency)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from .const import (
    CONF_ENABLE_FAN_AUTO,
    CONF_ENABLE_POLLING,
    CONF_ENABLE_SCHEDULE,
    SCHEDULE_SLOTS_DEFAULTS,
)


@dataclass(slots=True)
class ScheduleSlot:
    """Single adjustable daily setpoint slot."""

    key: str
    label: str
    hour: int
    minute: int
    temperature_c: float


def format_time_str(hour: int, minute: int) -> str:
    """Format (hour, minute) as 'HH:MM'."""
    return f"{hour:02d}:{minute:02d}"


def parse_time_str(raw: str) -> tuple[int, int]:
    """Parse 'HH:MM' into validated (hour, minute)."""
    parts = raw.strip().split(":", 1)
    if len(parts) != 2:
        raise ValueError(f"Invalid time string {raw!r}")
    hour = int(parts[0])
    minute = int(parts[1])
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise ValueError(f"Time out of range: {raw!r}")
    return hour, minute


def build_slots_from_options(options: Mapping[str, Any]) -> list[ScheduleSlot]:
    """Build ordered schedule slots from ConfigEntry.options with defaults."""
    slots: list[ScheduleSlot] = []
    for key, label, def_hour, def_min, def_temp in SCHEDULE_SLOTS_DEFAULTS:
        raw_time = options.get(f"{key}_time")
        if isinstance(raw_time, str):
            try:
                hour, minute = parse_time_str(raw_time)
            except ValueError:
                hour, minute = def_hour, def_min
        else:
            hour, minute = def_hour, def_min

        raw_temp = options.get(f"{key}_temp")
        try:
            temp_c = round(float(raw_temp), 1) if raw_temp is not None else def_temp
        except (TypeError, ValueError):
            temp_c = def_temp

        slots.append(
            ScheduleSlot(
                key=key,
                label=label,
                hour=hour,
                minute=minute,
                temperature_c=temp_c,
            )
        )
    return slots


def slots_to_options(
    schedule_enabled: bool,
    slots: Sequence[ScheduleSlot],
    *,
    polling_enabled: bool | None = None,
    fan_auto_enabled: bool | None = None,
) -> dict[str, Any]:
    """Serialize schedule toggle, optional polling/fan toggles, and slots into options."""
    data: dict[str, Any] = {CONF_ENABLE_SCHEDULE: bool(schedule_enabled)}
    if polling_enabled is not None:
        data[CONF_ENABLE_POLLING] = bool(polling_enabled)
    if fan_auto_enabled is not None:
        data[CONF_ENABLE_FAN_AUTO] = bool(fan_auto_enabled)
    for slot in slots:
        data[f"{slot.key}_time"] = format_time_str(slot.hour, slot.minute)
        data[f"{slot.key}_temp"] = round(float(slot.temperature_c), 1)
    return data


def compute_next_slot(
    slots: Sequence[ScheduleSlot],
    now: datetime,
) -> tuple[datetime, ScheduleSlot] | None:
    """Return the earliest upcoming (datetime, slot) strictly after `now`."""
    if not slots:
        return None
    candidates: list[tuple[datetime, ScheduleSlot]] = []
    for day_offset in (0, 1):
        day = now.date() + timedelta(days=day_offset)
        for slot in slots:
            dt = datetime(
                day.year,
                day.month,
                day.day,
                slot.hour,
                slot.minute,
                0,
                tzinfo=now.tzinfo,
            )
            if dt > now:
                candidates.append((dt, slot))
    if not candidates:
        return None
    candidates.sort(key=lambda item: item[0])
    return candidates[0]
