"""Persistent, bounded EPG cache per television; never wakes or tunes it."""
from __future__ import annotations

import asyncio
import logging
from time import time
from typing import TYPE_CHECKING, Literal

from . import mecari
from .client import MetzError
from .guide import TimerData, _utc, _timer_start
from .power import PowerPhase

if TYPE_CHECKING:
    from .coordinator import Coordinator

ManualEpgStatus = Literal[
    "checking", "waking", "refreshing", "standby", "returning",
    "error", "kept_on", "complete",
]

MAX_DAYS = 7
MAX_EVENTS = 512
REFRESH_SECONDS = 3600
RECENT_SECONDS = 1800
MAX_RECENT_EVENTS = 32
_LOGGER = logging.getLogger(__name__)


def station_catalog(stations):
    return [{"station_id": uid, "station_name": name, "channel_number": slot}
            for uid, (name, slot, _, kind) in stations.items()
            if kind == "TV" and 1 <= uid <= 65535]


def read_schedule(host, uid, start, days):
    """Use the native absolute time window; 3+ days must be verified per TV."""
    end = start + days * 86400
    events = mecari.get_epg_events(host, uid, start, end)
    rows = []
    for event in events[:MAX_EVENTS]:
        if not (event.end_utc > event.start_utc and event.end_utc > start
                and event.start_utc < end):
            continue
        rows.append(dict(event_id=event.event_id, start=_utc(event.start_utc),
                         end=_utc(event.end_utc), title=event.title[:300],
                         short=event.short[:600], long=event.long[:2000],
                         start_epoch=event.start_utc, end_epoch=event.end_utc))
    return rows


def _valid_int(value, minimum, maximum):
    """JSON booleans are not numeric protocol values."""
    return type(value) is int and minimum <= value <= maximum


def _station_metadata(row, uid):
    """Keep useful metadata, but never shadow good catalog values with bad types."""
    result = {"station_id": uid}
    if isinstance(row.get("station_name"), str):
        result["station_name"] = row["station_name"]
    if row.get("channel_number") is not None:
        if _valid_int(row["channel_number"], 1, 9999):
            result["channel_number"] = row["channel_number"]
    elif "channel_number" in row:
        result["channel_number"] = None
    return result


def _load_event(event):
    """Validate the native epoch window; regenerate its redundant UTC strings."""
    if not isinstance(event, dict):
        return None
    start, end = event.get("start_epoch"), event.get("end_epoch")
    if not (_valid_int(start, 0, 0xFFFFFFFF)
            and _valid_int(end, 0, 0xFFFFFFFF) and start < end
            and _valid_int(event.get("event_id"), 0, 65535)):
        return None
    result = {"event_id": event["event_id"], "start_epoch": start,
              "end_epoch": end, "start": _utc(start), "end": _utc(end)}
    # Text can be absent in older caches. Never coerce malformed structures.
    for key, limit in (("title", 300), ("short", 600), ("long", 2000)):
        value = event.get(key)
        result[key] = value[:limit] if isinstance(value, str) else ""
    return result


def _load_station(row, uid, now):
    result = _station_metadata(row, uid)
    raw_events = row.get("events", [])
    events = []
    if isinstance(raw_events, list):
        events = [event for raw in raw_events if (event := _load_event(raw)) is not None]
        result["events"] = events
    # If some programmes are malformed, preserve the good ones but mark the
    # row stale until a successful TV refresh has confirmed it again.
    incomplete = not isinstance(raw_events, list) or len(events) != len(raw_events)
    status = row.get("status")
    if incomplete:
        result["status"] = "unavailable"
    elif isinstance(status, str) and status in ("ok", "empty", "unavailable"):
        result["status"] = status
    sampled = row.get("sampled_at_epoch")
    if _valid_int(sampled, 0, now):
        result.update(sampled_at_epoch=sampled, sampled_at=_utc(sampled))
    try:
        last_attempt = _timer_start(row.get("last_attempt"))
    except ValueError:
        pass
    else:
        if 0 <= last_attempt <= now:
            result["last_attempt"] = _utc(last_attempt)
    return result


def _load_timer(timer):
    if not (isinstance(timer, dict)
            and _valid_int(timer.get("timer_id"), 1, 0xFFFFFFFF)
            and _valid_int(timer.get("channel_number"), 0, 65535)
            and _valid_int(timer.get("event_id"), 0, 65535)):
        return None
    try:
        start, end = _timer_start(timer.get("start")), _timer_start(timer.get("end"))
    except ValueError:
        return None
    if not 0 <= start < end <= 0xFFFFFFFF:
        return None
    result = {key: timer[key] for key in ("timer_id", "channel_number", "event_id")}
    result.update(start=_utc(start), end=_utc(end))
    for key in ("title", "short"):
        result[key] = timer[key] if isinstance(timer.get(key), str) else ""
    if isinstance(timer.get("station_name"), str) and timer["station_name"].strip():
        result["station_name"] = timer["station_name"].strip()
    if _valid_int(timer.get("station_id"), 1, 65535):
        result["station_id"] = timer["station_id"]
    return result


