"""Simulated TV and HA storage: no packets are sent."""
import asyncio
from copy import deepcopy
import unittest
from unittest.mock import AsyncMock, Mock, patch

from test_power import load_module


class ScheduleCacheTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.m = load_module()
        self.cache_module = self.m.ScheduleCache.__init__.__globals__
        self.store = Mock(async_load=AsyncMock(return_value=None), async_save=AsyncMock())
        self.cache = self.m.ScheduleCache(self.store)
        self.stations = {90: ("Erste", 1, "TV", "TV"), 61: ("ZDF", 2, "TV", "TV"),
                         289: ("Radio", 1, "Radio", "Radio")}
        self.c = Mock(phase="on", shutdown=None, epg_lock=asyncio.Lock())
        self.c.guide.stations = self.stations
        self.c.hass.async_add_executor_job = AsyncMock(side_effect=lambda fn,*args:fn(*args))
        self.now = 1800000000
        self.clock = patch.dict(self.cache_module, {"time": lambda: self.now})
        self.clock.start()
        self.addCleanup(self.clock.stop)

    def test_native_three_day_window(self):
        api = Mock()
        api.get_epg_events.return_value = [self.m.mecari.EpgEvent(
            7, self.now + 86400, self.now + 90000, 0, bytes(8), "Test", "Kurz", "Lang")]
        with patch.dict(self.cache_module, {"mecari": api}):
            events = self.cache_module["read_schedule"]("tv", 90, self.now, 3)
        api.get_epg_events.assert_called_once_with("tv", 90, self.now, self.now + 3*86400)
        self.assertEqual(events[0]["event_id"], 7)
        self.assertEqual(events[0]["end_epoch"], self.now + 90000)

    async def test_persistent_days_and_offline(self):
        await self.cache.load()
        await self.cache.configure([90, 61], 3, self.stations)
        self.c.phase = "off"
        await self.cache.refresh(self.c)
        self.c.hass.async_add_executor_job.assert_not_awaited()
        self.c.phase = "on"
        rows = [{"event_id": 7, "start": "2027-01-16T08:00:00+00:00",
                 "end": "2027-01-16T09:00:00+00:00", "start_epoch":self.now+86400,
                 "end_epoch":self.now+90000, "title":"Test"}]
        read = Mock(return_value=rows)
        with patch.dict(self.cache_module, {"read_schedule": read}):
            await self.cache.refresh(self.c)
        self.assertEqual(read.call_count, 2)
        self.assertEqual(read.call_args.args[-1], 3)
        data = self.cache.snapshot(self.stations)
        self.assertEqual(data["station_ids"], [90,61])
        self.assertFalse(data["stations"][0]["stale"])
        self.assertEqual(data["stations"][0]["events"][0]["title"], "Test")
        saved = deepcopy(self.store.async_save.await_args.args[0])
        self.store.async_load.return_value = saved
        restored = self.m.ScheduleCache(self.store)
        await restored.load()
        self.c.phase = "off"
        self.now += 86400
        data = restored.snapshot({})
        self.assertEqual(data["stations"][0]["events"][0]["title"], "Test")
        self.assertEqual([row["station_id"] for row in data["catalog"]], [90,61])
        self.assertTrue(data["stations"][0]["stale"])
        self.now += 3601
        self.assertTrue(restored.snapshot({})["stations"][0]["expired"])

    async def test_recent_programmes_survive_refresh_and_expire(self):
        await self.cache.configure([90], 3, self.stations)
        def row(uid, start, end):
            return {"event_id": uid, "start_epoch": start, "end_epoch": end,
                    "start": self.cache_module["_utc"](start),
                    "end": self.cache_module["_utc"](end), "title": str(uid)}
        old = row(1, self.now-1800, self.now-300)
        expired = row(2, self.now-3600, self.now-1800)
        overlap = row(3, self.now-600, self.now-120)
        current = row(4, self.now-240, self.now+600)
        self.cache.rows["90"] = {"events": [expired, old, overlap]}
        with patch.dict(self.cache_module, {"read_schedule": Mock(return_value=[current])}):
            await self.cache.refresh(self.c)
        snapshot = self.cache.snapshot(self.stations)["stations"][0]
        self.assertEqual([ev["event_id"] for ev in snapshot["events"]], [1, 4])
        self.assertEqual(snapshot["available_until"], current["end"])
        self.assertFalse(snapshot["expired"])
        self.now += 601
        snapshot = self.cache.snapshot({})["stations"][0]
        self.assertTrue(snapshot["expired"])
        self.assertIsNone(snapshot["available_until"])
        self.assertEqual([ev["event_id"] for ev in snapshot["events"]], [1, 4])
        self.now += 1800
        self.assertEqual(self.cache.snapshot({})["stations"][0]["events"], [])

    async def test_large_selection_and_progress(self):
        stations = {uid: (f"TV {uid}", uid-99, "TV", "TV") for uid in range(100,120)}
        ids = list(stations)
        self.c.guide.stations = stations
        await self.cache.configure(ids, 3, stations)
        self.store.async_save.reset_mock()
        seen = []
        def read(host, uid, start, days):
            progress = self.cache.snapshot(stations)
            seen.append((uid, progress["refresh_done"], progress["refresh_total"]))
            return [{"event_id": 1, "start_epoch": start,
                     "end_epoch": start+1800, "title": f"Programm {uid}",
                     "start": self.cache_module["_utc"](start),
                     "end": self.cache_module["_utc"](start+1800)}]
        with patch.dict(self.cache_module, {"read_schedule": read}):
            await self.cache.refresh(self.c)
        self.assertEqual(seen, [(uid, i, 20) for i, uid in enumerate(ids)])
        self.assertEqual(self.cache.snapshot(stations)["refresh_done"], 20)
        self.assertEqual(len(self.cache.snapshot(stations)["stations"]), 20)
        self.assertEqual(self.store.async_save.await_count, 3)
        self.store.async_load.return_value = deepcopy(self.store.async_save.await_args.args[0])
        restored = self.m.ScheduleCache(self.store)
        await restored.load()
        self.assertEqual(restored.watched, ids)
        self.assertEqual(len(restored.snapshot({})["stations"]), 20)

    async def test_confirmed_timer_list_persistent_offline(self):
        timer = {"timer_id": 42, "event_id": 7, "channel_number": 1,
                 "start": self.cache_module["_utc"](self.now+600),
                 "end": self.cache_module["_utc"](self.now+1800),
                 "title": "Test", "window_state": "scheduled",
                 "station_id": 90, "station_name": "Das Erste HD"}
        self.assertIsNone(self.cache.snapshot({})["timers"])
        await self.cache.replace_timers([timer])
        self.assertEqual(self.cache.snapshot({})["timers"][0]["timer_id"], 42)
        self.store.async_load.return_value = deepcopy(self.store.async_save.await_args.args[0])
        restored = self.m.ScheduleCache(self.store)
        await restored.load()
        restored_timer = restored.snapshot({})["timers"][0]
        self.assertEqual(restored_timer["timer_id"], 42)
        self.assertEqual((restored_timer["station_id"], restored_timer["station_name"]),(90,"Das Erste HD"))
        self.now += 1801
        self.assertEqual(restored.snapshot({})["timers"], [])
        await restored.forget_timer(42)
        self.assertEqual(restored.timers, [])
        await restored.replace_timers([])
        self.assertEqual(restored.snapshot({})["timers"], [])

    async def test_corrupted_persisted_cache_keeps_valid_rows_and_recovers(self):
        utc = self.cache_module["_utc"]

        def event(uid, start, end):
            return {"event_id": uid, "title": f"Event {uid}",
                    "start_epoch": start, "end_epoch": end,
                    "start": utc(start), "end": utc(end)}

        recent = event(1, self.now-1200, self.now-300)
        future = event(2, self.now+600, self.now+1800)
        # ISO strings can be restored unambiguously from native epochs.
        future["end"] = ["broken"]
        good_timer = {"timer_id": 42, "event_id": 2, "channel_number": 1,
                      "start": utc(self.now+600), "end": utc(self.now+1800)}
        self.store.async_load.return_value = {
            "watched": [90, 61, 90, False, "99", 99999],
            "days": 3,
            "catalog": [
                None, {"station_id": "bad"},
                {"station_id": 90, "station_name": "Erste", "channel_number": 1},
                {"station_id": 61, "station_name": "ZDF", "channel_number": 2},
                {"station_id": 42, "station_name": ["bad"], "channel_number": "bad"},
            ],
            "rows": {
                "90": {"station_id": "bad", "channel_number": {},
                       "sampled_at_epoch": "broken", "sampled_at": {},
                       "status": "ok",
                       "events": [recent, future, None, {},
                                  {**future, "event_id": True},
                                  {**future, "end_epoch": float("inf")},
                                  {**future, "start_epoch": future["end_epoch"]},
                                  {**future, "start_epoch": "broken"}]},
                "61": {"events": {"not": "a list"}, "sampled_at_epoch": self.now+100,
                       "status": "ok"},
            },
            "timers": [good_timer, {}, None, {**good_timer, "timer_id": True},
                       {**good_timer, "end": []},
                       {**good_timer, "start": utc(self.now+1800)}],
            "timer_sampled_at": "bad",
        }
        await self.cache.load()
        snapshot = self.cache.snapshot({})
        first, second = snapshot["stations"]
        self.assertEqual(snapshot["station_ids"], [90, 61])
        self.assertEqual(first["channel_number"], 1)
        self.assertEqual(first["station_name"], "Erste")
        self.assertEqual(first["station_id"], 90)
        self.assertEqual([row["event_id"] for row in first["events"]], [1, 2])
        self.assertEqual(first["events"][1]["end"], utc(future["end_epoch"]))
        self.assertTrue(first["stale"])
        self.assertNotIn("sampled_at_epoch", first)
        self.assertEqual(second["events"], [])
        self.assertTrue(second["stale"])
        self.assertEqual([t["timer_id"] for t in snapshot["timers"]], [42])
        self.assertIsNone(snapshot["timer_sampled_at"])
        self.store.async_save.assert_not_awaited()

        # Refresh after malformed storage must succeed; recent valid entries
        # survive a successful update on the same station.
        new = event(3, self.now, self.now+3600)
        with patch.dict(self.cache_module, {"read_schedule": Mock(return_value=[new])}):
            await self.cache.refresh(self.c)
        first, second = self.cache.snapshot(self.stations)["stations"]
        self.assertEqual([row["event_id"] for row in first["events"]], [1, 3])
        self.assertEqual([row["event_id"] for row in second["events"]], [3])
        self.assertFalse(first["stale"])
        self.assertFalse(second["stale"])

    async def test_corrupted_timer_list_is_unknown_not_confirmed_empty(self):
        self.store.async_load.return_value = {"timers": [{"timer_id": 42}]}
        await self.cache.load()
        self.assertIsNone(self.cache.snapshot({})["timers"])
        self.store.async_load.return_value = {"timers": []}
        restored = self.m.ScheduleCache(self.store)
        await restored.load()
        self.assertEqual(restored.snapshot({})["timers"], [])

    async def test_invalid_selection(self):
        for ids,days in (([289],3),([999],3),([90],0),([90],8),([90, False],3)):
            with self.assertRaises(ValueError):
                await self.cache.configure(ids,days,self.stations)
        self.store.async_save.assert_not_awaited()

    async def test_failed_or_empty_refresh_keeps_valid_cache(self):
        await self.cache.configure([90],3,self.stations)
        rows=[{"event_id":7,"start":"2027-01-16T08:00:00+00:00",
               "end":"2027-01-16T09:00:00+00:00","end_epoch":self.now+90000,"title":"Test"}]
        read=Mock(side_effect=[rows, self.m.client.MetzError("no EPG"), []])
        with patch.dict(self.cache_module,{"read_schedule":read}):
            for expected in ("ok","unavailable","empty"):
                await self.cache.refresh(self.c)
                value=self.cache.snapshot(self.stations)["stations"][0]
                self.assertEqual(value["status"],expected)
                self.assertEqual(value["events"][0]["title"],"Test")
                self.assertEqual(value["stale"],expected!="ok")

    async def test_power_loss_stops_further_reads(self):
        await self.cache.configure([90,61],3,self.stations)
        def read(*args):
            self.c.phase = "off"
            return []
        query=Mock(side_effect=read)
        with patch.dict(self.cache_module,{"read_schedule":query}):
            await self.cache.refresh(self.c)
        query.assert_called_once()

    async def test_storage_failure_is_visible(self):
        self.store.async_save.side_effect=OSError("disk")
        await self.cache.configure([90],3,self.stations)
        self.assertTrue(self.cache.snapshot(self.stations)["storage_error"])
