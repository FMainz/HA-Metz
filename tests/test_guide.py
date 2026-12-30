"""Simulate programme updates without contacting a television."""
import asyncio
import unittest
from unittest.mock import AsyncMock, Mock, patch

from test_power import load_module


class GuideTest(unittest.TestCase):
    def setUp(self):
        self.m = load_module()
        self.guide = self.m.guide.Guide("tv")
        self.api = Mock()
        self.api.get_station_id.return_value = 90
        self.api.get_now_next.return_value = self.m.mecari.NowNext("A", 10, 1000, "B", 5)
        self.rows = [
            ("TV", "TV 1", 1, 90, "Erste"),
            ("TV", "TV 1", 2, 61, "ZDF"),
            ("TV", "Favoriten", 8, 90, "Erste"),
            ("Radio", "Radio 1", 1, 289, "Radio"),
        ]
        self.clock = Mock(return_value=0)
        self.wall = Mock(return_value=1580)
        self.parse = Mock(return_value=self.rows)
        self.enterContext(patch.multiple(self.m.guide, mecari=self.api, parse=self.parse,
                                         monotonic=self.clock, time=self.wall))

    def test_timer_window(self):
        self.api.get_timers.return_value = [
            self.m.mecari.TimerEntry(123, 42, 1000, 1600, 1, "", bytes(8), "Ärzte", "Folge 1")
        ]
        for when, state in ((999, "scheduled"), (1000, "in_window"), (1600, "elapsed")):
            self.wall.return_value = when
            response = self.m.guide.read_timers("tv")
            self.assertEqual(response["count"], 1)
            self.assertEqual(response["timers"][0], dict(
                timer_id=123, event_id=42, start="1970-01-01T00:16:40+00:00",
                end="1970-01-01T00:26:40+00:00", title="Ärzte", short="Folge 1",
                channel_number=1, window_state=state))
        self.api.get_timers.return_value = []
        self.assertEqual(self.m.guide.read_timers("tv"), {"count": 0, "timers": []})

    def test_create_recording_timer_and_duplicate(self):
        timer = self.m.mecari.TimerEntry(123, 42, 2000, 2300, 1, "", bytes(8), "Test", "")
        self.api.get_timers.side_effect = [[], [timer], [timer]]
        self.api.create_timer.return_value = 123
        start = "1970-01-01T01:33:20+01:00"
        result = self.m.guide.create_recording_timer("tv", 90, 1, start, 5)
        self.assertTrue(result["created"])
        self.assertEqual(result["timer"]["timer_id"], 123)
        self.assertEqual(result["timer"]["start"], "1970-01-01T00:33:20+00:00")
        self.api.create_timer.assert_called_once_with("tv", 90, 2000, 5)
        result = self.m.guide.create_recording_timer("tv", 90, 1, start, 5)
        self.assertFalse(result["created"])
        self.assertEqual(result["timer"]["timer_id"], 123)
        self.api.create_timer.assert_called_once()

    def test_create_unknown_programme_blocks_ambiguous_duplicate(self):
        timer = self.m.mecari.TimerEntry(123, 42, 2000, 2300, 1, "", bytes(8), "Test", "")
        self.api.get_timers.return_value = [timer]
        with self.assertRaisesRegex(ValueError, "Programmnummer.*unbekannt"):
            self.m.guide.create_recording_timer("tv", 90, None, "1970-01-01T00:33:20Z", 5)
        self.api.create_timer.assert_not_called()

    def test_create_unknown_programme_without_duplicate(self):
        older = self.m.mecari.TimerEntry(123, 42, 1800, 2100, 1, "", bytes(8), "Other", "")
        timer = older._replace(timer_id=124, start=2000, end=2300, program=3)
        self.api.get_timers.side_effect = [[older], [older, timer]]
        self.api.create_timer.return_value = 124
        result = self.m.guide.create_recording_timer("tv", 90, None, "1970-01-01T00:33:20Z", 5)
        self.assertTrue(result["created"])
        self.assertEqual(result["timer"]["timer_id"], 124)
        self.api.create_timer.assert_called_once_with("tv", 90, 2000, 5)

    def test_create_known_different_programme_with_same_time(self):
        other = self.m.mecari.TimerEntry(123, 42, 2000, 2300, 1, "", bytes(8), "Other", "")
        timer = other._replace(timer_id=124, program=2)
        self.api.get_timers.side_effect = [[other], [other, timer]]
        self.api.create_timer.return_value = 124
        result = self.m.guide.create_recording_timer("tv", 61, 2, "1970-01-01T00:33:20Z", 5)
        self.assertTrue(result["created"])
        self.api.create_timer.assert_called_once_with("tv", 61, 2000, 5)

    def test_timer_label_overrides_conflicting_programme_number(self):
        stations = {299: ("Nick/Comedy Central+1", 28, "TV Liste 1", "TV"),
                    130: ("Radio Bremen HD", 22, "TV Liste 1", "TV")}
        timer = self.m.mecari.TimerEntry(18154707, 1235, 2000, 2300, 22,
                    "Nick/Comedy Central+1", bytes(8), "Futurama", "Futurama")
        self.api.get_timers.return_value = [timer]
        row = self.m.guide.read_timers("tv", stations)["timers"][0]
        self.assertEqual((row["channel_number"], row["station_id"], row["station_name"]),
                         (22, 299, "Nick/Comedy Central+1"))
        result = self.m.guide.create_recording_timer("tv", 299, 28, "1970-01-01T00:33:20Z", 5, stations, 1235)
        self.assertFalse(result["created"])
        self.assertEqual(result["timer"]["station_id"], 299)
        self.api.create_timer.assert_not_called()
        # The raw slot 22 must not cause a false match on Radio Bremen.
        other = timer._replace(timer_id=18154708, logo="Radio Bremen HD", program=22)
        self.api.get_timers.side_effect = [[timer], [timer, other]]
        self.api.create_timer.return_value = 18154708
        result = self.m.guide.create_recording_timer("tv", 130, 22, "1970-01-01T00:33:20Z", 5, stations, 1235)
        self.assertTrue(result["created"])
        self.assertEqual(result["timer"]["station_id"], 130)

    def test_ambiguous_timer_label_blocks_duplicate(self):
        stations = {299: ("Nick", 28, "TV Liste 1", "TV"), 300: ("Nick", 22, "TV Liste 1", "TV")}
        timer = self.m.mecari.TimerEntry(123, 42, 2000, 2300, 22, "Nick", bytes(8), "Test", "")
        self.api.get_timers.return_value = [timer]
        self.assertNotIn("station_id", self.m.guide.read_timers("tv", stations)["timers"][0])
        with self.assertRaisesRegex(ValueError, "unbekannt"):
            self.m.guide.create_recording_timer("tv", 299, 28, "1970-01-01T00:33:20Z", 5, stations, 42)
        self.api.create_timer.assert_not_called()

    def test_create_recording_timer_invalid_before_io(self):
        for sid, start, duration in (
            (0, "1970-01-01T00:33:20+00:00", 5),
            (90, "1970-01-01T00:33:20", 5),
            (90, "1970-01-01T00:10:00+00:00", 5),
            (90, "1970-01-01T00:33:20Z", 0),
            (90, "1970-01-01T00:33:20Z", 2.5),
        ):
            with self.assertRaises(ValueError):
                self.m.guide.create_recording_timer("tv", sid, 1, start, duration)
        self.api.get_timers.assert_not_called()
        self.api.create_timer.assert_not_called()

    def test_create_ambiguous_never_retries(self):
        self.api.get_timers.side_effect = [[], []]
        self.api.create_timer.return_value = 123
        start = "1970-01-01T00:33:20Z"
        with self.assertRaisesRegex(self.m.client.MetzError, "not yet in the list"):
            self.m.guide.create_recording_timer("tv", 90, 1, start, 5)
        self.api.create_timer.assert_called_once()
        self.api.create_timer.reset_mock()
        self.api.create_timer.side_effect = self.m.client.MetzError("timeout")
        self.api.get_timers.side_effect = [[]]
        with self.assertRaisesRegex(self.m.client.MetzError, "before retrying"):
            self.m.guide.create_recording_timer("tv", 90, 1, start, 5)
        self.api.create_timer.assert_called_once()

    def test_delete_recording_timer_verified(self):
        timer = self.m.mecari.TimerEntry(123, 42, 2000, 2300, 1, "", bytes(8), "Test", "")
        self.api.get_timers.side_effect = [[timer], []]
        self.assertEqual(self.m.guide.delete_recording_timer("tv", 123),
                         {"deleted": True, "timer_id": 123})
        self.api.delete_timer.assert_called_once_with("tv", 123)

    def test_delete_blocks_current_or_missing_timer(self):
        timer = self.m.mecari.TimerEntry(123, 42, 1000, 2300, 1, "", bytes(8), "Test", "")
        self.api.get_timers.side_effect = [[timer], []]
        for match in range(2):
            with self.assertRaises(ValueError):
                self.m.guide.delete_recording_timer("tv", 123)
        self.api.delete_timer.assert_not_called()

    def test_delete_not_verified(self):
        timer = self.m.mecari.TimerEntry(123, 42, 2000, 2300, 1, "", bytes(8), "Test", "")
        self.api.get_timers.side_effect = [[timer], [timer]]
        with self.assertRaisesRegex(self.m.client.MetzError, "still in the list"):
            self.m.guide.delete_recording_timer("tv", 123)
        self.api.delete_timer.assert_called_once()

    def test_details_main_picture(self):
        self.api.get_epg_details.return_value = self.m.mecari.EpgDetails("Ä", "Lang", "B", "Text")
        result = self.m.guide.read_epg("tv")
        self.api.get_epg_details.assert_called_once_with("tv", 90)
        self.assertEqual(result["current"]["short"], "Ä")
        self.assertEqual(result["next"]["long"], "Text")
        self.assertEqual(result["next"]["start_estimated"], "1970-01-01T00:26:40+00:00")

    def test_explicit_schedule(self):
        self.api.get_epg_events.return_value = [
            self.m.mecari.EpgEvent(17, 1000, 1600, 0, bytes(8), "A", "B", "C")
        ]
        result = self.m.guide.read_epg("tv", 61, 24)
        self.api.get_station_id.assert_not_called()
        self.api.get_epg_events.assert_called_once_with("tv", 61, 1580, 87980)
        self.assertEqual(result["events"][0], dict(
            event_id=17, start="1970-01-01T00:16:40+00:00", end="1970-01-01T00:26:40+00:00",
            title="A", short="B", long="C"))

    def test_change_and_cache(self):
        self.assertEqual(self.guide.read().slot, 1)
        self.assertEqual(self.guide.read().epg.title, "A")
        self.api.get_now_next.assert_called_once_with("tv", 90)
        self.api.get_station_id.return_value = 61
        self.api.get_now_next.return_value = self.m.mecari.NowNext("Z", 5, 1500, "", 0)
        changed = self.guide.read()
        self.assertEqual((changed.name, changed.slot, changed.epg.title), ("ZDF", 2, "Z"))
        self.api.get_now_next.assert_called_with("tv", 61)
        self.api.get_station_list.assert_called_once()
        self.clock.return_value = 3601
        self.guide.read()
        self.assertEqual(self.api.get_station_list.call_count, 2)

    def test_event_boundary(self):
        self.guide.read()
        self.clock.return_value = 21
        self.wall.return_value = 1601
        self.assertIsNone(self.guide.read().epg)
        self.assertEqual(self.api.get_now_next.call_count, 2)

    def test_radio_and_missing_epg(self):
        self.api.get_station_id.return_value = 289
        self.assertEqual(self.guide.read().name, "Radio")
        self.api.get_now_next.assert_not_called()
        self.api.get_station_id.return_value = 90
        self.api.get_now_next.side_effect = self.m.client.MetzError("no EPG")
        result = self.guide.read()
        self.assertEqual(result.slot, 1)
        self.assertIsNone(result.epg)
        self.api.get_station_id.side_effect = TimeoutError()
        self.assertIsNone(self.guide.read())

    def test_list_failure_and_retry(self):
        self.parse.side_effect = ValueError()
        self.assertEqual(self.guide.read().epg.title, "A")
        self.assertIsNone(self.guide.read().slot)
        self.api.get_station_list.assert_called_once()
        self.parse.side_effect = None
        self.clock.return_value = 301
        self.assertEqual(self.guide.read().slot, 1)

    def test_parser_rejects_truncation(self):
        with self.assertRaises(ValueError):
            self.m.stations.parse(bytes.fromhex("0005 0100 0000"))


