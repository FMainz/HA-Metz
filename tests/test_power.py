"""Simulate coordinator timing without network or a Home Assistant installation."""
import importlib.util
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import AsyncMock, Mock, patch


class Base:
    def __init__(self, hass, *args, **kwargs):
        self.hass = hass

    def async_set_updated_data(self, data):
        self.data = data


def load_module():
    path = Path(__file__).resolve().parents[1] / "custom_components/metz/__init__.py"
    spec = importlib.util.spec_from_file_location("test_metz", path)
    module = importlib.util.module_from_spec(spec)
    fake = types.SimpleNamespace(Platform=Mock(), HomeAssistantError=RuntimeError,
                                 DataUpdateCoordinator=Base, UpdateFailed=RuntimeError)
    with patch.dict(sys.modules, {"test_metz": module, "homeassistant.const": fake,
                                  "voluptuous": Mock(), "homeassistant.core": Mock(),
                                  "homeassistant.helpers.service": Mock(),
                                  "homeassistant.exceptions": fake,
                                  "homeassistant.helpers.update_coordinator": fake}):
        spec.loader.exec_module(module)
    return module


class PowerTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.m = load_module()
        self.m.monotonic = Mock(return_value=0)
        self.m.ping = AsyncMock(return_value=False)
        self.m.wake = Mock()
        hass = Mock()
        hass.async_add_executor_job = AsyncMock(side_effect=lambda fn,*args: fn(*args))
        self.c = self.m.Coordinator(hass, Mock(data={"host":"192.0.2.1","mac":"02:00:00:00:00:01"}))
        # Power tests have no live TV. Close the background coroutine here.
        self.c._entry.async_create_background_task.side_effect = (
            lambda hass, coro, name: coro.close()
        )
        self.c.tv = Mock()
        self.c.tv.status.return_value = self.m.Status({}, 0, 0)

    async def tick(self, seconds):
        self.m.monotonic.return_value = seconds
        return await self.c._async_update_data()

    def test_standby_locks_card(self):
        self.assertFalse(self.c.card_unlocked)
        self.c.transition("on")
        self.c.card_unlocked = True
        self.c.transition("on")
        self.assertTrue(self.c.card_unlocked)
        self.c.transition("off")
        self.assertFalse(self.c.card_unlocked)

    async def test_cec_chooser_and_return_to_tuner(self):
        self.c.tv.status.return_value = self.m.Status({}, 16, 0)
        self.c.data = await self.tick(0)
        await self.c.command(self.c.tv.key, "off")
        self.assertEqual(self.c.phase, "on")
        self.assertEqual(self.c.data.active, 16)
        self.assertEqual(self.c.update_interval.total_seconds(), 1)
        self.c.data = await self.tick(1)
        self.assertEqual(self.c.phase, "on")
        for key in ("down", "ok"):
            await self.c.command(self.c.tv.key, key)
        self.c.tv.status.return_value = self.m.Status({}, 0, 0)
        self.c.data = await self.tick(2)
        self.assertTrue(self.c.tuner_active)
        self.assertIsNone(self.c.shutdown)
        self.assertEqual(self.c.update_interval.total_seconds(), 15)
        self.m.wake.assert_not_called()

    async def test_chooser_survives_one_timeout(self):
        self.c.tv.status.return_value = self.m.Status({}, 16, 0)
        self.c.data = await self.tick(0)
        await self.c.command(self.c.tv.key, "off")
        error = self.m.MetzError()
        error.__cause__ = TimeoutError()
        self.c.tv.status.side_effect = [error, self.c.data]
        for now in (1, 2):
            self.c.data = await self.tick(now)
            self.assertEqual(self.c.data.active, 16)
            self.assertEqual(self.c.phase, "on")
        self.assertEqual(self.c.failures, 0)

    async def test_cancel_shutdown_same_source(self):
        self.c.tv.status.return_value = self.m.Status({}, 16, 0)
        self.c.data = await self.tick(0)
        await self.c.command(self.c.tv.key, "power")
        await self.c.command(self.c.tv.key, "back")
        self.c.data = await self.tick(15)
        self.assertEqual(self.c.phase, "on")
        self.assertIsNone(self.c.shutdown)
        self.assertEqual(self.c.data.active, 16)
        self.m.ping.assert_not_awaited()

    async def test_confirmed_shutdown_after_chooser(self):
        self.c.data = await self.tick(0)
        await self.c.command(self.c.tv.key, "off")
        await self.tick(1)
        error = self.m.MetzError()
        error.__cause__ = ConnectionRefusedError()
        self.c.tv.status.side_effect = error
        await self.tick(2)
        self.assertEqual(self.c.phase, "on")
        await self.tick(3)
        self.assertEqual(self.c.phase, "turning_off")
        await self.c.turn_on()
        await self.tick(12)
        self.m.wake.assert_not_called()
        await self.tick(13)
        self.m.wake.assert_called_once()

    async def test_returning_ping_and_pending_wake(self):
        await self.c.command(self.c.tv.key, "off")
        await self.c.turn_on()
        await self.tick(1)
        self.m.ping.return_value = True
        await self.tick(8)
        self.m.ping.return_value = False
        await self.tick(12)
        await self.tick(21)
        self.m.wake.assert_not_called()
        await self.tick(22)
        await self.c.turn_on()
        self.m.wake.assert_called_once()
        self.assertEqual(self.c.phase, "turning_on")
        await self.tick(41)
        self.c.tv.status.assert_not_called()
        await self.tick(42)
        self.assertEqual(self.c.phase, "on")

    async def test_no_ping_binary(self):
        self.m.ping.return_value = None
        await self.c.command(self.c.tv.key, "off")
        await self.c.turn_on()
        await self.tick(1)
        await self.tick(31)
        self.m.wake.assert_not_called()
        self.assertEqual(self.c.phase, "on")

    async def test_timeout(self):
        await self.c.turn_on()
        self.c.tv.status.side_effect = self.m.MetzError()
        await self.tick(59)
        with self.assertRaises(RuntimeError):
            await self.tick(60)
        self.assertEqual(self.c.phase, "unknown")

    async def test_external_shutdown(self):
        await self.tick(0)
        error = self.m.MetzError()
        error.__cause__ = ConnectionRefusedError()
        self.c.tv.status.side_effect = error
        await self.tick(15)
        await self.tick(30)
        self.assertEqual(self.c.phase, "unknown")
        await self.tick(45)
        self.assertEqual(self.c.phase, "off")

    async def test_channel_digits(self):
        self.c.data = await self.tick(0)
        await self.c.select_channel("102")
        self.assertEqual([c.args[0] for c in self.c.tv.key.call_args_list], ["1", "0", "2"])

    async def test_reject_invalid_channel(self):
        self.c.data = await self.tick(0)
        for value in ("0", "", "1.5", "-1", "12345", "abc"):
            with self.assertRaises(RuntimeError):
                await self.c.select_channel(value)
        self.c.data.active = 16
        with self.assertRaises(RuntimeError):
            await self.c.select_channel("12")
        self.c.tv.key.assert_not_called()

    async def test_shared_mute(self):
        self.c.async_update_listeners = Mock()
        await self.c.mute(False)
        self.c.tv.key.assert_not_called()
        await self.c.mute(True)
        await self.c.mute(True)
        self.c.tv.key.assert_called_once_with("mute")
        self.assertTrue(self.c.muted)
        await self.c.command(self.c.tv.key, "mute")
        self.assertFalse(self.c.muted)
        self.assertEqual(self.c.async_update_listeners.call_count, 2)
        self.c.transition("off")
        self.assertIsNone(self.c.muted)
