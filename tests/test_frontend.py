"""Consistency tests for the bundled Lovelace custom card (lasian-eriste-card)."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import sys
import types
import unittest

ROOT = Path(__file__).resolve().parent.parent
PKG_DIR = ROOT / "custom_components" / "lasian_eriste"


def _load_const_module():
    """Load const.py without importing homeassistant."""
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
    return const_mod


const = _load_const_module()


class TestFrontendCard(unittest.TestCase):
    """Tests ensuring the bundled frontend card matches integration metadata."""

    def test_manifest_and_const_frontend_alignment(self) -> None:
        manifest_path = PKG_DIR / "manifest.json"
        with manifest_path.open(encoding="utf-8") as handle:
            manifest = json.load(handle)

        self.assertEqual(manifest["version"], const.INTEGRATION_VERSION)
        self.assertEqual(manifest["version"], "0.5.5")
        deps = manifest.get("dependencies", [])
        self.assertIn("http", deps)
        self.assertIn("frontend", deps)
        self.assertIn("lovelace", manifest.get("after_dependencies", []))
        self.assertEqual(
            const.FRONTEND_CARD_URL,
            f"{const.FRONTEND_URL_BASE}/{const.FRONTEND_CARD_FILENAME}?v={manifest['version']}",
        )

    def test_card_file_exists_and_exposes_expected_contract(self) -> None:
        card_path = PKG_DIR / "frontend" / const.FRONTEND_CARD_FILENAME
        self.assertTrue(card_path.is_file(), f"Missing frontend card: {card_path}")

        source = card_path.read_text(encoding="utf-8")
        expected_tokens = (
            'customElements.define("lasian-eriste-card"',
            'customElements.define("lasian-eriste-card-editor"',
            "window.customCards",
            'callService("lasian_eriste", "set_temperature"',
            'callService("select", "select_option"',
            'callService("time", "set_value"',
            'callService("number", "set_value"',
            'callService("switch", "toggle"',
            "columns: 12",
            "hass.devices",
            "entry.device_id === targetDeviceId",
            '"V0"',
            "Piloté par les fumées",
            "Stand-by",
            "pill-standby",
            "last-poll",
            "last_poll_at",
            "park:",
            "parked:",
        )
        for token in expected_tokens:
            with self.subTest(token=token):
                self.assertIn(token, source)
        self.assertNotIn('callService("button", "press"', source)


if __name__ == "__main__":
    unittest.main()