class ScheduleCache:
    def __init__(self, store):
        self.store = store
        self.lock = asyncio.Lock()
        self.watched = []
        self.days = 3
        self.rows = {}
        self.catalog = []
        self.timers = None
        self.timer_sampled_at = None
        self.next_timer_poll: float = 0
        self.generation = 0
        self.next_refresh: float = 0
        self.refreshing = False
        self.refresh_done = 0
        self.refresh_total = 0
        self.storage_error = False
        self.manual_busy = False
        self.manual_status: ManualEpgStatus | None = None
        self.manual_initial_power: PowerPhase | None = None
        self.manual_message: str | None = None
        self.manual_keep_on = False

    async def load(self):
        try:
            data = await self.store.async_load()
        except (OSError, ValueError):
            self.storage_error = True
            _LOGGER.exception("Unable to load Metz EPG cache")
            return
        if not isinstance(data, dict):
            return
        watched = data.get("watched")
        if isinstance(watched, list):
            self.watched = list(dict.fromkeys(uid for uid in watched
                               if type(uid) is int and 1 <= uid <= 65535))
        days = data.get("days")
        if type(days) is int and 1 <= days <= MAX_DAYS:
            self.days = days
        now = int(time())
        catalog = data.get("catalog")
        if isinstance(catalog, list):
            self.catalog = [_station_metadata(row, row["station_id"])
                            for row in catalog if isinstance(row, dict)
                            and _valid_int(row.get("station_id"), 1, 65535)]
        timers = data.get("timers")
        if isinstance(timers, list):
            valid_timers = [timer for raw in timers if (timer := _load_timer(raw)) is not None]
            # An entirely malformed nonempty list is unknown, not a confirmed
            # empty list. Preserve independently valid timers in a mixed list.
            self.timers = valid_timers if valid_timers or not timers else None
            if len(valid_timers) == len(timers):
                try:
                    sampled = _timer_start(data.get("timer_sampled_at"))
                except ValueError:
                    pass
                else:
                    if 0 <= sampled <= now:
                        self.timer_sampled_at = _utc(sampled)
        rows = data.get("rows", {})
        if isinstance(rows, dict):
            self.rows = {str(uid): _load_station(rows[str(uid)], uid, now)
                         for uid in self.watched
                         if isinstance(rows.get(str(uid)), dict)}

    async def _save(self):
        try:
            await self.store.async_save({"watched": self.watched, "days": self.days,
                                         "rows": self.rows, "catalog": self.catalog,
                                         "timers": self.timers, "timer_sampled_at": self.timer_sampled_at})
        except (OSError, ValueError):
            self.storage_error = True
            _LOGGER.exception("Unable to save Metz EPG cache")
        else:
            self.storage_error = False

    async def replace_timers(self, timers: list[TimerData]) -> None:
        """Keep the last confirmed full timer list even during standby."""
        async with self.lock:
            rows = [{k: v for k, v in timer.items() if k != "window_state"}
                    for timer in timers]
            changed = rows != self.timers
            self.timers = rows
            self.timer_sampled_at = _utc(int(time()))
            if changed:
                await self._save()

    async def forget_timer(self, timer_id: int) -> None:
        async with self.lock:
            if self.timers is not None:
                rows = [t for t in self.timers if t["timer_id"] != timer_id]
                if rows != self.timers:
                    self.timers = rows
                    await self._save()

    def visible_timers(self, now):
        if self.timers is None:
            return None
        rows = []
        for timer in self.timers:
            try:
                if _timer_start(timer["end"]) > now:
                    rows.append(timer)
            except (KeyError, ValueError):
                continue
        return rows

    async def configure(self, ids, days, stations):
        if not (type(days) is int and 1 <= days <= MAX_DAYS
                and isinstance(ids, list) and len(ids) <= 65535
                and all(type(uid) is int and 1 <= uid <= 65535 for uid in ids)):
            raise ValueError(f"Choose valid TV stations and 1–{MAX_DAYS} days")
        ids = list(dict.fromkeys(ids))
        live = station_catalog(stations)
        catalog = {row["station_id"]: row for row in (live if stations else self.catalog)}
        if any(uid not in catalog and uid not in self.watched for uid in ids):
            raise ValueError("Station not found in the TV station list")
        async with self.lock:
            self.generation += 1
            if stations:
                self.catalog = live
            self.watched = ids
            self.days = days
            self.rows = {str(uid): self.rows.get(str(uid), catalog.get(uid, {}))
                         for uid in ids}
            self.next_refresh = 0
            await self._save()

    def snapshot(self, stations):
        now = int(time())
        catalog = {row["station_id"]: row for row in (station_catalog(stations) if stations else self.catalog)}
        rows = []
        for uid in self.watched:
            saved = self.rows.get(str(uid), {})
            row = {**catalog.get(uid, {}), **saved, "station_id": uid}
            events = [event for event in row.get("events", [])
                      if event["end_epoch"] > now - RECENT_SECONDS]
            upcoming = [event for event in events if event["end_epoch"] > now]
            row["events"] = events
            row["available_until"] = (max(event["end"] for event in upcoming) if upcoming else None)
            row["expired"] = not upcoming
            row["stale"] = (not row.get("sampled_at_epoch")
                            or now - row["sampled_at_epoch"] > REFRESH_SECONDS * 2
                            or row.get("status") != "ok")
            rows.append(row)
            catalog.setdefault(uid, {k: row.get(k) for k in
                                     ("station_id", "station_name", "channel_number")})
        return {"station_ids": self.watched[:], "days": self.days,
                "catalog": list(catalog.values()), "stations": rows,
                "timers": self.visible_timers(now), "timer_sampled_at": self.timer_sampled_at,
                "refreshing": self.refreshing, "storage_error": self.storage_error,
                "refresh_done": self.refresh_done, "refresh_total": self.refresh_total,
                "manual_busy": self.manual_busy, "manual_status": self.manual_status,
                "manual_initial_power": self.manual_initial_power,
                "manual_message": self.manual_message}

    async def refresh(self, coordinator: Coordinator) -> None:
        if self.refreshing or not self.watched or coordinator.phase != "on":
            return
        self.refreshing = True
        self.refresh_done = 0
        self.refresh_total = len(self.watched)
        self.next_refresh = asyncio.get_running_loop().time() + REFRESH_SECONDS
        generation = self.generation
        dirty = 0
        try:
            for uid in self.watched[:]:
                if (coordinator.phase != "on" or coordinator.shutdown
                        or generation != self.generation):
                    break
                catalog = {row["station_id"]: row for row in station_catalog(coordinator.guide.stations)}
                if coordinator.guide.stations and uid not in catalog:
                    self.refresh_done += 1
                    continue
                now = int(time())
                try:
                    async with coordinator.epg_lock:
                        if coordinator.phase != "on" or coordinator.shutdown or generation != self.generation:
                            break
                        events = await coordinator.hass.async_add_executor_job(
                            read_schedule, coordinator.tv.host, uid, now, self.days)
                except (MetzError, OSError, ValueError) as exc:
                    _LOGGER.debug("EPG cache station %s unavailable: %s", uid, exc)
                    events = None
                async with self.lock:
                    if generation != self.generation:
                        break
                    if coordinator.guide.stations:
                        self.catalog = list(catalog.values())
                    key = str(uid)
                    row = {**self.rows.get(key, {}), **catalog.get(uid, {}),
                           "station_id": uid, "last_attempt": _utc(now)}
                    if events:
                        # Keep only a small recent slice of previously cached
                        # programmes, without fabricating a historical EPG or
                        # overlapping new (possibly corrected) schedule data.
                        recent = [old for old in row.get("events", [])
                                  if now - RECENT_SECONDS < old["end_epoch"] <= now
                                  and not any(new.get("start_epoch", 0) < old["end_epoch"]
                                              and new["end_epoch"] > old.get("start_epoch", 0)
                                              for new in events)]
                        recent = sorted(recent, key=lambda ev: ev["end_epoch"])[-MAX_RECENT_EVENTS:]
                        row.update(events=recent + events, sampled_at=_utc(now), sampled_at_epoch=now,
                                   status="ok")
                    else:
                        # Keep still-valid cached broadcasts; a failed/empty
                        # fetch must not destroy the last usable schedule.
                        row["status"] = "empty" if events == [] else "unavailable"
                    self.rows[key] = row
                    self.refresh_done += 1
                    dirty += 1
                    # A large sender selection must not rewrite the entire
                    # cache after every individual station.
                    if dirty >= 8:
                        await self._save()
                        dirty = 0
                if events is None and coordinator.phase != "on":
                    break
        finally:
            try:
                if dirty:
                    async with self.lock:
                        if generation == self.generation:
                            await self._save()
                # Start the hourly interval after a full pass. Do not
                # override a new selection's immediate refresh request.
                if generation == self.generation:
                    self.next_refresh = asyncio.get_running_loop().time() + REFRESH_SECONDS
            finally:
                self.refreshing = False
