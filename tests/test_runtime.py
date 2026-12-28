"""Runtime regression tests for Lasian Eriste (time shadowing & fan regulation)."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import StrEnum
import importlib
from pathlib import Path
import sys
import types
from typing import Any
import unittest

ROOT = Path(__file__).resolve().parent.parent


class _FakePlatform(StrEnum):
    SENSOR = "sensor"
    TIME = "time"
    NUMBER = "number"
    SELECT = "select"
    SWITCH = "switch"
    BUTTON = "button"


class _FakeCoreState(StrEnum):
    running = "running"


class _FakeEntity:
    hass: Any = None


class _FakeClient:
    """Minimal async stub for Lasian2WCClient."""

    def __init__(self, status: Any, fan_level: int = 2) -> None:
        self.status = status
        self.setpoint_c = 20.5
        self.fan_level = fan_level
        self.standby_enabled = True
        self.fan_calls: list[int] = []
        self.telemetry_error: Exception | None = None

    async def async_read_telemetry(self) -> tuple[Any, float, int, bool]:
        if self.telemetry_error is not None:
            raise self.telemetry_error
        return (
            self.status,
            self.setpoint_c,
            self.fan_level,
            self.standby_enabled,
        )

    async def async_set_fan_level(self, target_level: int) -> Any:
        self.fan_calls.append(target_level)
        previous = self.fan_level
        self.fan_level = target_level
        return types.SimpleNamespace(
            previous_level=previous,
            target_level=target_level,
            applied_level=target_level,
            changed=(previous != target_level),
            attempts=1,
        )


def _build_stub_modules(
    call_later_log: list[tuple[Any, Any]],
    dispatch_log: list[tuple[Any, ...]] | None = None,
) -> dict[str, types.ModuleType]:
    """Create minimal voluptuous and homeassistant module stubs."""
    modules: dict[str, types.ModuleType] = {}

    def _mod(name: str) -> types.ModuleType:
        m = types.ModuleType(name)
        modules[name] = m
        return m

    vol = _mod("voluptuous")
    vol.Schema = lambda schema: schema  # type: ignore[attr-defined]
    vol.Required = lambda key, default=None: key  # type: ignore[attr-defined]
    vol.Optional = lambda key, default=None: key  # type: ignore[attr-defined]
    vol.All = lambda *args: args  # type: ignore[attr-defined]
    vol.Coerce = lambda typ: typ  # type: ignore[attr-defined]
    vol.Range = lambda **kwargs: kwargs  # type: ignore[attr-defined]

    ha = _mod("homeassistant")
    ha.__path__ = []
    ha_components = _mod("homeassistant.components")
    ha_components.__path__ = []

    frontend = _mod("homeassistant.components.frontend")
    frontend.add_extra_js_url = lambda *args, **kwargs: None  # type: ignore[attr-defined]

    http = _mod("homeassistant.components.http")
    http.StaticPathConfig = lambda *args, **kwargs: (args, kwargs)  # type: ignore[attr-defined]

    time_comp = _mod("homeassistant.components.time")
    time_comp.TimeEntity = _FakeEntity  # type: ignore[attr-defined]

    select_comp = _mod("homeassistant.components.select")
    select_comp.SelectEntity = _FakeEntity  # type: ignore[attr-defined]

    switch_comp = _mod("homeassistant.components.switch")
    switch_comp.SwitchEntity = _FakeEntity  # type: ignore[attr-defined]

    config_entries = _mod("homeassistant.config_entries")
    config_entries.ConfigEntry = object  # type: ignore[attr-defined]

    ha_const = _mod("homeassistant.const")
    ha_const.CONF_HOST = "host"  # type: ignore[attr-defined]
    ha_const.CONF_PORT = "port"  # type: ignore[attr-defined]
    ha_const.EVENT_HOMEASSISTANT_STARTED = "homeassistant_started"  # type: ignore[attr-defined]
    ha_const.Platform = _FakePlatform  # type: ignore[attr-defined]

    ha_core = _mod("homeassistant.core")
    ha_core.CoreState = _FakeCoreState  # type: ignore[attr-defined]
    ha_core.HomeAssistant = object  # type: ignore[attr-defined]
    ha_core.ServiceCall = object  # type: ignore[attr-defined]
    ha_core.callback = lambda fn: fn  # type: ignore[attr-defined]

    ha_exc = _mod("homeassistant.exceptions")

    class HomeAssistantError(Exception):
        pass

    ha_exc.HomeAssistantError = HomeAssistantError  # type: ignore[attr-defined]

    ha_helpers = _mod("homeassistant.helpers")
    ha_helpers.__path__ = []
    cv = _mod("homeassistant.helpers.config_validation")
    cv.string = str  # type: ignore[attr-defined]

    dev_reg = _mod("homeassistant.helpers.device_registry")
    dev_reg.DeviceInfo = lambda **kwargs: dict(kwargs)  # type: ignore[attr-defined]

    dispatcher = _mod("homeassistant.helpers.dispatcher")

    def _async_dispatcher_send(*args: Any, **kwargs: Any) -> None:
        if dispatch_log is not None:
            dispatch_log.append(args)

    dispatcher.async_dispatcher_send = _async_dispatcher_send  # type: ignore[attr-defined]
    dispatcher.async_dispatcher_connect = lambda *args, **kwargs: (lambda: None)  # type: ignore[attr-defined]

    entity_platform = _mod("homeassistant.helpers.entity_platform")
    entity_platform.AddEntitiesCallback = Any  # type: ignore[attr-defined]

    event = _mod("homeassistant.helpers.event")

    def _async_call_later(_hass: Any, delay: Any, action: Any):
        call_later_log.append((delay, action))
        return lambda: None

    event.async_call_later = _async_call_later  # type: ignore[attr-defined]
    event.async_track_time_change = lambda *args, **kwargs: (lambda: None)  # type: ignore[attr-defined]

    ha_util = _mod("homeassistant.util")
    ha_util.__path__ = []
    ha_dt = _mod("homeassistant.util.dt")
    ha_dt.utcnow = lambda: datetime.now(timezone.utc)  # type: ignore[attr-defined]

    return modules


class TestRuntimeTimeShadowing(unittest.IsolatedAsyncioTestCase):
    """Verify Platform.TIME import does not break monotonic() or poll re-arming."""

    async def asyncSetUp(self) -> None:
        self._saved_modules = sys.modules.copy()
        self._saved_sys_path = list(sys.path)
        self._call_later_log: list[tuple[Any, Any]] = []
        self._dispatch_log: list[tuple[Any, ...]] = []

        if str(ROOT) not in sys.path:
            sys.path.insert(0, str(ROOT))

        for key in list(sys.modules):
            if key == "custom_components" or key.startswith("custom_components.lasian_eriste"):
                del sys.modules[key]

        stubs = _build_stub_modules(self._call_later_log, self._dispatch_log)
        sys.modules.update(stubs)

        self.pkg = importlib.import_module("custom_components.lasian_eriste")
        self.time_mod = importlib.import_module("custom_components.lasian_eriste.time")
        self.select_mod = importlib.import_module("custom_components.lasian_eriste.select")
        self.switch_mod = importlib.import_module("custom_components.lasian_eriste.switch")

        self.hass = types.SimpleNamespace(
            data={},
            config_entries=types.SimpleNamespace(
                async_update_entry=lambda entry, options=None: setattr(entry, "options", options or {})
            ),
            async_create_task=lambda coro: coro.close(),
        )
        status = self.pkg.StoveStatus(
            raw_hex="10000000b4050004190000cd10010000003001",
            state_code=5,
            state_label="Marche",
            b2=0,
            flue_c=180,
            ambient_c=20.5,
            stove_clock="19:00",
        )
        self.client = _FakeClient(status=status, fan_level=2)
        entry = types.SimpleNamespace(entry_id="entry-1", options={})
        self.runtime_data = self.pkg.LasianRuntimeData(
            entry=entry,
            entry_id="entry-1",
            client=self.client,
            host="127.0.0.1",
            port=80,
            firmware="R03000001",
            schedule_enabled=False,
            slots={},
            polling_enabled=True,
            fan_auto_enabled=True,
            fan_level=2,
            stove_status=status,
        )

    async def asyncTearDown(self) -> None:
        sys.modules.clear()
        sys.modules.update(self._saved_modules)
        sys.path[:] = self._saved_sys_path

    async def test_time_submodule_shadowing_does_not_break_poll_cycle(self) -> None:
        # Confirm the exact production condition: pkg.time is the platform submodule.
        self.assertIs(self.pkg.time, self.time_mod)
        self.assertFalse(hasattr(self.pkg.time, "monotonic"))

        await self.pkg._async_poll_cycle(self.hass, self.runtime_data)

        self.assertEqual(self.client.fan_calls, [5])
        self.assertEqual(self.runtime_data.fan_level, 5)
        self.assertIsInstance(self.runtime_data.last_fan_change_mono, float)
        self.assertIsInstance(self.runtime_data.last_poll_at, str)
        self.assertTrue(self.runtime_data.last_poll_at)
        self.assertEqual(self.runtime_data.fan_auto_status, "applied: V2 -> V5")
        self.assertEqual(len(self._call_later_log), 1)
        self.assertIsNotNone(self.runtime_data.poll_unsub)

    async def test_select_option_does_not_raise_attribute_error(self) -> None:
        self.assertIs(self.pkg.time, self.time_mod)
        entity = self.select_mod.LasianFanSelectEntity(self.runtime_data)
        entity.hass = self.hass

        await entity.async_select_option("V6")

        self.assertEqual(self.client.fan_calls, [6])
        self.assertEqual(self.runtime_data.fan_level, 6)
        self.assertIsInstance(self.runtime_data.last_fan_change_mono, float)

    async def test_poll_cycle_rearms_timer_on_unexpected_error(self) -> None:
        self.client.telemetry_error = RuntimeError("unexpected boom")

        with self.assertRaises(RuntimeError):
            await self.pkg._async_poll_cycle(self.hass, self.runtime_data)

        self.assertEqual(len(self._call_later_log), 1)
        self.assertIsNotNone(self.runtime_data.poll_unsub)

    async def test_poll_cycle_preserves_existing_poll_unsub(self) -> None:
        existing_unsub = lambda: None
        self.runtime_data.poll_unsub = existing_unsub

        await self.pkg._async_poll_cycle(self.hass, self.runtime_data)

        self.assertIs(self.runtime_data.poll_unsub, existing_unsub)
        self.assertEqual(self._call_later_log, [])

    async def test_fan_auto_switch_turn_on_resets_cooldown_and_schedules_fast_poll(self) -> None:
        self.runtime_data.last_fan_change_mono = 1234.5
        self.runtime_data.fan_auto_enabled = False
        self.runtime_data.polling_enabled = False
        switch = self.switch_mod.LasianFanAutoSwitch(self.runtime_data)
        switch.hass = self.hass

        await switch.async_turn_on()

        self.assertTrue(self.runtime_data.fan_auto_enabled)
        self.assertTrue(self.runtime_data.polling_enabled)
        self.assertIsNone(self.runtime_data.last_fan_change_mono)
        self.assertEqual(self.runtime_data.fan_auto_status, "armed")
        self.assertEqual(len(self._call_later_log), 1)
        self.assertEqual(self._call_later_log[0][0], 5)

    async def test_setup_entry_arms_startup_poll_after_platform_setup(self) -> None:
        call_order: list[str] = []

        async def _forward_entry_setups(_entry: Any, _platforms: Any) -> None:
            call_order.append("forward_entry_setups")
            self.assertEqual(self._call_later_log, [])

        hass = types.SimpleNamespace(
            data={},
            http=None,
            state=self.pkg.CoreState.running,
            config_entries=types.SimpleNamespace(
                async_forward_entry_setups=_forward_entry_setups,
            ),
            services=types.SimpleNamespace(
                has_service=lambda *_args, **_kwargs: False,
                async_register=lambda *_args, **_kwargs: None,
            ),
            async_create_task=lambda coro: coro.close(),
        )
        entry_on = types.SimpleNamespace(
            entry_id="entry-on",
            data={
                "host": "127.0.0.1",
                "port": 80,
                "initial_status_hex": "10000100320b0005083500dd20000000012801",
            },
            options={"enable_polling": True, "enable_schedule": False},
        )

        ok = await self.pkg.async_setup_entry(hass, entry_on)

        self.assertTrue(ok)
        self.assertEqual(call_order, ["forward_entry_setups"])
        self.assertEqual(len(self._call_later_log), 1)
        self.assertEqual(self._call_later_log[0][0], 5)

        # When polling is disabled, startup must not schedule any poll timer.
        self._call_later_log.clear()
        entry_off = types.SimpleNamespace(
            entry_id="entry-off",
            data={
                "host": "127.0.0.1",
                "port": 80,
                "initial_status_hex": "10000100320b0005083500dd20000000012801",
            },
            options={"enable_polling": False, "enable_schedule": False},
        )

        ok_off = await self.pkg.async_setup_entry(hass, entry_off)

        self.assertTrue(ok_off)
        self.assertEqual(self._call_later_log, [])

    async def test_refresh_status_updates_last_poll_at_only_on_success(self) -> None:
        self.assertIsNone(self.runtime_data.last_poll_at)
        self.client.telemetry_error = self.pkg.LasianError("timeout")

        ok_fail = await self.pkg.async_refresh_status(
            self.hass,
            self.runtime_data,
            source="poll",
            raise_on_error=False,
        )

        self.assertFalse(ok_fail)
        self.assertIsNone(self.runtime_data.last_poll_at)

        self.client.telemetry_error = None
        ok_success = await self.pkg.async_refresh_status(
            self.hass,
            self.runtime_data,
            source="poll",
            raise_on_error=False,
        )

        self.assertTrue(ok_success)
        self.assertIsInstance(self.runtime_data.last_poll_at, str)
        self.assertTrue(self.runtime_data.last_poll_at)

    async def test_setup_entry_keeps_adaptive_poll_interval_separate_from_startup_delay(
        self,
    ) -> None:
        async def _forward_entry_setups(_entry: Any, _platforms: Any) -> None:
            return None

        hass = types.SimpleNamespace(
            data={},
            http=None,
            state=self.pkg.CoreState.running,
            config_entries=types.SimpleNamespace(
                async_forward_entry_setups=_forward_entry_setups,
            ),
            services=types.SimpleNamespace(
                has_service=lambda *_args, **_kwargs: False,
                async_register=lambda *_args, **_kwargs: None,
            ),
            async_create_task=lambda coro: coro.close(),
        )
        entry_idle = types.SimpleNamespace(
            entry_id="entry-idle",
            data={
                "host": "127.0.0.1",
                "port": 80,
                "initial_status_hex": "10000100320b0005083500dd20000000012801",
            },
            options={"enable_polling": True, "enable_schedule": False},
        )
        entry_active = types.SimpleNamespace(
            entry_id="entry-active",
            data={
                "host": "127.0.0.1",
                "port": 80,
                "initial_status_hex": "10000000b4050004190000cd10010000003001",
            },
            options={"enable_polling": True, "enable_schedule": False},
        )

        self.assertTrue(await self.pkg.async_setup_entry(hass, entry_idle))
        self.assertEqual(self._call_later_log[-1][0], 5)
        self.assertEqual(hass.data[self.pkg.DOMAIN]["entry-idle"].poll_interval_s, 300)

        self.assertTrue(await self.pkg.async_setup_entry(hass, entry_active))
        self.assertEqual(self._call_later_log[-1][0], 5)
        self.assertEqual(hass.data[self.pkg.DOMAIN]["entry-active"].poll_interval_s, 60)

    async def test_switches_turn_on_schedule_fast_poll_without_overwriting_cadence(
        self,
    ) -> None:
        # Active state (Marche, 5) -> cadence stays 60 s even though delay is 5 s.
        self.runtime_data.polling_enabled = False
        self.runtime_data.poll_interval_s = 60
        polling_switch = self.switch_mod.LasianPollingSwitch(self.runtime_data)
        polling_switch.hass = self.hass

        await polling_switch.async_turn_on()

        self.assertEqual(self._call_later_log[-1][0], 5)
        self.assertEqual(self.runtime_data.poll_interval_s, 60)

        # Idle state (Veille, 11) -> cadence stays 300 s even though delay is 5 s.
        idle_status = self.pkg.StoveStatus(
            raw_hex="10000100320b0005083500dd20000000012801",
            state_code=11,
            state_label="Veille",
            b2=1,
            flue_c=50,
            ambient_c=22.1,
            stove_clock="08:53",
        )
        self.runtime_data.stove_status = idle_status
        self.runtime_data.fan_auto_enabled = False
        self.runtime_data.polling_enabled = False
        fan_auto_switch = self.switch_mod.LasianFanAutoSwitch(self.runtime_data)
        fan_auto_switch.hass = self.hass

        await fan_auto_switch.async_turn_on()

        self.assertEqual(self._call_later_log[-1][0], 5)
        self.assertEqual(self.runtime_data.poll_interval_s, 300)

    async def test_poll_cycle_updates_poll_interval_before_dispatch_on_transitions(
        self,
    ) -> None:
        observed_intervals: list[int] = []
        orig_send = self.pkg.async_dispatcher_send

        def _capture_send(*args: Any, **kwargs: Any) -> None:
            observed_intervals.append(self.runtime_data.poll_interval_s)
            orig_send(*args, **kwargs)

        self.pkg.async_dispatcher_send = _capture_send

        idle_status = self.pkg.StoveStatus(
            raw_hex="10000100320b0005083500dd20000000012801",
            state_code=11,
            state_label="Veille",
            b2=1,
            flue_c=50,
            ambient_c=22.1,
            stove_clock="08:53",
        )
        active_status = self.runtime_data.stove_status

        # Transition Veille (11) -> Marche (5)
        self.runtime_data.stove_status = idle_status
        self.runtime_data.poll_interval_s = 300
        self.client.status = active_status

        await self.pkg._async_poll_cycle(self.hass, self.runtime_data)

        self.assertTrue(observed_intervals)
        self.assertEqual(observed_intervals[0], 60)
        self.assertTrue(all(v == 60 for v in observed_intervals))
        self.assertEqual(self._call_later_log[-1][0], 60)
        self.assertEqual(self.runtime_data.poll_interval_s, 60)

        # Transition Marche (5) -> Veille (11)
        observed_intervals.clear()
        self._call_later_log.clear()
        self.runtime_data.poll_unsub = None
        self.client.status = idle_status

        await self.pkg._async_poll_cycle(self.hass, self.runtime_data)

        self.assertTrue(observed_intervals)
        self.assertEqual(observed_intervals[0], 300)
        self.assertTrue(all(v == 300 for v in observed_intervals))
        self.assertEqual(self._call_later_log[-1][0], 300)
        self.assertEqual(self.runtime_data.poll_interval_s, 300)

    async def test_poll_cycle_dispatches_update_when_finally_corrects_stale_interval_on_error(
        self,
    ) -> None:
        observed_intervals: list[int] = []
        orig_send = self.pkg.async_dispatcher_send

        def _capture_send(*args: Any, **kwargs: Any) -> None:
            observed_intervals.append(self.runtime_data.poll_interval_s)
            orig_send(*args, **kwargs)

        self.pkg.async_dispatcher_send = _capture_send

        idle_status = self.pkg.StoveStatus(
            raw_hex="10000100320b0005083500dd20000000012801",
            state_code=11,
            state_label="Veille",
            b2=1,
            flue_c=50,
            ambient_c=22.1,
            stove_clock="08:53",
        )
        self.runtime_data.stove_status = idle_status
        self.runtime_data.poll_interval_s = 5
        self.client.telemetry_error = self.pkg.LasianError("timeout")

        await self.pkg._async_poll_cycle(self.hass, self.runtime_data)

        self.assertEqual(self.runtime_data.poll_interval_s, 300)
        self.assertEqual(self._call_later_log[-1][0], 300)
        self.assertGreaterEqual(len(observed_intervals), 2)
        self.assertEqual(observed_intervals[0], 5)
        self.assertEqual(observed_intervals[-1], 300)

    async def test_poll_cycle_parks_fan_to_v1_in_modulation_and_skips_repeat_writes(
        self,
    ) -> None:
        # Active heating: Marche (5), flue 180°C -> applies V5 and arms cooldown.
        await self.pkg._async_poll_cycle(self.hass, self.runtime_data)
        self.assertEqual(self.client.fan_calls, [5])
        self.assertEqual(self.runtime_data.fan_level, 5)
        self.assertIsInstance(self.runtime_data.last_fan_change_mono, float)

        # Enter Modulation (6): parks immediately to V1 and clears cooldown.
        self.runtime_data.poll_unsub = None
        self.client.status = self.pkg.StoveStatus(
            raw_hex="10000000af060004190800d230010000013001",
            state_code=6,
            state_label="Modulation",
            b2=0,
            flue_c=175,
            ambient_c=21.0,
            stove_clock="19:08",
        )
        await self.pkg._async_poll_cycle(self.hass, self.runtime_data)
        self.assertEqual(self.client.fan_calls, [5, 1])
        self.assertEqual(self.runtime_data.fan_level, 1)
        self.assertIsNone(self.runtime_data.last_fan_change_mono)
        self.assertEqual(self.runtime_data.fan_auto_status, "parked: V5 -> V1")

        # Subsequent poll in Modulation (6): zero additional writes.
        self.runtime_data.poll_unsub = None
        await self.pkg._async_poll_cycle(self.hass, self.runtime_data)
        self.assertEqual(self.client.fan_calls, [5, 1])
        self.assertEqual(self.runtime_data.fan_auto_status, "parked: prêt à V1 (état 6)")

        # Subsequent poll in Stabilisation (3): zero additional writes.
        self.runtime_data.poll_unsub = None
        self.client.status = self.pkg.StoveStatus(
            raw_hex="1000000090030004191000cd10010000003001",
            state_code=3,
            state_label="Stabilisation",
            b2=0,
            flue_c=144,
            ambient_c=20.5,
            stove_clock="19:10",
        )
        await self.pkg._async_poll_cycle(self.hass, self.runtime_data)
        self.assertEqual(self.client.fan_calls, [5, 1])
        self.assertEqual(self.runtime_data.fan_auto_status, "parked: prêt à V1 (état 3)")

    async def test_poll_cycle_resumes_immediately_after_park_without_cooldown(
        self,
    ) -> None:
        # Park in Modulation (6) from V5 -> V1.
        self.client.fan_level = 5
        self.runtime_data.fan_level = 5
        self.client.status = self.pkg.StoveStatus(
            raw_hex="10000000af060004190800d230010000013001",
            state_code=6,
            state_label="Modulation",
            b2=0,
            flue_c=175,
            ambient_c=21.0,
            stove_clock="19:08",
        )
        await self.pkg._async_poll_cycle(self.hass, self.runtime_data)
        self.assertEqual(self.client.fan_calls, [1])
        self.assertIsNone(self.runtime_data.last_fan_change_mono)

        # Resume Marche (5) with flue 165°C -> immediately applies V4 without cooldown.
        self.runtime_data.poll_unsub = None
        self.client.status = self.pkg.StoveStatus(
            raw_hex="10000000a5050004190900cd10010000003001",
            state_code=5,
            state_label="Marche",
            b2=0,
            flue_c=165,
            ambient_c=20.5,
            stove_clock="19:09",
        )
        await self.pkg._async_poll_cycle(self.hass, self.runtime_data)
        self.assertEqual(self.client.fan_calls, [1, 4])
        self.assertEqual(self.runtime_data.fan_level, 4)
        self.assertIsInstance(self.runtime_data.last_fan_change_mono, float)

    async def test_poll_cycle_clears_cooldown_when_already_parked_and_skips_fault_and_disabled(
        self,
    ) -> None:
        # Already at V1 in Modulation (6): clears cooldown, zero writes.
        self.client.fan_level = 1
        self.runtime_data.fan_level = 1
        self.runtime_data.last_fan_change_mono = 1234.5
        self.client.status = self.pkg.StoveStatus(
            raw_hex="10000000af060004190800d230010000013001",
            state_code=6,
            state_label="Modulation",
            b2=0,
            flue_c=175,
            ambient_c=21.0,
            stove_clock="19:08",
        )
        await self.pkg._async_poll_cycle(self.hass, self.runtime_data)
        self.assertEqual(self.client.fan_calls, [])
        self.assertIsNone(self.runtime_data.last_fan_change_mono)
        self.assertEqual(self.runtime_data.fan_auto_status, "parked: prêt à V1 (état 6)")

        # Fault/safety states (8, 9) with V5: zero writes and clears cooldown.
        for code, label in ((8, "Sécurité"), (9, "Défaut")):
            self.runtime_data.poll_unsub = None
            self.client.fan_level = 5
            self.runtime_data.fan_level = 5
            self.runtime_data.last_fan_change_mono = 1234.5
            self.client.status = self.pkg.StoveStatus(
                raw_hex=f"10000100af{code:02x}0004190800d230000000012801",
                state_code=code,
                state_label=label,
                b2=1,
                flue_c=175,
                ambient_c=21.0,
                stove_clock="19:08",
            )
            await self.pkg._async_poll_cycle(self.hass, self.runtime_data)
            self.assertEqual(self.client.fan_calls, [])
            self.assertIsNone(self.runtime_data.last_fan_change_mono)
            self.assertEqual(
                self.runtime_data.fan_auto_status,
                f"skip_inactive_state: état {code} inactif",
            )

        # Disabled fan auto in Modulation (6) with V5: zero writes.
        self.runtime_data.poll_unsub = None
        self.runtime_data.fan_auto_enabled = False
        self.client.fan_level = 5
        self.runtime_data.fan_level = 5
        self.client.status = self.pkg.StoveStatus(
            raw_hex="10000000af060004190800d230010000013001",
            state_code=6,
            state_label="Modulation",
            b2=0,
            flue_c=175,
            ambient_c=21.0,
            stove_clock="19:08",
        )
        await self.pkg._async_poll_cycle(self.hass, self.runtime_data)
        self.assertEqual(self.client.fan_calls, [])


if __name__ == "__main__":
    unittest.main()
