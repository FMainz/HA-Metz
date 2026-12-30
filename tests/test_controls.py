"""Check the direct controls with simulated Home Assistant base classes."""
import asyncio
import importlib
import json
from pathlib import Path
from enum import IntFlag
import sys
import types
import unittest
from unittest.mock import AsyncMock, Mock, patch

from test_power import load_module


OPTIONAL_IDS = {1, 2, 3, 8, 12, 13, 14, 19, 22, 24, 25, 26, 27, 43, 44}


class Features(IntFlag):
    SELECT_SOURCE = 1
    VOLUME_STEP = 2
    TURN_OFF = 4
    TURN_ON = 8
    NEXT_TRACK = 16
    PREVIOUS_TRACK = 32
    PLAY_MEDIA = 64
    VOLUME_MUTE = 128


class BaseEntity:
    available = True

    def __init__(self, coordinator):
        self.coordinator = coordinator


class ValidationError(ValueError):
    def __init__(self, message=None, **kwargs):
        super().__init__(message or kwargs.get("translation_key"))


class ControlsTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        module = load_module()
        fake = types.SimpleNamespace(CoordinatorEntity=BaseEntity, HomeAssistantError=RuntimeError,
                                     ButtonEntity=object, SelectEntity=object, RemoteEntity=object,
                                     ServiceValidationError=ValidationError,
                                     NumberEntity=object, NumberMode=Mock(),
                                     MediaPlayerEntity=object, MediaPlayerEntityFeature=Features,
                                     MediaPlayerDeviceClass=Mock(),
                                     MediaPlayerState=types.SimpleNamespace(
                                         PLAYING="playing", ON="on", OFF="off"))
        with patch.dict(sys.modules, {
            "test_metz.client": module.client, "homeassistant.components.remote": fake,
            "homeassistant.const": types.SimpleNamespace(EntityCategory=types.SimpleNamespace(DIAGNOSTIC="diagnostic")),
            "test_metz": module, "test_metz.guide": module.guide, "test_metz.mecari": module.mecari,
            "test_metz.const": module.const, "test_metz.schedule_cache": module.schedule_cache,
            "homeassistant.helpers.update_coordinator": fake,
            "homeassistant.exceptions": fake, "homeassistant.components.select": fake,
            "homeassistant.components.button": fake,
            "homeassistant.components.number": fake,
            "homeassistant.components.media_player": fake,
        }):
            self.remote = importlib.import_module("test_metz.remote")
            self.player = importlib.import_module("test_metz.media_player")
            self.number = importlib.import_module("test_metz.number")
            self.button = importlib.import_module("test_metz.button")
            self.select = importlib.import_module("test_metz.select")
        self.c = Mock(phase="on", command=AsyncMock(), async_request_refresh=AsyncMock())
        self.c._entry.data = {}
        self.c.epg_lock = asyncio.Lock()
        self.c.timer_lock = asyncio.Lock()
        self.c.schedule_cache = None
        self.c.data = module.client.Status({0: "Metz-TV", 16: "HDMI 1 (Chromeplayer)", 20: "Cinch AV"}, 0, 0)
        self.source = self.select.MetzInput(self.c)

    async def test_cache_actions_require_initialized_cache(self):
        module = load_module()
        coordinator = module.Coordinator(
            Mock(), Mock(data={"host": "192.0.2.1"}))
        self.assertIsNone(coordinator.schedule_cache)
        player = self.player.MetzPlayer(coordinator)
        for action, args in (
            (player.async_get_epg_cache, ()),
            (player.async_configure_epg_cache, ([90], 3)),
            (player.async_refresh_epg_cache, (True,)),
            (player.async_keep_epg_tv_on, ()),
        ):
            with self.subTest(action=action.__name__):
                with self.assertRaisesRegex(RuntimeError, "EPG-Speicher"):
                    await action(*args)
        coordinator._entry.async_create_background_task.assert_not_called()
        coordinator.hass.async_add_executor_job.assert_not_called()

    async def test_buttons(self):
        buttons = []
        await self.button.async_setup_entry(None, Mock(runtime_data=self.c, data={}), buttons.extend)
        for key in ("mute", "ch_up", "ch_down", "vol_up", "vol_down",
                    "epg", "menu", "up", "down", "left", "right", "ok", "back", "exit", "off"):
            button = next(b for b in buttons if b.action == key)
            await button.async_press()
            self.c.command.assert_awaited_with(self.c.tv.key, key)

    async def test_remote_buttons(self):
        buttons = []
        await self.button.async_setup_entry(None, Mock(runtime_data=self.c, data={}), buttons.extend)
        indexed = {button.action: button for button in buttons}
        for key in (
            "play", "pause", "stop", "record", "rewind", "forward",
            "pip", "text", "f1", "f2", "f3", "home", "portal",
        ):
            with self.subTest(key=key):
                self.c.command.reset_mock()
                self.assertTrue(indexed[key]._attr_entity_registry_enabled_default)
                await indexed[key].async_press()
                self.c.command.assert_awaited_once_with(self.c.tv.key, key)

    async def test_special_buttons(self):
        buttons = []
        await self.button.async_setup_entry(None, Mock(runtime_data=self.c, data={}), buttons.extend)
        indexed = {b.action: b for b in buttons if isinstance(b.action, int)}
        self.assertEqual(len(buttons), len({b._attr_unique_id for b in buttons}))
        self.assertEqual(set(indexed), OPTIONAL_IDS | {
            4, 5, 6, 9, 10, 11, 15, 16, 17, 18, 20, 28, 31, 37, 39,
        })
        root = Path(__file__).resolve().parents[1] / "custom_components/metz"
        for file in ("translations/de.json", "translations/en.json", "icons.json"):
            labels = json.loads((root / file).read_text(encoding="utf-8"))["entity"]["button"]
            for button in buttons:
                label = labels[button._attr_translation_key]
                self.assertTrue(label["default" if file == "icons.json" else "name"])
        for number, button in indexed.items():
            if number == 22:  # Handled by the separate screen controller.
                continue
            self.c.special = AsyncMock()
            await button.async_press()
            self.c.special.assert_awaited_once_with(number)
        self.c.command.assert_not_awaited()

    async def test_fresh_button_defaults_with_mac(self):
        buttons = []
        entry = Mock(runtime_data=self.c, data={"mac": "02:00:00:00:00:01"})
        await self.button.async_setup_entry(None, entry, buttons.extend)
        self.assertEqual(len(buttons), 68)
        disabled = {b.action for b in buttons if not b._attr_entity_registry_enabled_default}
        self.assertEqual(len(disabled), 19)
        self.assertIn(44, disabled)
        self.assertNotIn(37, disabled)

    async def test_tv_toggle(self):
        buttons = []
        self.c.turn_on = AsyncMock()
        entry = Mock(runtime_data=self.c, data={"mac": "02:00:00:00:00:01"})
        await self.button.async_setup_entry(None, entry, buttons.extend)
        self.assertEqual({b.action for b in buttons if not b._attr_entity_registry_enabled_default},
                         {*OPTIONAL_IDS, "screen_on", "functions", "wake", "off"})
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

    async def test_wake_buttons_unavailable_without_mac(self):
        self.c.mac = None
        self.c.turn_on = AsyncMock()
        for phase in ("on", "off", "unknown", "turning_off"):
            self.c.phase = phase
            for action in ("wake", "tv_power"):
                with self.subTest(phase=phase, action=action):
                    button = self.button.MetzButton(self.c, action)
                    self.assertFalse(button.available)
                    with self.assertRaisesRegex(ValidationError, "wake_requires_mac"):
                        await button.async_press()
        self.c.turn_on.assert_not_awaited()
        self.c.command.assert_not_awaited()

    async def test_status_button(self):
        self.c.phase = "off"
        button = self.button.MetzButton(self.c, "status")
        self.assertTrue(button.available)
        await button.async_press()
        self.c.async_request_refresh.assert_awaited_once()
        self.c.command.assert_not_awaited()

    async def test_optional_controls_without_mac(self):
        buttons = []
        await self.button.async_setup_entry(None, Mock(runtime_data=self.c, data={}), buttons.extend)
        indexed = {b.action: b for b in buttons}
        self.assertFalse({"tv_power", "wake"} & indexed.keys())
        self.assertTrue(indexed["off"]._attr_entity_registry_enabled_default)
        self.assertEqual({b.action for b in buttons if not b._attr_entity_registry_enabled_default},
                         {*OPTIONAL_IDS, "screen_on", "functions"})
        self.c.special = AsyncMock()
        for i in (43, 44):
            await indexed[i].async_press()
            self.c.special.assert_awaited_with(i)
        query = indexed["functions"]
        self.assertEqual(query._attr_entity_category, "diagnostic")
        self.c.command.return_value = [1, 26, 27, 30, 32, 33]
        query.async_write_ha_state = Mock()
        await query.async_press()
        self.assertEqual(query.extra_state_attributes["unknown_ids"], [33])
        self.assertEqual(query.extra_state_attributes["function_count"], 6)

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

    async def test_guide_entities(self):
        module = load_module()
        epg = module.mecari.NowNext("Nachrichten", 15, 1800000000, "Wetter", 5)
        self.c.programme = module.guide.Programme(90, "Das Erste HD", 1, "TV Liste 1", epg)
        self.c.tuner_active = True
        field = self.number.ChannelNumber(self.c)
        player = self.player.MetzPlayer(self.c)
        self.assertEqual(field.native_value, 1)
        self.assertEqual(player.media_content_type, "channel")
        self.assertEqual(player.media_channel, "1 · Das Erste HD")
        self.assertEqual(player.extra_state_attributes["station_name"], "Das Erste HD")
        self.assertEqual(player.extra_state_attributes["channel_number"], 1)
        self.assertEqual(player.media_title, "Nachrichten")
        attrs = player.extra_state_attributes
        self.assertEqual(attrs["station_id"], 90)
        self.assertEqual(attrs["next_title"], "Wetter")
        self.assertEqual(attrs["next_start_estimated"], "2027-01-15T08:15:00+00:00")
        self.c.tuner_active = False
        self.assertIsNone(field.native_value)
        self.assertIsNone(player.media_title)
        self.assertIsNone(player.media_channel)
        self.assertIsNone(player.media_content_type)
        self.assertNotIn("station_id", player.extra_state_attributes)

    async def test_channel_without_epg_or_complete_listing(self):
        module = load_module()
        self.c.tuner_active = True
        player = self.player.MetzPlayer(self.c)
        for name, slot, label in [
            ("Antenne", 1, "1 · Antenne"), ("Antenne", None, "Antenne"),
            (None, 4, "4"), (None, None, None),
        ]:
            with self.subTest(name=name, slot=slot):
                self.c.programme = module.guide.Programme(289, name, slot, None, None)
                self.assertEqual(player.media_channel, label)
                self.assertEqual(player.media_title, name)

    async def test_epg_selection(self):
        player = self.player.MetzPlayer(self.c)
        self.c._entry.entry_id = "tv"
        self.c.tuner_active = False
        self.c.guide.stations = {
            90: ("Erste", 1, "TV", "TV"), 61: ("ZDF", 2, "TV", "TV"),
            289: ("Radio", 1, "Radio", "Radio"),
        }
        player.hass = Mock()
        run = player.hass.async_add_executor_job = AsyncMock(return_value={"station_id": 90})
        data = await player.async_epg_details(stations=["tv:90"])
        self.assertEqual(data["station_name"], "Erste")
        for keys in (["tv:90", "tv:61", "tv:90"], ["all", "tv:90"]):
            run.reset_mock()
            run.side_effect = [self.player.MetzError("no EPG"), {"station_id": 61}]
            data = await player.async_epg_schedule(stations=keys)
            self.assertEqual([call.args[2] for call in run.await_args_list], [90, 61])
            self.assertEqual(data["stations"][0], {
                "station_id": 90, "error": "no EPG", "station_name": "Erste", "channel_number": 1,
            })
            self.assertEqual(data["stations"][1]["station_name"], "ZDF")
            self.assertEqual(data["remaining"], 0)
        run.side_effect = TimeoutError("timeout")
        data = await player.async_epg_details(stations=["all"])
        self.assertEqual(data["remaining"], 1)
        for keys in (["tv:289"], ["other:90"]):
            with self.assertRaisesRegex(ValueError, "no_stations"):
                await player.async_epg_details(stations=keys)
        with self.assertRaisesRegex(ValueError, "conflict"):
            await player.async_epg_details(stations=["all"], station_id=61)
        self.c.command.assert_not_awaited()

    async def test_filtered_summary(self):
        player = self.player.MetzPlayer(self.c)
        self.c.guide.stations = {i: (str(i), i, "TV", "TV") for i in range(1, 4)}
        player.hass = Mock()
        player.hass.async_add_executor_job = AsyncMock(side_effect=[
            self.player.MetzError("01 ff"), {"station_id": 2, "events": []},
            {"station_id": 3, "events": [{"title": "Test"}]},
        ])
        result = await player.async_epg_schedule(stations=["all"], only_with_data=True)
        self.assertEqual(result["summary"], {"requested": 3, "with_data": 1, "empty": 1, "failed": 1})
        self.assertEqual(result["remaining"], 0)
        self.assertEqual([row["station_id"] for row in result["stations"]], [3])

    async def test_details_filter(self):
        player = self.player.MetzPlayer(self.c)
        self.c.guide.stations = {90: ("Erste", 1, "TV", "TV")}
        player.hass = Mock()
        player.hass.async_add_executor_job = AsyncMock(return_value={
            "station_id": 90, "current": {}, "next": {"title": "Wetter"},
        })
        result = await player.async_epg_details(stations=["all"], only_with_data=True)
        self.assertEqual(result["summary"]["with_data"], 1)
        self.assertEqual(result["stations"][0]["next"]["title"], "Wetter")

    async def test_timer_action(self):
        player = self.player.MetzPlayer(self.c)
        player.hass = Mock()
        run = player.hass.async_add_executor_job = AsyncMock(return_value={"count": 0, "timers": []})
        self.c.tuner_active = False
        self.assertEqual(await player.async_get_timers(), {"count": 0, "timers": []})
        run.assert_awaited_once_with(self.player.read_timers, self.c.tv.host, self.c.guide.stations)
        self.c.command.assert_not_awaited()
        run.side_effect = TimeoutError("timeout")
        with self.assertRaisesRegex(RuntimeError, "timeout"):
            await player.async_get_timers()
        self.c.phase = "off"
        with self.assertRaisesRegex(ValueError, "tv_off"):
            await player.async_get_timers()
        self.assertEqual(run.await_count, 2)

    async def test_timer_write_actions(self):
        player = self.player.MetzPlayer(self.c)
        player.hass = Mock()
        run = player.hass.async_add_executor_job = AsyncMock(return_value={"created": True})
        self.c._await_tv_write = AsyncMock(side_effect=run)
        self.c.guide.stations = {90: ("Erste", 1, "TV", "TV"), 289: ("Radio", 1, "Radio", "Radio")}
        self.c.tuner_active = False
        start = "2027-01-01T20:15:00+01:00"
        self.assertEqual(await player.async_create_timer(90, start, 30), {"created": True})
        run.assert_awaited_once_with(self.player.create_recording_timer, self.c.tv.host, 90, 1, start, 30, self.c.guide.stations)
        run.return_value = {"deleted": True, "timer_id": 42}
        self.assertEqual(await player.async_delete_timer(42), {"deleted": True, "timer_id": 42})
        run.assert_awaited_with(self.player.delete_recording_timer, self.c.tv.host, 42)
        for sid in (289, 123):
            with self.assertRaisesRegex(ValueError, "timer_station"):
                await player.async_create_timer(sid, start, 30)
        self.c.phase = "off"
        for action in (lambda: player.async_create_timer(90, start, 30), lambda: player.async_delete_timer(42)):
            with self.assertRaisesRegex(ValueError, "tv_off"):
                await action()
        self.assertEqual(run.await_count, 2)
        self.c.command.assert_not_awaited()

    async def test_cancelled_direct_timer_write_holds_lock(self):
        module = load_module()
        coordinator = module.Coordinator(
            Mock(), Mock(data={"host": "192.0.2.1"}))
        coordinator.phase = "on"
        coordinator.schedule_cache = Mock(next_timer_poll=1000)
        player = self.player.MetzPlayer(coordinator)
        player.hass = coordinator.hass
        entered, release = asyncio.Event(), asyncio.Event()

        async def execute(action, host, timer_id):
            self.assertIs(action, self.player.delete_recording_timer)
            entered.set()
            await release.wait()
            return {"deleted": True, "timer_id": timer_id}

        coordinator.hass.async_add_executor_job = AsyncMock(side_effect=execute)
        task = asyncio.create_task(player.async_delete_timer(42))
        await asyncio.wait_for(entered.wait(), 1)
        task.cancel()
        await asyncio.sleep(0)
        self.assertTrue(coordinator.timer_lock.locked())
        self.assertFalse(task.done())
        release.set()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertFalse(coordinator.timer_lock.locked())
        self.assertEqual(coordinator.schedule_cache.next_timer_poll, 0)
        coordinator.schedule_cache.forget_timer.assert_not_called()

    async def test_timer_waiting_action_rechecks_power(self):
        player = self.player.MetzPlayer(self.c)
        player.hass = Mock()
        run = player.hass.async_add_executor_job = AsyncMock()
        async with self.c.timer_lock:
            pending = asyncio.create_task(player.async_delete_timer(42))
            await asyncio.sleep(0)
            self.c.phase = "off"
        with self.assertRaisesRegex(ValueError, "tv_off"):
            await pending
        run.assert_not_awaited()

    async def test_epg_actions(self):
        player = self.player.MetzPlayer(self.c)
        player.hass = Mock()
        run = player.hass.async_add_executor_job = AsyncMock(return_value={"station_id": 61})
        self.c.tuner_active = False
        self.c.guide.stations = {61: ("ZDF HD", 2, "TV 1", "TV")}
        with self.assertRaises(ValueError):
            await player.async_epg_details()
        run.assert_not_awaited()
        result = await player.async_epg_schedule(station_id=61)
        run.assert_awaited_once_with(self.player.read_epg, self.c.tv.host, 61, 6)
        self.assertEqual(result["station_name"], "ZDF HD")
        self.assertEqual(result["channel_number"], 2)
        self.c.command.assert_not_awaited()
        self.c.tuner_active = True
        run.side_effect = TimeoutError("timeout")
        with self.assertRaisesRegex(RuntimeError, "timeout"):
            await player.async_epg_details()
        self.c.phase = "off"
        with self.assertRaises(ValueError):
            await player.async_epg_schedule(station_id=61)

    async def test_player_channels(self):
        player = self.player.MetzPlayer(self.c)
        self.c.tuner_active = True
        self.c.select_channel = AsyncMock()
        self.assertEqual(player.state, "playing")
        controls = Features.NEXT_TRACK | Features.PREVIOUS_TRACK | Features.PLAY_MEDIA
        self.assertEqual(player.supported_features & controls, controls)
        await player.async_media_next_track()
        self.c.command.assert_awaited_with(self.c.tv.key, "ch_up")
        await player.async_media_previous_track()
        self.c.command.assert_awaited_with(self.c.tv.key, "ch_down")
        await player.async_play_media("channel", "12")
        self.c.select_channel.assert_awaited_once_with("12")
        self.c.tuner_active = False
        self.assertEqual(player.state, "on")
        self.assertFalse(player.supported_features & controls)

    async def test_number_entry(self):
        field = self.number.ChannelNumber(self.c)
        self.c.select_channel = AsyncMock()
        self.c.tuner_active = True
        self.assertTrue(field.available)
        await field.async_set_native_value(123.0)
        self.c.select_channel.assert_awaited_once_with("123")
        for value in (None, True, False, float("nan"), float("inf"),
                      -float("inf"), 1.5, 0, -1, 10000, 10**400, "bad"):
            with self.subTest(value=value), self.assertRaises(ValidationError):
                await field.async_set_native_value(value)
        self.c.select_channel.assert_awaited_once_with("123")
        for value in (1, 9999.0):
            await field.async_set_native_value(value)
        self.assertEqual(self.c.select_channel.await_args_list[-1].args, ("9999",))
        self.c.tuner_active = False
        self.assertFalse(field.available)

    async def test_player_mute(self):
        self.c.mute = AsyncMock()
        player = self.player.MetzPlayer(self.c)
        self.assertTrue(player.supported_features & Features.VOLUME_MUTE)
        await player.async_mute_volume(True)
        self.c.mute.assert_awaited_once_with(True)

    async def test_card_lock_does_not_block_automations_or_switch_tv(self):
        remote = self.remote.MetzRemote(self.c)
        remote.async_write_ha_state = Mock()
        await remote.async_turn_on()
        self.assertIs(remote.is_on, True)
        await remote.async_turn_off()
        self.assertIs(remote.is_on, False)
        self.c.turn_on.assert_not_called()
        self.c.command.assert_not_awaited()
        self.assertEqual(remote.async_write_ha_state.call_count, 2)
        await remote.async_send_command(["menu", "ok"], delay_secs=0)
        self.assertEqual([c.args[1] for c in self.c.command.await_args_list], ["menu", "ok"])
        self.assertIs(remote.is_on, False)
        self.c.phase = "off"
        await remote.async_turn_on()
        self.assertIs(remote.is_on, False)

    async def test_remote_none_defaults_and_zero_delay(self):
        remote = self.remote.MetzRemote(self.c)
        with patch.object(self.remote.asyncio, "sleep", new_callable=AsyncMock) as sleep:
            await remote.async_send_command(["menu", "ok"], num_repeats=None, delay_secs=None)
            self.assertEqual([c.args[1] for c in self.c.command.await_args_list], ["menu", "ok"])
            sleep.assert_awaited_once_with(0.4)
            self.c.command.reset_mock()
            sleep.reset_mock()
            await remote.async_send_command("ok", num_repeats=2, delay_secs=0)
            self.assertEqual(self.c.command.await_count, 2)
            sleep.assert_awaited_once_with(0)

    async def test_remote_invalid_parameters_do_not_send_keys(self):
        remote = self.remote.MetzRemote(self.c)
        for kwargs in ({"num_repeats": True}, {"num_repeats": 0},
                       {"num_repeats": 1.5}, {"delay_secs": float("nan")},
                       {"delay_secs": float("inf")}, {"delay_secs": -1},
                       {"delay_secs": "bad"}, {"delay_secs": False},
                       {"delay_secs": 10**400}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValidationError):
                await remote.async_send_command("ok", **kwargs)
        self.c.command.assert_not_awaited()
        self.c.async_request_refresh.assert_not_awaited()

    def test_remote_enabled_by_default(self):
        self.assertIs(self.remote.MetzRemote._attr_entity_registry_enabled_default, True)

    def test_mute_icon_tracks_player(self):
        button = self.button.MetzButton(self.c, "mute")
        player = self.player.MetzPlayer(self.c)
        for muted, icon in ((None, "mdi:volume-high"), (True, "mdi:volume-off"),
                            (False, "mdi:volume-high")):
            self.c.muted = muted
            self.assertIs(player.is_volume_muted, muted)
            self.assertEqual(button.icon, icon)

    async def test_color_keys(self):
        buttons = []
        await self.button.async_setup_entry(None, Mock(runtime_data=self.c, data={}), buttons.extend)
        for key in ("red", "green", "yellow", "blue"):
            button = next(b for b in buttons if b.action == key)
            self.assertTrue(button._attr_entity_registry_enabled_default)
            await button.async_press()
            self.c.command.assert_awaited_with(self.c.tv.key, key)
