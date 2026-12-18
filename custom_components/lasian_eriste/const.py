"""Constants for the Lasian Eriste integration."""

from __future__ import annotations

DOMAIN = "lasian_eriste"

DEFAULT_HOST = "192.168.1.101"
DEFAULT_PORT = 80
DEFAULT_TIMEOUT = 4.0

CONF_ENABLE_SCHEDULE = "enable_schedule"

# Built-in zero-polling daily schedule: (hour, minute, target_temperature_c)
DEFAULT_SCHEDULE: tuple[tuple[int, int, float], ...] = (
    (6, 0, 20.0),
    (17, 0, 21.0),
    (21, 0, 18.0),
)

# Adjustable schedule slots: (key, French label, default hour, default minute, default temp)
SCHEDULE_SLOTS_DEFAULTS: tuple[tuple[str, str, int, int, float], ...] = (
    ("morning", "Matin", 6, 0, 20.0),
    ("evening", "Soir", 17, 0, 21.0),
    ("night", "Nuit", 21, 0, 18.0),
)

UI_MIN_TEMP = 10.0
UI_MAX_TEMP = 30.0
UI_STEP_TEMP = 0.5

CMD_STATUS = "0310"
CMD_FIRMWARE = "0311"
CMD_READ_SETPOINT = "0312005A"
SETPOINT_PREFIX = "12005a"

STOVE_STATE_LABELS: dict[int, str] = {
    0: "Arrêt",
    5: "Marche",
    6: "Modulation",
    10: "Extinction",
    11: "Veille",
}

MIN_TEMP = 10.0
MAX_TEMP = 40.0

SERVICE_SET_TEMPERATURE = "set_temperature"
ATTR_TEMPERATURE = "temperature"
ATTR_ENTRY_ID = "entry_id"

SIGNAL_UPDATE = f"{DOMAIN}_update_{{entry_id}}"
