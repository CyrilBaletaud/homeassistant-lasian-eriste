"""Unit tests for Lasian Eriste flue-temperature fan regulation and polling."""

from __future__ import annotations

import importlib.util
from pathlib import Path
import sys
import types
import unittest

ROOT = Path(__file__).resolve().parent.parent
PKG_DIR = ROOT / "custom_components" / "lasian_eriste"


def _load_fan_control_module():
    """Load const.py and fan_control.py without importing homeassistant."""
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

    fc_spec = importlib.util.spec_from_file_location(
        "custom_components.lasian_eriste.fan_control", PKG_DIR / "fan_control.py"
    )
    assert fc_spec and fc_spec.loader
    fc_mod = importlib.util.module_from_spec(fc_spec)
    sys.modules["custom_components.lasian_eriste.fan_control"] = fc_mod
    fc_spec.loader.exec_module(fc_mod)
    return fc_mod


fc = _load_fan_control_module()


class TestFanControl(unittest.TestCase):
    """Tests for adaptive polling interval and flue->fan hysteresis logic."""

    def test_compute_poll_interval(self) -> None:
        self.assertEqual(fc.compute_poll_interval(0), 300)
        self.assertEqual(fc.compute_poll_interval(11), 300)
        for active_state in (2, 3, 5, 6, 7, 10, None):
            self.assertEqual(fc.compute_poll_interval(active_state), 60)

    def test_compute_target_fan_level_rising_thresholds(self) -> None:
        cases = (
            (100, 1),
            (124, 1),
            (125, 2),
            (144, 2),
            (145, 3),
            (159, 3),
            (160, 4),
            (174, 4),
            (175, 5),
            (189, 5),
            (190, 6),
            (215, 6),
        )
        for flue_c, expected in cases:
            with self.subTest(flue_c=flue_c):
                self.assertEqual(fc.compute_target_fan_level(flue_c, None), expected)
                self.assertEqual(fc.compute_target_fan_level(flue_c, 7), expected)
                self.assertEqual(fc.compute_target_fan_level(flue_c, 0), expected)

    def test_compute_target_fan_level_hysteresis_down(self) -> None:
        # From V4 (up threshold 160 °C, hysteresis 6 °C -> drop at <= 154 °C)
        self.assertEqual(fc.compute_target_fan_level(159, 4), 4)
        self.assertEqual(fc.compute_target_fan_level(155, 4), 4)
        self.assertEqual(fc.compute_target_fan_level(154, 4), 3)
        # From V3 (up threshold 145 °C -> drop at <= 139 °C)
        self.assertEqual(fc.compute_target_fan_level(140, 3), 3)
        self.assertEqual(fc.compute_target_fan_level(139, 3), 2)
        # From V2 (up threshold 125 °C -> drop at <= 119 °C)
        self.assertEqual(fc.compute_target_fan_level(120, 2), 2)
        self.assertEqual(fc.compute_target_fan_level(119, 2), 1)

    def test_compute_target_fan_level_multi_step_jumps(self) -> None:
        self.assertEqual(fc.compute_target_fan_level(180, 1), 5)
        self.assertEqual(fc.compute_target_fan_level(120, 6), 2)
        self.assertEqual(fc.compute_target_fan_level(115, 6), 1)

    def test_decide_fan_level_park_states(self) -> None:
        park_states = (0, 1, 2, 3, 4, 6, 7, 10, 11)
        for state_code in park_states:
            with self.subTest(state_code=state_code):
                for level in (0, 2, 4, 5, 6, 7):
                    # Park bypasses cooldown
                    decision = fc.decide_fan_level(state_code, 170, level, 990.0, 1000.0)
                    self.assertEqual(decision.action, "park")
                    self.assertEqual(decision.target_level, 1)

                parked = fc.decide_fan_level(state_code, 170, 1, 990.0, 1000.0)
                self.assertEqual(parked.action, "parked")
                self.assertEqual(parked.target_level, 1)

                unknown = fc.decide_fan_level(state_code, 170, None, None, 1000.0)
                self.assertEqual(unknown.action, "skip_inactive_state")
                self.assertIsNone(unknown.target_level)

    def test_decide_fan_level_inactive_fault_and_unknown_states(self) -> None:
        for state_code in (8, 9, 99):
            with self.subTest(state_code=state_code):
                decision = fc.decide_fan_level(state_code, 170, 4, None, 1000.0)
                self.assertEqual(decision.action, "skip_inactive_state")
                self.assertIsNone(decision.target_level)

    def test_decide_fan_level_unchanged_and_apply(self) -> None:
        same = fc.decide_fan_level(5, 162, 4, None, 1000.0)
        self.assertEqual(same.action, "unchanged")
        self.assertEqual(same.target_level, 4)

        apply_run = fc.decide_fan_level(5, 162, 3, None, 1000.0)
        self.assertEqual(apply_run.action, "apply")
        self.assertEqual(apply_run.target_level, 4)

    def test_decide_fan_level_cooldown_and_emergency_override(self) -> None:
        # 60s elapsed < 180s cooldown -> hold
        held = fc.decide_fan_level(5, 165, 3, 1000.0, 1060.0)
        self.assertEqual(held.action, "cooldown")
        self.assertEqual(held.target_level, 4)

        # 180s elapsed -> apply
        after = fc.decide_fan_level(5, 165, 3, 1000.0, 1180.0)
        self.assertEqual(after.action, "apply")
        self.assertEqual(after.target_level, 4)

        # Emergency flue >= 190°C bypasses cooldown upward
        emerg = fc.decide_fan_level(5, 192, 4, 1000.0, 1010.0)
        self.assertEqual(emerg.action, "apply")
        self.assertEqual(emerg.target_level, 6)

        # Emergency flue >= 190°C also bypasses cooldown when fan is in Auto (7)
        emerg_auto = fc.decide_fan_level(5, 192, 7, 1000.0, 1010.0)
        self.assertEqual(emerg_auto.action, "apply")
        self.assertEqual(emerg_auto.target_level, 6)

        # Downward move during cooldown is still held
        down_held = fc.decide_fan_level(5, 150, 4, 1000.0, 1010.0)
        self.assertEqual(down_held.action, "cooldown")
        self.assertEqual(down_held.target_level, 3)


if __name__ == "__main__":
    unittest.main()
