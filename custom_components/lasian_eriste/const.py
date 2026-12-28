"""Constants for the Lasian Eriste integration."""

from __future__ import annotations

DOMAIN = "lasian_eriste"
INTEGRATION_VERSION = "0.5.5"

FRONTEND_URL_BASE = "/lasian_eriste_frontend"
FRONTEND_CARD_FILENAME = "lasian-eriste-card.js"
FRONTEND_CARD_URL = f"{FRONTEND_URL_BASE}/{FRONTEND_CARD_FILENAME}?v={INTEGRATION_VERSION}"

DEFAULT_HOST = "192.168.1.101"
DEFAULT_PORT = 80
DEFAULT_TIMEOUT = 4.0

CONF_ENABLE_SCHEDULE = "enable_schedule"
CONF_ENABLE_POLLING = "enable_polling"
CONF_ENABLE_FAN_AUTO = "enable_fan_auto"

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
CMD_READ_FAN = "030E023F"
FAN_PREFIX = "0e023f"
CMD_READ_POWER = "030E016C"
POWER_PREFIX = "0e016c"
CMD_READ_FAN_VOLTAGE = "03120002"
FAN_VOLTAGE_PREFIX = "120002"
CMD_READ_STANDBY = "030E02B9"
STANDBY_PREFIX = "0e02b9"
CMD_READ_THERMOSTAT_MODE = "030E0198"

FAN_MIN_LEVEL = 0
FAN_REGULATION_MIN_LEVEL = 1
FAN_MAX_LEVEL = 6
FAN_AUTO_LEVEL = 7
FAN_LEVEL_TO_OPTION: dict[int, str] = {
    0: "V0",
    1: "V1",
    2: "V2",
    3: "V3",
    4: "V4",
    5: "V5",
    6: "V6",
    7: "Auto",
}
FAN_OPTION_TO_LEVEL: dict[str, int] = {v: k for k, v in FAN_LEVEL_TO_OPTION.items()}
FAN_SELECT_OPTIONS: tuple[str, ...] = ("V0", "V1", "V2", "V3", "V4", "V5", "V6", "Auto")

POLL_INTERVAL_ACTIVE_S = 60
POLL_INTERVAL_IDLE_S = 300
POLL_STARTUP_DELAY_S = 5
POLL_IDLE_STATES: frozenset[int] = frozenset({0, 11})

FAN_REGULATION_ACTIVE_STATES: frozenset[int] = frozenset({5})
FAN_PARK_STATES: frozenset[int] = frozenset({0, 1, 2, 3, 4, 6, 7, 10, 11})
FAN_PARK_LEVEL = FAN_REGULATION_MIN_LEVEL
FAN_UP_THRESHOLDS: tuple[tuple[int, int], ...] = (
    (125, 2),
    (145, 3),
    (160, 4),
    (175, 5),
    (190, 6),
)
FAN_HYSTERESIS_C = 6
FAN_COOLDOWN_S = 180.0
FAN_EMERGENCY_FLUE_C = 190

STOVE_STATE_LABELS: dict[int, str] = {
    0: "Arrêt",
    1: "Contrôle initial",
    2: "Allumage",
    3: "Stabilisation",
    4: "Reprise allumage",
    5: "Marche",
    6: "Modulation",
    7: "Extinction",
    8: "Sécurité",
    9: "Défaut",
    10: "Extinction",
    11: "Veille",
}

MIN_TEMP = 10.0
MAX_TEMP = 40.0

SERVICE_SET_TEMPERATURE = "set_temperature"
ATTR_TEMPERATURE = "temperature"
SERVICE_SET_FAN_LEVEL = "set_fan_level"
ATTR_FAN_LEVEL = "level"
ATTR_ENTRY_ID = "entry_id"

SIGNAL_UPDATE = f"{DOMAIN}_update_{{entry_id}}"