class BackgroundTest(unittest.IsolatedAsyncioTestCase):
    async def test_register_timer_actions(self):
        m = load_module()
        hass = Mock(config=Mock(components=set()))
        self.assertTrue(await m.async_setup(hass, {}))
        calls = {call.args[2]: call.kwargs for call in m.services.async_register_platform_entity_service.call_args_list}
        self.assertEqual(calls["get_timers"]["supports_response"], m.services.SupportsResponse.ONLY)
        for action in ("create_timer", "delete_timer"):
            self.assertEqual(calls[action]["func"], f"async_{action}")
            self.assertEqual(calls[action]["supports_response"], m.services.SupportsResponse.OPTIONAL)

    async def test_hdmi_loads_choices_without_tuning(self):
        m = load_module()
        hass = Mock(data={}, config=Mock(language="de"))
        hass.async_add_executor_job = AsyncMock(side_effect=lambda fn: fn())
        entry = Mock(entry_id="tv", data={"host": "192.0.2.1"})
        c = m.Coordinator(hass, entry)
        c.phase = "on"
        c.data = m.client.Status({}, 16, 0)
        hass.data["metz"] = {"tv": c}
        with patch.object(m.guide, "mecari") as api, patch.object(m.guide, "parse", return_value=[
            ("TV", "TV 1", 1, 90, "Erste"), ("Radio", "Radio 1", 1, 289, "Radio")
        ]):
            await c._read_programme(0)
            await c._read_programme(0)
            api.get_station_list.assert_called_once()
            api.get_station_id.assert_not_called()
            api.tune_station.assert_not_called()
        self.assertEqual(m.services.async_set_service_schema.call_count, 2)
        for call in m.services.async_set_service_schema.call_args_list:
            field = call.args[3]["fields"]["only_with_data"]
            self.assertIs(field["required"], True)
            self.assertIs(field["default"], False)
            self.assertEqual(field["selector"], {"boolean": {}})
            options = call.args[3]["fields"]["stations"]["selector"]["select"]["options"]
            self.assertEqual(options, [{"label": "Alle TV-Sender", "value": "all"},
                                       {"label": "1 · Erste", "value": "tv:90"}])

    async def test_delayed_response_does_not_block_control_or_replace_hdmi(self):
        m = load_module()
        entry = Mock(data={"host": "192.0.2.1"})
        entry.async_create_background_task.side_effect = (
            lambda hass, coro, name: asyncio.create_task(coro)
        )
        hass = Mock()
        c = m.Coordinator(hass, entry)
        c.async_update_listeners = Mock()
        c.tv = Mock()
        c.tv.status.return_value = m.client.Status({}, 0, 0)
        pending = asyncio.Future()

        async def execute(fn, *args):
            if fn == c.guide.read:
                return await pending
            return fn(*args)

        hass.async_add_executor_job = AsyncMock(side_effect=execute)
        c.data = await c._async_update_data()
        await asyncio.sleep(0)
        await asyncio.wait_for(c.command(c.tv.key, "vol_up"), 1)
        c.data = await c._async_update_data()
        entry.async_create_background_task.assert_called_once()
        c.tv.status.return_value = m.client.Status({}, 16, 0)
        c.data = await c._async_update_data()
        pending.set_result(m.guide.Programme(90, "Erste", 1, "TV", None))
        await c._guide_task
        self.assertIsNone(c.programme)
        c.async_update_listeners.assert_not_called()

        # Returning to the tuner publishes a fresh result and notifies entities.
        c.tv.status.return_value = m.client.Status({}, 0, 0)
        pending = asyncio.Future()
        c.data = await c._async_update_data()
        expected = m.guide.Programme(61, "ZDF", 2, "TV", None)
        pending.set_result(expected)
        await c._guide_task
        self.assertEqual(c.programme, expected)
        c.async_update_listeners.assert_called_once()
        c.transition("off")
        self.assertIsNone(c.programme)
