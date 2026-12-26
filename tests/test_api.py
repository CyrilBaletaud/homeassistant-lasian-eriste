"""Unit tests for Lasian2WCClient against a local mock 2WC TCP server."""

from __future__ import annotations

import asyncio
import importlib.util
import json
from pathlib import Path
import sys
import types
import unittest

ROOT = Path(__file__).resolve().parent.parent
PKG_DIR = ROOT / "custom_components" / "lasian_eriste"


def _load_api_module():
    """Load const.py and api.py without executing __init__.py (which imports homeassistant)."""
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

    api_spec = importlib.util.spec_from_file_location(
        "custom_components.lasian_eriste.api", PKG_DIR / "api.py"
    )
    assert api_spec and api_spec.loader
    api_mod = importlib.util.module_from_spec(api_spec)
    sys.modules["custom_components.lasian_eriste.api"] = api_mod
    api_spec.loader.exec_module(api_mod)
    return api_mod


api = _load_api_module()


class Mock2WCServer:
    """In-memory mock of the Lasian Eriste 2WC port-80 TCP protocol."""

    def __init__(
        self,
        initial_val: int = 206,
        initial_fan: int = 4,
        initial_standby: int = 1,
    ) -> None:
        self.firmware_hex = "110000523033303030303031"  # R03000001
        self.status_hex = "10000100640b0004060000be20000000012801"  # Veille, 100°C, 19.0°C, 06:00
        self.record = f"12005a{initial_val:04x}006401900001000100000000"
        self.fan_record = f"0e023f{initial_fan:04x}0000000700000001023f0007"
        self.standby_record = f"0e02b9{initial_standby:04x}000000010000000102b90000"
        self.requests: list[list[str]] = []
        self.transient_errors_remaining = 0
        self._server: asyncio.AbstractServer | None = None
        self.port: int = 0

    async def start(self) -> None:
        self._server = await asyncio.start_server(self._handle_client, "127.0.0.1", 0)
        sock = self._server.sockets[0]
        self.port = int(sock.getsockname()[1])

    async def stop(self) -> None:
        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()

    async def _handle_client(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        try:
            data = await reader.read(4096)
            if not data:
                return
            req = json.loads(data.decode("utf-8"))
            self.requests.append(req)

            if self.transient_errors_remaining > 0:
                self.transient_errors_remaining -= 1
                writer.write(b'["ERR","1","4"]')
                await writer.drain()
                return

            cmds = req[2:]
            out: list[str] = ["2WC", str(len(cmds))]
            for cmd in cmds:
                c = cmd.lower()
                if c == "0310":
                    out.append(self.status_hex)
                elif c == "0311":
                    out.append(self.firmware_hex)
                elif c == "0312005a":
                    out.append(self.record)
                elif c == "030e023f":
                    out.append(self.fan_record)
                elif c == "030e02b9":
                    out.append(self.standby_record)
                elif c.startswith("0512005a") and len(c) == 36:
                    self.record = c[2:]
                    out.append(self.record)
                elif c.startswith("050e023f") and len(c) == 36:
                    self.fan_record = c[2:]
                    out.append(self.fan_record)
                elif c.startswith("050e02b9") and len(c) == 36:
                    self.standby_record = c[2:]
                    out.append(self.standby_record)
                else:
                    writer.write(b'["ERR","1","4"]')
                    await writer.drain()
                    return

            writer.write(json.dumps(out, separators=(",", ":")).encode("utf-8"))
            await writer.drain()
        finally:
            writer.close()
            try:
                await writer.wait_closed()
            except Exception:  # noqa: BLE001
                pass


class TestLasian2WCClient(unittest.IsolatedAsyncioTestCase):
    """Tests for Lasian2WCClient."""

    async def asyncSetUp(self) -> None:
        self.server = Mock2WCServer(initial_val=206)
        await self.server.start()
        self.client = api.Lasian2WCClient("127.0.0.1", port=self.server.port, timeout=2.0)

    async def asyncTearDown(self) -> None:
        await self.server.stop()

    async def test_probe_decodes_firmware_status_and_setpoint(self) -> None:
        probe = await self.client.async_probe()
        self.assertEqual(probe.firmware, "R03000001")
        self.assertAlmostEqual(probe.setpoint_c, 20.6)
        self.assertAlmostEqual(probe.min_c, 10.0)
        self.assertAlmostEqual(probe.max_c, 40.0)
        self.assertIsNotNone(probe.status)
        assert probe.status is not None
        self.assertEqual(probe.status.state_code, 11)
        self.assertEqual(probe.status.state_label, "Veille")
        self.assertEqual(probe.status.flue_c, 100)
        self.assertAlmostEqual(probe.status.ambient_c, 19.0)
        self.assertEqual(probe.status.stove_clock, "06:00")
        self.assertEqual(probe.fan_level, 4)
        self.assertEqual(
            self.server.requests,
            [["2WC", "4", "0311", "0310", "0312005A", "030E023F"]],
        )

    async def test_read_telemetry(self) -> None:
        status, sp_c, fan_level, standby = await self.client.async_read_telemetry()
        self.assertEqual(status.state_label, "Veille")
        self.assertEqual(status.flue_c, 100)
        self.assertAlmostEqual(status.ambient_c, 19.0)
        self.assertAlmostEqual(sp_c, 20.6)
        self.assertEqual(fan_level, 4)
        self.assertTrue(standby)
        self.assertEqual(
            self.server.requests,
            [["2WC", "4", "0310", "0312005A", "030E023F", "030E02B9"]],
        )

    async def test_parse_standby_record(self) -> None:
        self.assertTrue(
            api.parse_standby_record("0e02b90001000000010000000102b90000")
        )
        self.assertFalse(
            api.parse_standby_record("0e02b90000000000010000000102b90000")
        )
        with self.assertRaises(api.LasianProtocolError):
            api.parse_standby_record("0e02b90002000000010000000102b90000")
        with self.assertRaises(api.LasianProtocolError):
            api.parse_standby_record("0e023f00040000000700000001023f0007")

    async def test_parse_fan_record(self) -> None:
        level, min_lvl, max_lvl = api.parse_fan_record(
            "0e023f00040000000700000001023f0007"
        )
        self.assertEqual((level, min_lvl, max_lvl), (4, 0, 7))
        with self.assertRaises(api.LasianProtocolError):
            api.parse_fan_record("12005a00c8006401900001000100000000")

    async def test_read_status_and_setpoint(self) -> None:
        status, sp_c, min_c, max_c = await self.client.async_read_status_and_setpoint()
        self.assertEqual(status.state_label, "Veille")
        self.assertAlmostEqual(status.ambient_c, 19.0)
        self.assertEqual(status.flue_c, 100)
        self.assertAlmostEqual(sp_c, 20.6)
        self.assertAlmostEqual(min_c, 10.0)
        self.assertAlmostEqual(max_c, 40.0)
        self.assertEqual(self.server.requests, [["2WC", "2", "0310", "0312005A"]])

    async def test_parse_status_record_real_frames(self) -> None:
        cases = (
            ("10000000c9050004185500cd10010000003001", 5, "Marche", 201, 20.5, "18:55"),
            ("10000000cb060004190800d230010000013001", 6, "Modulation", 203, 21.0, "19:08"),
            ("100001008b0a0004194200d930000000012801", 10, "Extinction", 139, 21.7, "19:42"),
            ("10000100140b0004060300be20000000012801", 11, "Veille", 20, 19.0, "06:03"),
        )
        for frame, code, label, flue, ambient, clock in cases:
            st = api.parse_status_record(frame)
            self.assertEqual(st.state_code, code)
            self.assertEqual(st.state_label, label)
            self.assertEqual(st.flue_c, flue)
            self.assertAlmostEqual(st.ambient_c, ambient)
            self.assertEqual(st.stove_clock, clock)

    async def test_set_setpoint_schedule_values(self) -> None:
        for target_c, expected_hex in ((20.0, "00c8"), (21.0, "00d2"), (18.0, "00b4")):
            res = await self.client.async_set_setpoint(
                target_c, retry_delays=(0.01, 0.01), step_delay=0.01
            )
            self.assertTrue(res.changed)
            self.assertAlmostEqual(res.applied_c, target_c)
            self.assertEqual(
                self.server.record,
                f"12005a{expected_hex}006401900001000100000000",
            )

        write_cmds = [
            req[2]
            for req in self.server.requests
            if len(req) == 3 and req[2].startswith("05")
        ]
        self.assertEqual(
            write_cmds,
            [
                "0512005a00c8006401900001000100000000",
                "0512005a00d2006401900001000100000000",
                "0512005a00b4006401900001000100000000",
            ],
        )

    async def test_set_setpoint_skips_write_when_already_at_target(self) -> None:
        self.server.record = "12005a00c8006401900001000100000000"  # 20.0 °C
        res = await self.client.async_set_setpoint(
            20.0, retry_delays=(0.01, 0.01), step_delay=0.01
        )
        self.assertFalse(res.changed)
        self.assertAlmostEqual(res.applied_c, 20.0)
        self.assertEqual(self.server.requests, [["2WC", "1", "0312005A"]])

    async def test_set_setpoint_retries_on_transient_err_1_4(self) -> None:
        self.server.transient_errors_remaining = 1
        res = await self.client.async_set_setpoint(
            20.0, retry_delays=(0.01, 0.01), step_delay=0.01
        )
        self.assertTrue(res.changed)
        self.assertEqual(res.attempts, 2)
        self.assertAlmostEqual(res.applied_c, 20.0)

    async def test_set_setpoint_rejects_out_of_bounds(self) -> None:
        for bad_temp in (9.5, 40.5):
            with self.assertRaises(api.LasianValueError):
                await self.client.async_set_setpoint(
                    bad_temp, retry_delays=(0.01, 0.01), step_delay=0.01
                )
        self.assertEqual(self.server.requests, [])

    async def test_set_fan_level_nominal_and_unchanged(self) -> None:
        res = await self.client.async_set_fan_level(
            6, retry_delays=(0.01, 0.01), step_delay=0.01
        )
        self.assertTrue(res.changed)
        self.assertEqual(res.previous_level, 4)
        self.assertEqual(res.applied_level, 6)
        self.assertEqual(self.server.fan_record, "0e023f00060000000700000001023f0007")

        write_cmds = [
            req[2]
            for req in self.server.requests
            if len(req) == 3 and req[2].startswith("05")
        ]
        self.assertEqual(write_cmds, ["050e023f00060000000700000001023f0007"])

        self.server.requests.clear()
        res_same = await self.client.async_set_fan_level(
            6, retry_delays=(0.01, 0.01), step_delay=0.01
        )
        self.assertFalse(res_same.changed)
        self.assertEqual(res_same.applied_level, 6)
        self.assertEqual(self.server.requests, [["2WC", "1", "030E023F"]])

    async def test_set_fan_level_retries_on_transient_err_1_4(self) -> None:
        self.server.transient_errors_remaining = 1
        res = await self.client.async_set_fan_level(
            2, retry_delays=(0.01, 0.01), step_delay=0.01
        )
        self.assertTrue(res.changed)
        self.assertEqual(res.attempts, 2)
        self.assertEqual(res.applied_level, 2)

    async def test_set_fan_level_rejects_out_of_bounds(self) -> None:
        res_zero = await self.client.async_set_fan_level(
            0, retry_delays=(0.01, 0.01), step_delay=0.01
        )
        self.assertTrue(res_zero.changed)
        self.assertEqual(res_zero.applied_level, 0)
        self.assertEqual(self.server.fan_record, "0e023f00000000000700000001023f0007")

        self.server.requests.clear()
        for bad_level in (-1, 8, True):
            with self.assertRaises(api.LasianValueError):
                await self.client.async_set_fan_level(
                    bad_level, retry_delays=(0.01, 0.01), step_delay=0.01
                )
        self.assertEqual(self.server.requests, [])

    async def test_set_standby_nominal_unchanged_and_retry(self) -> None:
        res_off = await self.client.async_set_standby(
            False, retry_delays=(0.01, 0.01), step_delay=0.01
        )
        self.assertTrue(res_off.changed)
        self.assertTrue(res_off.previous)
        self.assertFalse(res_off.applied)
        self.assertEqual(
            self.server.standby_record, "0e02b90000000000010000000102b90000"
        )

        self.server.requests.clear()
        res_same = await self.client.async_set_standby(
            False, retry_delays=(0.01, 0.01), step_delay=0.01
        )
        self.assertFalse(res_same.changed)
        self.assertFalse(res_same.applied)
        self.assertEqual(self.server.requests, [["2WC", "1", "030E02B9"]])

        self.server.transient_errors_remaining = 1
        res_on = await self.client.async_set_standby(
            True, retry_delays=(0.01, 0.01), step_delay=0.01
        )
        self.assertTrue(res_on.changed)
        self.assertEqual(res_on.attempts, 2)
        self.assertTrue(res_on.applied)
        self.assertEqual(
            self.server.standby_record, "0e02b90001000000010000000102b90000"
        )


if __name__ == "__main__":
    unittest.main()
