"""Check the direct controls with simulated Home Assistant base classes."""
import importlib
import sys
import types
import unittest
from unittest.mock import AsyncMock, Mock, patch

from test_power import load_module


class BaseEntity:
    available = True

    def __init__(self, coordinator):
        self.coordinator = coordinator


class ControlsTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        module = load_module()
        fake = types.SimpleNamespace(CoordinatorEntity=BaseEntity, HomeAssistantError=RuntimeError,
                                     ButtonEntity=object, SelectEntity=object)
        with patch.dict(sys.modules, {
            "test_metz": module, "test_metz.mecari": module.mecari,
            "homeassistant.helpers.update_coordinator": fake,
            "homeassistant.exceptions": fake, "homeassistant.components.select": fake,
            "homeassistant.components.button": fake,
        }):
            self.button = importlib.import_module("test_metz.button")
            self.select = importlib.import_module("test_metz.select")
        self.c = Mock(phase="on", command=AsyncMock(), async_request_refresh=AsyncMock())
        self.c.data = module.Status({0: "Metz-TV", 16: "HDMI 1 (Chromeplayer)", 20: "Cinch AV"}, 0, 0)
        self.source = self.select.MetzInput(self.c)

    async def test_buttons(self):
        buttons = []
        await self.button.async_setup_entry(None, Mock(runtime_data=self.c, data={}), buttons.extend)
        for key in ("mute", "ch_up", "ch_down", "vol_up", "vol_down",
                    "epg", "menu", "up", "down", "left", "right", "ok", "back", "exit", "off"):
            button = next(b for b in buttons if b.action == key)
            await button.async_press()
            self.c.command.assert_awaited_with(self.c.tv.key, key)

    async def test_tv_toggle(self):
        buttons = []
        self.c.turn_on = AsyncMock()
        entry = Mock(runtime_data=self.c, data={"mac": "02:00:00:00:00:01"})
        await self.button.async_setup_entry(None, entry, buttons.extend)
        self.assertFalse({"wake", "off"} & {b.action for b in buttons})
        button = next(b for b in buttons if b.action == "tv_power")
        await button.async_press()
        self.c.command.assert_awaited_once_with(self.c.tv.key, "off")
        for phase in ("off", "unknown", "turning_off"):
            self.c.phase = phase
            self.assertTrue(button.available)
            await button.async_press()
        self.c.phase = "turning_on"
        self.assertFalse(button.available)
        await button.async_press()
        self.assertEqual(self.c.turn_on.await_count, 3)
        self.c.command.assert_awaited_once()

    async def test_status_button(self):
        self.c.phase = "off"
        button = self.button.MetzButton(self.c, "status")
        self.assertTrue(button.available)
        await button.async_press()
        self.c.async_request_refresh.assert_awaited_once()
        self.c.command.assert_not_awaited()

    async def test_function_query_is_console_only(self):
        buttons = []
        await self.button.async_setup_entry(None, Mock(runtime_data=self.c, data={}), buttons.extend)
        actions = {button.action for button in buttons}
        self.assertNotIn("functions", actions)
        self.assertTrue({"status", "screen", 9, 11, 28, 31, 39, "mute"} <= actions)
        self.assertNotIn(43, actions)
        self.assertNotIn(44, actions)

    async def test_input(self):
        self.assertEqual(self.source.current_option, "Metz-TV")
        await self.source.async_select_option("HDMI 1 (Chromeplayer)")
        self.c.command.assert_awaited_once_with(self.c.tv.select, 16)
        self.c.async_request_refresh.assert_awaited_once()
        self.c.data.active = 16
        self.assertEqual(self.source.current_option, "HDMI 1 (Chromeplayer)")
        self.c.phase = "off"
        self.assertFalse(self.source.available)

    async def test_same_labels(self):
        self.c.data.sources = {16: "HDMI", 17: "HDMI"}
        self.assertEqual(self.source.options, ["HDMI (16)", "HDMI (17)"])
        with self.assertRaises(RuntimeError):
            await self.source.async_select_option("HDMI")
        self.c.command.assert_not_called()
