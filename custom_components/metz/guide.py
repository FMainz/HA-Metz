"""Read-only main-picture metadata. One worker and cache per TV."""
from dataclasses import dataclass
from datetime import datetime, timezone
import logging
from time import monotonic, time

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


class Guide:
    def __init__(self, host):
        self.host = host
        self.stations = {}
        self.reload_at = 0
        self.epg_at = 0
        self.last_id = None
        self.epg = None

    def _reload(self, now):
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

    def refresh_stations(self):
        now = monotonic()
        if now >= self.reload_at:
            self._reload(now)

    def read(self):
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


def _utc(timestamp):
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


def read_timers(host):
    """Report the scheduled interval, never infer recorder activity."""
    timers = mecari.get_timers(host)
    now = time()
    entries = []
    for timer in timers:
        if now < timer.start:
            state = "scheduled"
        elif now < timer.end:
            state = "in_window"
        else:
            state = "elapsed"
        entries.append(dict(
            timer_id=timer.timer_id, event_id=timer.event_id,
            channel_number=timer.program, title=timer.title, short=timer.short,
            start=_utc(timer.start), end=_utc(timer.end), window_state=state,
        ))
    return {"count": len(entries), "timers": entries}
