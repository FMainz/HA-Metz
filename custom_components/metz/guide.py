"""Read-only main-picture metadata. One worker and cache per TV."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import logging
from time import monotonic, time
from typing import Literal, TypedDict

from . import mecari
from .client import MetzError
from .stations import parse

_LOGGER = logging.getLogger(__name__)
_READ_ERRORS = (MetzError, OSError, ValueError)


@dataclass(frozen=True)
class Programme:
    station_id: int
    name: str | None
    slot: int | None
    listing: str | None
    epg: mecari.NowNext | None

    def attributes(self):
        attrs = dict(station_id=self.station_id, station_name=self.name,
                     channel_number=self.slot, station_list=self.listing)
        if info := self.epg:
            attrs.update(programme_minutes=info.minutes, next_title=info.next_title,
                         next_minutes=info.next_minutes)
            if info.start_utc:
                attrs["programme_start"] = datetime.fromtimestamp(
                    info.start_utc, timezone.utc
                ).isoformat()
                if info.minutes:
                    attrs["next_start_estimated"] = datetime.fromtimestamp(
                        info.start_utc + 60 * info.minutes, timezone.utc
                    ).isoformat()
        return {key: value for key, value in attrs.items() if value is not None}


class TimerData(TypedDict):
    """Timer response as returned by the Home Assistant actions."""

    timer_id: int
    event_id: int
    channel_number: int
    title: str
    short: str
    start: str
    end: str
    window_state: Literal["scheduled", "in_window", "elapsed"]


class TimerListResult(TypedDict):
    count: int
    timers: list[TimerData]


class TimerCreateResult(TypedDict):
    created: bool
    timer: TimerData
    timers: list[TimerData]


# Name, first-list channel number, list name and kind (TV or Radio).
StationInfo = tuple[str, int | None, str | None, str]


class Guide:
    def __init__(self, host: str) -> None:
        self.host = host
        self.stations: dict[int, StationInfo] = {}
        self.reload_at = 0
        self.epg_at = 0
        self.last_id: int | None = None
        self.epg: mecari.NowNext | None = None

    def _reload(self, now: float) -> None:
        try:
            rows = parse(mecari.get_station_list(self.host))
        except _READ_ERRORS as exc:
            _LOGGER.debug("Station list unavailable: %s", exc)
            self.reload_at = now + 300
            return
        # The main picture reports an ID, not the selected favourites list.
        # Only show a slot from the first list of each kind.
        stations = {}
        first = {}
        for kind, title, slot, uid, name in rows:
            if title == first.setdefault(kind, title):
                stations.setdefault(uid, (name, slot if 1 <= slot <= 9999 else None, title, kind))
            else:
                stations.setdefault(uid, (name, None, None, kind))
        self.stations = stations
        self.reload_at = now + 3600

    def refresh_stations(self) -> None:
        now = monotonic()
        if now >= self.reload_at:
            self._reload(now)

    def read(self) -> Programme | None:
        self.refresh_stations()
        now = monotonic()
        try:
            uid = mecari.get_station_id(self.host)
        except _READ_ERRORS as exc:
            _LOGGER.debug("Station ID unavailable: %s", exc)
            return None
        if not uid:
            return None
        name, slot, listing, kind = self.stations.get(uid, (None,) * 4)
        if kind == "Radio":
            self.last_id = None
            self.epg = None
            return Programme(uid, name, slot, listing, None)
        if uid != self.last_id or now >= self.epg_at:
            self.last_id = uid
            self.epg = None
            self.epg_at = now + 60
            try:
                info = mecari.get_now_next(self.host, uid)
            except _READ_ERRORS as exc:
                _LOGGER.debug("EPG unavailable: %s", exc)
            else:
                remaining = info.start_utc + info.minutes * 60 - time()
                if not info.start_utc or not info.minutes or remaining > 0:
                    self.epg = info
                if info.start_utc and info.minutes:
                    self.epg_at = now + max(0, min(60, remaining))
        return Programme(uid, name, slot, listing, self.epg)


def _utc(timestamp: int | float) -> str:
    return datetime.fromtimestamp(timestamp, timezone.utc).isoformat()


def read_epg(host, station_id=None, hours=None):
    """Read the main station or an explicit station, without changing inputs."""
    if station_id is None:
        station_id = mecari.get_station_id(host)
    result = {"station_id": station_id}
    if hours is None:
        info = mecari.get_now_next(host, station_id)
        details = mecari.get_epg_details(host, station_id)
        result["current"] = dict(title=info.title, minutes=info.minutes,
                                 short=details.short, long=details.long)
        result["next"] = dict(title=info.next_title, minutes=info.next_minutes,
                              short=details.next_short, long=details.next_long)
        if info.start_utc:
            result["current"]["start"] = _utc(info.start_utc)
            if info.minutes:
                result["next"]["start_estimated"] = _utc(info.start_utc + info.minutes * 60)
        return result

    start = int(time())
    end = start + hours * 3600
    events = mecari.get_epg_events(host, station_id, start, end)
    result["events"] = [
        dict(event_id=e.event_id, title=e.title, short=e.short, long=e.long,
             start=_utc(e.start_utc), end=_utc(e.end_utc))
        for e in events
    ]
    return result


def _timer_data(timer: mecari.TimerEntry, now: float) -> TimerData:
    state: Literal["scheduled", "in_window", "elapsed"]
    if now < timer.start:
        state = "scheduled"
    elif now < timer.end:
        state = "in_window"
    else:
        state = "elapsed"
    return TimerData(timer_id=timer.timer_id, event_id=timer.event_id,
                channel_number=timer.program, title=timer.title, short=timer.short,
                start=_utc(timer.start), end=_utc(timer.end), window_state=state)


def read_timers(host: str) -> TimerListResult:
    """Report the scheduled interval, never infer recorder activity."""
    timers = mecari.get_timers(host)
    now = time()
    return {"count": len(timers), "timers": [_timer_data(timer, now) for timer in timers]}


def _timer_start(value: str) -> int:
    """Require an ISO timestamp with an explicit UTC offset."""
    if not isinstance(value, str):
        raise ValueError("Start must be an ISO timestamp with UTC offset")
    try:
        start = datetime.fromisoformat(value)
        if start.tzinfo is None or start.microsecond:
            raise ValueError
        return int(start.timestamp())
    except (ValueError, OverflowError, OSError) as exc:
        raise ValueError("Start must be an ISO timestamp with UTC offset and whole seconds") from exc


def create_recording_timer(host: str, station_id: int, channel_number: int | None,
                           start: str, duration_minutes: int) -> TimerCreateResult:
    """Create one future timer, then re-read the TV's own timer list."""
    start_epoch = _timer_start(start)
    if not (type(station_id) is int and 1 <= station_id <= 65535
            and type(duration_minutes) is int and 1 <= duration_minutes <= 65535
            and time() < start_epoch <= 0xFFFFFFFF - duration_minutes * 60):
        raise ValueError("A valid TV station, future start and positive duration are required")
    end = start_epoch + duration_minutes * 60
    before = mecari.get_timers(host)
    # The timer list reports programme numbers, not unique station IDs.
    # An unlisted station can still be recorded, but if the same time window
    # already exists and its station cannot be compared, do not risk a duplicate.
    same_window = [t for t in before if t.start == start_epoch and t.end == end]
    if channel_number is None:
        if same_window:
            raise ValueError("Bereits ein Timer für diesen Zeitraum vorhanden. "
                             "Die Programmnummer des Senders ist unbekannt; "
                             "bitte die Timerliste prüfen.")
    else:
        match = next((t for t in same_window if t.program == channel_number), None)
        if match:
            return {"created": False, "timer": _timer_data(match, time()),
                    "timers": [_timer_data(t, time()) for t in before]}
    if start_epoch <= time():
        raise ValueError("The start time has already passed")
    try:
        timer_id = mecari.create_timer(host, station_id, start_epoch, duration_minutes)
    except _READ_ERRORS as exc:
        raise MetzError(f"Timer creation not confirmed: {exc}. Read the timer list before retrying.") from exc
    if any(t.timer_id == timer_id for t in before):
        raise MetzError(f"Timer ID {timer_id} already existed; creation not confirmed. Read the timer list.")
    try:
        after = mecari.get_timers(host)
    except _READ_ERRORS as exc:
        raise MetzError(f"TV returned timer ID {timer_id}, but verification failed: {exc}. "
                        "Read the timer list before retrying.") from exc
    match = next((t for t in after if t.timer_id == timer_id), None)
    if not match:
        raise MetzError(f"Timer ID {timer_id} is not yet in the list. Read the timer list before retrying.")
    return {"created": True, "timer": _timer_data(match, time()),
            "timers": [_timer_data(t, time()) for t in after]}


def delete_recording_timer(host, timer_id):
    """Delete an explicitly identified future timer, never a running one."""
    if not (type(timer_id) is int and 1 <= timer_id <= 0xFFFFFFFF):
        raise ValueError("Invalid timer ID")
    before = mecari.get_timers(host)
    target = next((t for t in before if t.timer_id == timer_id), None)
    if not target:
        raise ValueError("Timer not found; read the current timer list")
    if target.start <= time():
        raise ValueError("Only future timers can be deleted by this action")
    try:
        mecari.delete_timer(host, timer_id)
    except _READ_ERRORS as exc:
        raise MetzError(f"Deletion not confirmed: {exc}. Read the timer list before retrying.") from exc
    try:
        after = mecari.get_timers(host)
    except _READ_ERRORS as exc:
        raise MetzError(f"TV acknowledged deletion of timer {timer_id}, but verification failed: {exc}. "
                        "Read the timer list before retrying.") from exc
    if any(t.timer_id == timer_id for t in after):
        raise MetzError(f"Timer ID {timer_id} is still in the list. Read the timer list before retrying.")
    return {"deleted": True, "timer_id": timer_id}
