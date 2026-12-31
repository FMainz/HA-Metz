"""Simulate coordinator timing without network or a Home Assistant installation."""
import asyncio
import importlib.util
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import AsyncMock, Mock, patch
from typing import Generic, TypeVar


_Data = TypeVar("_Data")


class Base(Generic[_Data]):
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
                                  "homeassistant.helpers.config_validation": Mock(),
                                  "homeassistant.exceptions": fake,
                                  "homeassistant.helpers.update_coordinator": fake}):
        spec.loader.exec_module(module)
    return module


class PowerTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.m = load_module().coordinator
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

    async def test_shutdown_missing_previous_status(self):
        self.c.phase = "on"
        self.c.data = None
        self.c.shutdown = self.m.Shutdown(0)
        self.c.data = await self.tick(1)
        self.assertEqual(self.c.data.active, 0)
        self.assertEqual(self.c.phase, "on")
        self.assertIsNotNone(self.c.shutdown)
        await self.tick(15)
        self.assertIsNone(self.c.shutdown)
        self.assertEqual(self.c.phase, "on")
        self.m.wake.assert_not_called()

    async def test_shutdown_missing_status_after_first_timeout(self):
        self.c.phase = "on"
        self.c.data = None
        self.c.shutdown = self.m.Shutdown(0)
        error = self.m.MetzError()
        error.__cause__ = TimeoutError()
        self.c.tv.status.side_effect = error
        self.c.data = await self.tick(1)
        self.assertEqual(self.c.data, self.m.Status({}, None, None))
        self.assertEqual(self.c.phase, "on")
        await self.tick(2)
        self.assertEqual(self.c.phase, "turning_off")
        self.m.wake.assert_not_called()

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

    async def test_shutdown_timeout_warns_and_discards_pending_wake(self):
        self.m.ping.return_value = True
        await self.c.command(self.c.tv.key, "off")
        await self.c.turn_on()
        with self.assertLogs(self.m._LOGGER, level="WARNING") as logs:
            await self.tick(60)
        self.assertEqual(len(logs.records), 1)
        self.assertEqual(logs.records[0].getMessage(),
                         "Shutdown timed out, skipping pending Wake-on-LAN")
        self.assertIsNone(self.c.shutdown)
        self.m.wake.assert_not_called()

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

    async def test_missing_schedule_cache_blocks_manual_refresh(self):
        self.c.phase = "off"
        self.c.schedule_cache = None
        with self.assertRaisesRegex(RuntimeError, "EPG-Speicher"):
            self.c.start_manual_epg_refresh(True)
        self.c._entry.async_create_background_task.assert_not_called()
        with self.assertRaisesRegex(RuntimeError, "EPG-Speicher"):
            await self.c._manual_epg_refresh(True)
        self.m.wake.assert_not_called()
        self.c.tv.key.assert_not_called()
        self.c.hass.async_add_executor_job.assert_not_awaited()

    def _manual_cache(self, phase):
        self.c.phase = phase
        self.c.data = self.m.Status({}, 0, 0) if phase == "on" else self.m.Status({}, None, None)
        self.c.schedule_cache = Mock(manual_busy=True, manual_keep_on=False, refresh=AsyncMock())
        self.c.async_refresh = AsyncMock()
        self.m.get_station_id = Mock(return_value=90)
        self.m.get_timers = Mock(return_value=[])
        return self.c.schedule_cache

    async def test_manual_epg_already_reachable_never_switches_off(self):
        cache = self._manual_cache("on")
        await self.c._manual_epg_refresh(True)
        self.assertEqual(cache.manual_initial_power, "on")
        cache.refresh.assert_awaited_once_with(self.c)
        self.m.wake.assert_not_called()
        self.c.tv.key.assert_not_called()
        self.assertEqual(cache.manual_status, "complete")

    async def test_manual_epg_off_without_permission_does_not_wake(self):
        cache = self._manual_cache("off")
        await self.c._manual_epg_refresh(False)
        cache.refresh.assert_not_awaited()
        self.m.wake.assert_not_called()
        self.assertEqual(cache.manual_status, "error")

    async def _wait_simulated(self, phase, seconds):
        self.c.transition(phase)
        self.c.shutdown = None
        self.c.started = None
        self.c.data = self.m.Status({}, 0, 0) if phase == "on" else self.m.Status({}, None, None)
        return True

    async def test_manual_epg_wake_refresh_restore(self):
        cache = self._manual_cache("off")
        self.c._wait_epg_phase = AsyncMock(side_effect=self._wait_simulated)
        await self.c._manual_epg_refresh(True)
        self.assertEqual(cache.manual_initial_power, "off")
        self.m.wake.assert_called_once_with(self.c.mac)
        cache.refresh.assert_awaited_once_with(self.c)
        self.c.tv.key.assert_called_once_with("off")
        self.assertEqual(self.c.phase, "off")
        self.assertEqual(cache.manual_status, "complete")
        self.assertFalse(cache.manual_busy)

    async def test_first_manual_epg_refresh_initializes_six_stations(self):
        cache = self._manual_cache("off")
        cache.watched = []
        cache.days = 3
        self.c.guide.stations = {
            289: ("Radio", 1, "Radio", "Radio"),
            111: ("Seven", 7, "TV", "TV"),
            **{90+i: (str(i), i+1, "TV", "TV") for i in range(6)},
        }
        async def configure(ids, days, stations):
            cache.watched = ids
        cache.configure = AsyncMock(side_effect=configure)
        self.c._wait_epg_phase = AsyncMock(side_effect=self._wait_simulated)
        await self.c._manual_epg_refresh(True)
        cache.configure.assert_awaited_once_with(list(range(90,96)),3,self.c.guide.stations)
        self.m.wake.assert_called_once()
        cache.refresh.assert_awaited_once_with(self.c)
        self.c.tv.key.assert_called_once_with("off")
        self.assertEqual(self.c.phase, "off")

    async def test_manual_epg_user_keep_on_prevents_standby(self):
        cache = self._manual_cache("off")
        self.c._wait_epg_phase = AsyncMock(side_effect=self._wait_simulated)
        async def keep(c):
            c.keep_epg_tv_on()
        cache.refresh.side_effect = keep
        await self.c._manual_epg_refresh(True)
        self.m.wake.assert_called_once()
        self.c.tv.key.assert_not_called()
        self.assertEqual(self.c.phase, "on")
        self.assertEqual(cache.manual_status, "kept_on")

    async def test_manual_epg_hdmi_or_changed_station_prevents_standby(self):
        for status, stations in ((self.m.Status({}, 16, 0), [90]), (self.m.Status({}, 0, 0), [90,61])):
            cache = self._manual_cache("off")
            self.c._wait_epg_phase = AsyncMock(side_effect=self._wait_simulated)
            self.c.tv.status.return_value = status
            self.m.get_station_id.side_effect = stations
            await self.c._manual_epg_refresh(True)
            self.c.tv.key.assert_not_called()
            self.assertEqual(cache.manual_status, "error")

    async def test_manual_epg_imminent_recording_prevents_standby(self):
        cache = self._manual_cache("off")
        self.c._wait_epg_phase = AsyncMock(side_effect=self._wait_simulated)
        self.m.time = Mock(return_value=1000)
        self.m.get_timers.return_value = [Mock(start=1100,end=1500)]
        await self.c._manual_epg_refresh(True)
        self.c.tv.key.assert_not_called()
        self.assertEqual(cache.manual_status, "error")

    async def test_manual_epg_unknown_power_never_wakes(self):
        cache = self._manual_cache("unknown")
        await self.c._manual_epg_refresh(True)
        self.m.wake.assert_not_called()
        cache.refresh.assert_not_awaited()
        self.assertEqual(cache.manual_status, "error")

    async def test_timer_cache_read_only_if_reachable(self):
        self.c.schedule_cache = Mock(next_timer_poll=0, replace_timers=AsyncMock())
        self.m.read_timers = Mock(return_value={"timers":[{"timer_id":42}]})
        self.c.phase = "off"
        await self.c.refresh_cached_timers()
        self.m.read_timers.assert_not_called()
        self.c.phase = "on"
        await self.c.refresh_cached_timers()
        self.m.read_timers.assert_called_once_with(self.c.tv.host,self.c.guide.stations)
        self.c.schedule_cache.replace_timers.assert_awaited_once_with([{"timer_id":42}])
        await self.c.refresh_cached_timers()
        self.m.read_timers.assert_called_once()
        self.m.wake.assert_not_called()
        self.c.tv.key.assert_not_called()

    def _record_setup(self, phase):
        cache = self._manual_cache(phase)
        cache.manual_busy = False
        self.c.guide.stations = {90: ("Erste", 1, "TV", "TV")}
        self.c._wait_epg_phase = AsyncMock(side_effect=self._wait_simulated)
        self.m.time = Mock(return_value=1000)
        self.m.get_epg_events = Mock(return_value=[Mock(event_id=7, start_utc=4000, end_utc=4300)])
        self.m.create_recording_timer = Mock(return_value={"created": True, "timer": {"timer_id": 42}})
        return ("1970-01-01T01:06:40+00:00", "1970-01-01T01:11:40+00:00")

    async def test_record_wakes_verifies_and_restores(self):
        start,end = self._record_setup("off")
        result = await self.c.program_recording(90,start,5,True,7,end)
        self.m.wake.assert_called_once_with(self.c.mac)
        self.m.get_epg_events.assert_called_once_with(self.c.tv.host,90,400,7900)
        self.m.create_recording_timer.assert_called_once_with(self.c.tv.host,90,1,start,5,self.c.guide.stations,7)
        self.c.tv.key.assert_called_once_with("off")
        self.assertEqual(result["power_result"],"standby")

    async def test_record_short_event_verified_in_wider_window(self):
        start,end = self._record_setup("on")
        # Live Topas observation: the narrow window omitted the target;
        # widening the request returned it with neighbours and original times.
        def epg(host, station, a, b):
            if (a,b)==(4000,4300):
                return []
            self.assertEqual((a,b),(400,7900))
            return [Mock(event_id=6,start_utc=3700,end_utc=4000),
                    Mock(event_id=7,start_utc=4000,end_utc=4300),
                    Mock(event_id=8,start_utc=4300,end_utc=4500)]
        self.m.get_epg_events.side_effect=epg
        await self.c.program_recording(90,start,5,True,7,end)
        self.m.create_recording_timer.assert_called_once_with(self.c.tv.host,90,1,start,5,self.c.guide.stations,7)

    async def test_record_wider_window_rejects_changed_identity_or_time(self):
        start,end = self._record_setup("on")
        self.m.get_epg_events.return_value=[Mock(event_id=8,start_utc=4000,end_utc=4300),
                                            Mock(event_id=7,start_utc=4001,end_utc=4300),
                                            Mock(event_id=7,start_utc=4000,end_utc=4301)]
        with self.assertRaisesRegex(RuntimeError,"Programmdaten haben sich geändert"):
            await self.c.program_recording(90,start,5,True,7,end)
        self.m.create_recording_timer.assert_not_called()

    async def test_record_already_on_preserves_power(self):
        start,end = self._record_setup("on")
        result = await self.c.program_recording(90,start,5,True,7,end)
        self.m.wake.assert_not_called()
        self.c.tv.key.assert_not_called()
        self.assertEqual(result["power_result"],"unchanged")

    async def test_record_off_requires_permission(self):
        start,end = self._record_setup("off")
        with self.assertRaisesRegex(RuntimeError,"Standby"):
            await self.c.program_recording(90,start,5,False,7,end)
        self.m.wake.assert_not_called()
        self.m.create_recording_timer.assert_not_called()

    async def test_record_changed_epg_does_not_create(self):
        start,end = self._record_setup("off")
        self.m.get_epg_events.return_value = []
        with self.assertRaisesRegex(RuntimeError,"Programmdaten haben sich geändert"):
            await self.c.program_recording(90,start,5,True,7,end)
        self.m.create_recording_timer.assert_not_called()
        self.c.tv.key.assert_called_once_with("off")

    async def test_record_imminent_recording_prevents_standby(self):
        start,end = self._record_setup("off")
        self.m.get_timers.return_value=[Mock(start=1100,end=1500)]
        result=await self.c.program_recording(90,start,5,True,7,end)
        self.c.tv.key.assert_not_called()
        self.assertEqual(result["power_result"],"kept_on")

    async def test_record_other_control_prevents_standby(self):
        start,end = self._record_setup("off")
        def changed(*args):
            self.c._control_revision += 1
            return {"created":True,"timer":{"timer_id":42}}
        self.m.create_recording_timer.side_effect=changed
        result=await self.c.program_recording(90,start,5,True,7,end)
        self.c.tv.key.assert_not_called()
        self.assertEqual(result["power_result"],"kept_on")

    def _watch_setup(self, phase, active):
        self.c.phase=phase
        self.c.data=self.m.Status({},active,0) if phase=="on" else self.m.Status({},None,None)
        self.c.guide.stations={90:("Das Erste",1,"TV","TV"),61:("ZDF",2,"TV","TV")}
        self.c.async_refresh=AsyncMock()
        self.m.tune_station=Mock()
        self.m.get_station_id=Mock(return_value=90)
        self.c.async_update_listeners=Mock()

    async def test_watch_existing_tv(self):
        self._watch_setup("on",0)
        self.assertEqual(await self.c.watch_station(90,True),{"station_id":90,"station_name":"Das Erste"})
        self.m.wake.assert_not_called()
        self.c.tv.select.assert_not_called()
        self.m.tune_station.assert_called_once_with(self.c.tv.host,90)
        self.m.get_station_id.assert_called_once_with(self.c.tv.host)
        self.assertEqual(self.c.programme.station_id,90)
        self.c.async_update_listeners.assert_called_once()

    async def test_watch_wake_then_source_then_tune(self):
        self._watch_setup("off",None)
        seen=[]
        async def confirmed(predicate,revision,seconds):
            if seconds==90:
                self.m.wake.assert_called_once()
                self.m.tune_station.assert_not_called()
                self.c.transition("on")
                self.c.data=self.m.Status({},16,0)
                self.c.started=None
            else:
                self.c.tv.select.assert_called_once_with(0)
                self.m.tune_station.assert_not_called()
                self.c.data=self.m.Status({},0,0)
            self.assertTrue(predicate())
            seen.append(seconds)
        self.c._wait_watch_status=AsyncMock(side_effect=confirmed)
        result=await self.c.watch_station(90,True)
        self.assertEqual(seen,[90,20])
        self.assertEqual(result["station_id"],90)
        self.m.tune_station.assert_called_once_with(self.c.tv.host,90)
        self.c.tv.key.assert_not_called()

    async def test_watch_off_without_permission_stays_off(self):
        self._watch_setup("off",None)
        with self.assertRaisesRegex(RuntimeError,"Standby"):
            await self.c.watch_station(90,False)
        self.m.wake.assert_not_called()
        self.m.tune_station.assert_not_called()

    async def test_watch_cancelled_by_other_control(self):
        self._watch_setup("off",None)
        async def new_control(*args):
            self.c._control_revision+=1
        self.c._wait_watch_status=AsyncMock(side_effect=new_control)
        with self.assertRaisesRegex(RuntimeError,"abgebrochen"):
            await self.c.watch_station(90,True)
        self.m.tune_station.assert_not_called()
        self.c.tv.key.assert_not_called()

    async def test_watch_rejects_unknown_station(self):
        self._watch_setup("on",0)
        with self.assertRaisesRegex(RuntimeError,"Sender nicht"):
            await self.c.watch_station(1234,True)
        self.m.tune_station.assert_not_called()

    async def test_cancelled_watch_during_wake_preserves_real_pending_boot(self):
        self._watch_setup("off", None)
        entered, release = asyncio.Event(), asyncio.Event()

        async def execute(fn, *args):
            if fn == self.m.wake:
                entered.set()
                await release.wait()
            return fn(*args)

        self.c.hass.async_add_executor_job = AsyncMock(side_effect=execute)
        action = asyncio.create_task(self.c.watch_station(90, True))
        await asyncio.wait_for(entered.wait(), 1)
        action.cancel()
        await asyncio.sleep(0)
        self.assertTrue(self.c.watch_lock.locked())
        self.assertTrue(self.c.lock.locked())
        self.assertFalse(action.done())
        release.set()
        with self.assertRaises(asyncio.CancelledError):
            await action
        self.assertFalse(self.c.watch_lock.locked())
        self.assertFalse(self.c.lock.locked())
        self.assertEqual(self.c.phase, "turning_on")
        self.assertIsNotNone(self.c.started)
        self.m.wake.assert_called_once()
        self.m.tune_station.assert_not_called()
        self.c.tv.key.assert_not_called()
        await self.tick(20)
        self.assertIsNone(self.c.started)
        self.assertEqual(self.c.phase, "on")

    async def test_cancelled_watch_does_not_cancel_shared_guide(self):
        self._watch_setup("on", 0)
        self.c.guide.stations = {}
        gate = asyncio.Event()
        guide = asyncio.create_task(gate.wait())
        self.c._guide_task = guide
        action = asyncio.create_task(self.c.watch_station(90, True))
        await asyncio.sleep(0)
        self.assertTrue(self.c.watch_lock.locked())
        action.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await action
        self.assertFalse(self.c.watch_lock.locked())
        self.assertFalse(guide.done())
        gate.set()
        await guide

    async def test_cancelled_record_write_waits_for_worker_without_power_cleanup(self):
        start, end = self._record_setup("off")
        entered, release = asyncio.Event(), asyncio.Event()
        self.c.schedule_cache.next_timer_poll = 9999

        async def execute(fn, *args):
            if fn == self.m.create_recording_timer:
                entered.set()
                await release.wait()
            return fn(*args)

        self.c.hass.async_add_executor_job = AsyncMock(side_effect=execute)
        action = asyncio.create_task(self.c.program_recording(90, start, 5, True, 7, end))
        await asyncio.wait_for(entered.wait(), 1)
        action.cancel()
        await asyncio.sleep(0)
        action.cancel()
        await asyncio.sleep(0)
        self.assertTrue(self.c.record_lock.locked())
        self.assertTrue(self.c.timer_lock.locked())
        self.assertFalse(action.done())
        with self.assertRaisesRegex(RuntimeError, "andere TV-Aktion"):
            await self.c.watch_station(90, True)
        release.set()
        with self.assertRaises(asyncio.CancelledError):
            await action
        self.m.create_recording_timer.assert_called_once()
        for lock in (self.c.record_lock, self.c.timer_lock, self.c.epg_lock, self.c.lock):
            self.assertFalse(lock.locked())
        self.assertEqual(self.c.schedule_cache.next_timer_poll, 0)
        self.c.tv.key.assert_not_called()
        self.assertEqual(self.c.phase, "on")

    async def test_cancelled_manual_refresh_before_start_releases_busy(self):
        cache = self._manual_cache("on")
        cache.watched, cache.manual_busy, cache.refreshing, cache.next_refresh = [90], False, False, 0
        self.c._entry.async_create_background_task.side_effect = (
            lambda hass, coro, name: asyncio.create_task(coro))
        self.c._schedule_epg_refresh()
        automatic = self.c._auto_epg_task
        self.assertIsNotNone(automatic)
        with self.assertRaisesRegex(RuntimeError, "already running"):
            self.c.start_manual_epg_refresh(False)
        automatic.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await automatic
        self.c.start_manual_epg_refresh(False)
        manual = self.c._manual_epg_task
        self.assertIsNot(manual, automatic)
        self.c._schedule_epg_refresh()
        self.assertIs(self.c._auto_epg_task, automatic)
        manual.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await manual
        await asyncio.sleep(0)
        self.assertFalse(cache.manual_busy)
        self.assertEqual(cache.manual_status, "error")
        self.assertIsNone(self.c._manual_epg_task)
        # Another manual refresh can start normally, rather than staying busy.
        self.c.start_manual_epg_refresh(False)
        await self.c._manual_epg_task
        await asyncio.sleep(0)
        self.assertFalse(cache.manual_busy)
        self.assertEqual(cache.manual_status, "complete")
        self.m.wake.assert_not_called()

    async def test_cancelled_manual_after_wake_does_not_send_new_power_command(self):
        cache = self._manual_cache("off")
        cache.watched = [90]
        self.c._wait_epg_phase = AsyncMock(side_effect=self._wait_simulated)
        entered = asyncio.Event()

        async def refresh(coordinator):
            entered.set()
            await asyncio.Event().wait()

        cache.refresh = AsyncMock(side_effect=refresh)
        action = asyncio.create_task(self.c._manual_epg_refresh(True))
        await asyncio.wait_for(entered.wait(), 1)
        action.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await action
        self.assertFalse(cache.manual_busy)
        self.assertEqual(cache.manual_status, "error")
        self.assertEqual(self.c.phase, "on")
        self.c.tv.key.assert_not_called()

    async def test_cancelled_manual_during_standby_cleanup_releases_busy(self):
        cache = self._manual_cache("off")
        cache.watched = [90]
        self.c._wait_epg_phase = AsyncMock(side_effect=self._wait_simulated)
        entered = asyncio.Event()

        async def standby(*args):
            entered.set()
            await asyncio.Event().wait()

        self.c._standby_for_epg = AsyncMock(side_effect=standby)
        action = asyncio.create_task(self.c._manual_epg_refresh(True))
        await asyncio.wait_for(entered.wait(), 1)
        action.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await action
        self.assertFalse(cache.manual_busy)
        self.assertEqual(cache.manual_status, "error")
        self.assertIsNotNone(cache.manual_message)

    async def test_unexpected_manual_error_preserves_message_and_skips_standby(self):
        cache = self._manual_cache("off")
        cache.watched, cache.manual_busy, cache.refreshing = [90], False, False
        self.c._wait_epg_phase = AsyncMock(side_effect=self._wait_simulated)
        self.c._entry.async_create_background_task.side_effect = (
            lambda hass, coro, name: asyncio.create_task(coro))
        cache.refresh = AsyncMock(side_effect=TypeError("unerwarteter Testfehler"))
        self.c.start_manual_epg_refresh(True)
        with self.assertRaisesRegex(TypeError, "unerwarteter Testfehler"):
            await self.c._manual_epg_task
        await asyncio.sleep(0)
        self.assertFalse(cache.manual_busy)
        self.assertEqual(cache.manual_status, "error")
        self.assertEqual(cache.manual_message, "unerwarteter Testfehler")
        self.assertIsNone(self.c._manual_epg_task)
        self.assertEqual(self.c.phase, "on")
        self.c.tv.key.assert_not_called()

    async def test_manual_task_submission_failure_releases_busy(self):
        cache = self._manual_cache("on")
        cache.manual_busy, cache.refreshing = False, False
        self.c._entry.async_create_background_task.side_effect = RuntimeError("unloading")
        with self.assertRaisesRegex(RuntimeError, "unloading"):
            self.c.start_manual_epg_refresh(False)
        self.assertFalse(cache.manual_busy)
        self.assertEqual(cache.manual_status, "error")
        self.assertIsNone(self.c._manual_epg_task)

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
