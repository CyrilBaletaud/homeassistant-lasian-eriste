"""Unit tests for Lasian Eriste adjustable schedule helpers."""

from __future__ import annotations

from datetime import datetime, timezone
import importlib.util
from pathlib import Path
import sys
import types
import unittest

ROOT = Path(__file__).resolve().parent.parent
PKG_DIR = ROOT / "custom_components" / "lasian_eriste"


def _load_schedule_module():
    """Load const.py and schedule.py without importing homeassistant."""
    pkg_parent = types.ModuleType("custom_components")
    pkg_parent.__path__ = [str(ROOT / "custom_components")]
    pkg = types.ModuleType("custom_components.lasian_eriste")
    pkg.__path__ = [str(PKG_DIR)]
    sys.modules.setdefault("custom_components", pkg_parent)
    sys.modules["custom_components.lasian_eriste"] = pkg

    const_spec = importlib.util.spec_from_file_location(
        "custom_components.lasian_eriste.const", PKG_DIR / "const.py"
    )
    assert const_spec and const_spec.loader
    const_mod = importlib.util.module_from_spec(const_spec)
    sys.modules["custom_components.lasian_eriste.const"] = const_mod
    const_spec.loader.exec_module(const_mod)

    sched_spec = importlib.util.spec_from_file_location(
        "custom_components.lasian_eriste.schedule", PKG_DIR / "schedule.py"
    )
    assert sched_spec and sched_spec.loader
    sched_mod = importlib.util.module_from_spec(sched_spec)
    sys.modules["custom_components.lasian_eriste.schedule"] = sched_mod
    sched_spec.loader.exec_module(sched_mod)
    return sched_mod


sched = _load_schedule_module()


class TestScheduleHelpers(unittest.TestCase):
    """Tests for schedule serialization and next-slot computation."""

    def test_parse_time_str(self) -> None:
        self.assertEqual(sched.parse_time_str("06:00"), (6, 0))
        self.assertEqual(sched.parse_time_str("21:45"), (21, 45))
        for bad in ("24:00", "12:60", "invalid"):
            with self.assertRaises(ValueError):
                sched.parse_time_str(bad)

    def test_build_slots_defaults_and_custom_options(self) -> None:
        defaults = sched.build_slots_from_options({})
        self.assertEqual(
            [(s.key, s.hour, s.minute, s.temperature_c) for s in defaults],
            [("morning", 6, 0, 20.0), ("evening", 17, 0, 21.0), ("night", 21, 0, 18.0)],
        )

        custom = sched.build_slots_from_options(
            {
                "morning_time": "07:15",
                "morning_temp": 19.5,
                "night_time": "22:30",
                "night_temp": 17.5,
            }
        )
        self.assertEqual(
            [(s.key, s.hour, s.minute, s.temperature_c) for s in custom],
            [("morning", 7, 15, 19.5), ("evening", 17, 0, 21.0), ("night", 22, 30, 17.5)],
        )

        serialized = sched.slots_to_options(False, custom)
        self.assertEqual(
            serialized,
            {
                "enable_schedule": False,
                "morning_time": "07:15",
                "morning_temp": 19.5,
                "evening_time": "17:00",
                "evening_temp": 21.0,
                "night_time": "22:30",
                "night_temp": 17.5,
            },
        )

        serialized_full = sched.slots_to_options(
            True,
            custom,
            polling_enabled=True,
            fan_auto_enabled=True,
        )
        self.assertTrue(serialized_full["enable_schedule"])
        self.assertTrue(serialized_full["enable_polling"])
        self.assertTrue(serialized_full["enable_fan_auto"])

    def test_compute_next_slot_transitions(self) -> None:
        slots = sched.build_slots_from_options({})

        # Before 06:00 -> 06:00 same day
        nxt = sched.compute_next_slot(
            slots, datetime(2026, 12, 18, 5, 30, 0, tzinfo=timezone.utc)
        )
        assert nxt is not None
        self.assertEqual((nxt[0].day, nxt[0].hour, nxt[0].minute, nxt[1].key), (18, 6, 0, "morning"))

        # Exactly at 06:00:00 -> next is 17:00
        nxt = sched.compute_next_slot(
            slots, datetime(2026, 12, 18, 6, 0, 0, tzinfo=timezone.utc)
        )
        assert nxt is not None
        self.assertEqual((nxt[0].day, nxt[0].hour, nxt[1].key), (18, 17, "evening"))

        # After 21:00 -> wraps to 06:00 next day
        nxt = sched.compute_next_slot(
            slots, datetime(2026, 12, 18, 21, 0, 1, tzinfo=timezone.utc)
        )
        assert nxt is not None
        self.assertEqual((nxt[0].day, nxt[0].hour, nxt[1].key), (19, 6, "morning"))

    def test_compute_next_slot_reordered_custom_times(self) -> None:
        slots = sched.build_slots_from_options(
            {
                "morning_time": "08:00",
                "evening_time": "12:30",
                "night_time": "23:15",
            }
        )
        nxt = sched.compute_next_slot(
            slots, datetime(2026, 12, 18, 12, 0, 0, tzinfo=timezone.utc)
        )
        assert nxt is not None
        self.assertEqual((nxt[0].hour, nxt[0].minute, nxt[1].key), (12, 30, "evening"))


if __name__ == "__main__":
    unittest.main()
