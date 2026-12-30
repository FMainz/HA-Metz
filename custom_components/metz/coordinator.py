"""Coordinate television state, controls and EPG updates."""
from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import timedelta
from functools import partial
import logging
from time import monotonic, time
from typing import TYPE_CHECKING, Literal, TypedDict, TypeVar, cast

from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import DOMAIN
# Status und Fernbedienung nutzen RCRService über SOAP, Sonderfunktionen mecari über TCP.
from .client import Client, MetzError, Status
from .mecari import execute, get_station_id, get_timers, tune_station, get_epg_events
from .guide import (
    Guide, Programme, TimerCreateResult, create_recording_timer, read_timers, _timer_start,
)
from .schedule_cache import ScheduleCache, station_catalog
from .power import PowerPhase, Shutdown, ping
from .wol import wake
from .screen import ScreenToggle
from .services import update_choices

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant

_CommandArg = TypeVar("_CommandArg")
_CommandResult = TypeVar("_CommandResult")
PowerResult = Literal["standby", "kept_on", "unchanged"]

_LOGGER = logging.getLogger(__name__)
_EPG_VALIDATION_PADDING = 3600


class StationSelection(TypedDict):
    station_id: int
    station_name: str


class RecordingResult(TimerCreateResult):
    power_result: PowerResult


class Coordinator(DataUpdateCoordinator[Status]):
    """Own state transitions and serialized or background operations for one TV."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry[Coordinator]) -> None:
        super().__init__(hass, _LOGGER, name=DOMAIN,
                         config_entry=entry, update_interval=timedelta(seconds=15))
        self.tv = Client(entry.data["host"])
        self._entry = entry
        self.epg_lock = asyncio.Lock()
        self.timer_lock = asyncio.Lock()
        self.watch_lock = asyncio.Lock()
        self.record_lock = asyncio.Lock()
        self.guide = Guide(self.tv.host)
        self.programme: Programme | None = None
        self._guide_task: asyncio.Task[None] | None = None
        self.schedule_cache: ScheduleCache | None = None
        self._auto_epg_task: asyncio.Task[None] | None = None
        self._manual_epg_task: asyncio.Task[None] | None = None
        self._control_revision = 0
        self._generation = 0
        self.lock = asyncio.Lock()
        self.screen = ScreenToggle()
        self.muted: bool | None = None

        self.mac: str | None = entry.data.get("mac")
        self.phase: PowerPhase = "unknown"
        self.card_unlocked = False
        self.shutdown: Shutdown | None = None
        self.started: float | None = None  # monotonic Wake-on-LAN start
        self.failures = 0

    def transition(self, phase: PowerPhase) -> None:
        if phase == "on" and self.phase != "on" and self.schedule_cache:
            self.schedule_cache.next_refresh = 0
            self.schedule_cache.next_timer_poll = 0
        if phase in ("off", "turning_off", "turning_on") and phase != self.phase:
            self.screen.reset()
            self.muted = None
        if phase != "on":
            self.card_unlocked = False
            self._clear_programme()
        self.phase = phase
        # Poll every 15 seconds in normal operation and every second during transitions.
        self.update_interval = timedelta(seconds=1 if phase.startswith("turning") else 15)

    async def _await_tv_write(
        self, method: Callable[..., _CommandResult], *args: object
    ) -> _CommandResult:
        """Finish an already submitted write before releasing its caller's lock.

        Canceling the awaiting coroutine cannot undo a blocking executor job.
        Do not issue another write or release the serialization lock while the
        first write may still be in progress. Never repeat the TV command.
        """
        job = asyncio.ensure_future(self.hass.async_add_executor_job(method, *args))
        try:
            return await asyncio.shield(job)
        except asyncio.CancelledError:
            while not job.done():
                try:
                    await asyncio.shield(job)
                except asyncio.CancelledError:
                    # Even repeated cancellation cannot undo the network write.
                    continue
                except Exception:
                    break
            if not job.cancelled() and (error := job.exception()) is not None:
                _LOGGER.debug("Canceled TV action finished with an error: %s", error)
            raise

    def _note_wake(self) -> None:
        self.started = monotonic()
        self.transition("turning_on")

    async def _wake(self) -> None:
        try:
            await self._await_tv_write(wake, self.mac)
        except asyncio.CancelledError:
            # The packet may already have reached the TV. Keep polling its
            # physical transition until status or the existing timeout confirms.
            self._note_wake()
            raise
        self._note_wake()

    async def turn_on(self) -> None:
        self._control_revision += 1
        if not self.mac:
            raise HomeAssistantError("Wake-on-LAN requires a configured MAC address")
        async with self.lock:
            if self.shutdown:
                # The Topas ignores WoL during shutdown. Queue one wake request until standby.
                self.shutdown.pending = True
                return
            if self.started is not None or self.phase == "on":
                return
            try:
                await self._wake()
            except OSError as exc:
                raise HomeAssistantError(str(exc)) from exc
            self.async_set_updated_data(Status({}, None, None))

    @property
    def tuner_active(self) -> bool:
        return self.phase == "on" and self.data is not None and self.data.active == 0

    async def select_channel(self, digits: str) -> None:
        self._control_revision += 1
        if not (1 <= len(digits) <= 4 and digits.isascii() and digits.isdecimal()
                and int(digits) > 0):
            raise HomeAssistantError("Enter a channel number from 1 to 9999")
        async with self.lock:
            if not self.tuner_active:
                raise HomeAssistantError("Select Metz-TV first")
            try:
                for index, digit in enumerate(digits):
                    if index:
                        await asyncio.sleep(0.3)
                    await self._await_tv_write(self.tv.key, digit)
            except MetzError as exc:
                raise HomeAssistantError(str(exc)) from exc

    async def special(self, number: int) -> None:
        await self.command(partial(execute, self.tv.host), number)

    async def mute(self, target: bool | None = None) -> None:
        """Share the last inferred state across the player, remote and button."""
        self._control_revision += 1
        async with self.lock:
            if target is not None and target == self.muted:
                return
            # The mute key toggles sound. The TV does not report its mute state,
            # so assume sound is on until the first successful toggle.
            if self.muted is None and target is False:
                return
            try:
                await self._await_tv_write(self.tv.key, "mute")
            except asyncio.CancelledError:
                # The TV does not report mute; after a possibly delivered key,
                # the previous inferred state is no longer reliable.
                self.muted = None
                self.async_update_listeners()
                raise
            except MetzError as exc:
                raise HomeAssistantError(str(exc)) from exc
            self.muted = not self.muted
            self.async_update_listeners()

    async def command(
        self, method: Callable[[_CommandArg], _CommandResult], value: _CommandArg
    ) -> _CommandResult | None:
        self._control_revision += 1
        if method == self.tv.key and value == "mute":
            return await self.mute()
        async with self.lock:
            try:
                result = await self._await_tv_write(method, value)
            except asyncio.CancelledError:
                if method == self.tv.key and value in ("off", "power"):
                    self._note_shutdown()
                raise
            except (MetzError, OSError) as exc:
                raise HomeAssistantError(str(exc)) from exc
            if method == self.tv.key and value in ("off", "power"):
                self._note_shutdown()
            return result

    def _note_shutdown(self) -> None:
        self.started = None
        self.failures = 0
        self.shutdown = Shutdown(monotonic())
        # An acknowledged key can open the CEC chooser while the TV stays on.
        if self.phase == "on" and self.data is not None:
            self.update_interval = timedelta(seconds=1)
            self.async_set_updated_data(self.data)
        else:
            self.transition("turning_off")
            self.async_set_updated_data(Status({}, None, None))

    def _clear_programme(self) -> None:
        self._generation += 1
        self.programme = None

    async def _read_programme(self, generation: int) -> None:
        # No SOAP lock while the optional TCP service is busy or unavailable.
        previous = self.guide.stations
        if self.tuner_active:
            result = await self.hass.async_add_executor_job(self.guide.read)
        else:
            await self.hass.async_add_executor_job(self.guide.refresh_stations)
            result = None
        if previous != self.guide.stations and self.hass.data.get(DOMAIN, {}).get(self._entry.entry_id) is self:
            update_choices(self.hass)
        if generation == self._generation and self.tuner_active and result != self.programme:
            self.programme = result
            self.async_update_listeners()

    def _epg_task_active(self) -> bool:
        return any(task is not None and not task.done()
                   for task in (self._auto_epg_task, self._manual_epg_task))

    def _schedule_epg_refresh(self) -> None:
        cache = self.schedule_cache
        if (cache and cache.watched and self.phase == "on" and not self.shutdown
                and not self.record_lock.locked()
                and not cache.manual_busy and not cache.refreshing
                and asyncio.get_running_loop().time() >= cache.next_refresh
                and not self._epg_task_active()):
            self._auto_epg_task = self._entry.async_create_background_task(
                self.hass, cache.refresh(self), "Metz cached EPG")

    def _check_watch_intent(self, revision: int) -> None:
        if revision != self._control_revision:
            raise HomeAssistantError("Senderwahl durch eine andere TV-Bedienung abgebrochen.")

    async def _wait_watch_status(
        self, predicate: Callable[[], bool], revision: int, seconds: float
    ) -> None:
        deadline = asyncio.get_running_loop().time() + seconds
        while asyncio.get_running_loop().time() < deadline:
            self._check_watch_intent(revision)
            if predicate():
                return
            await asyncio.sleep(2)
            await self.async_refresh()
        raise HomeAssistantError("Fernseher oder gewünschte Quelle hat nicht rechtzeitig geantwortet.")

    async def watch_station(self, station_id: int, wake_if_off: bool) -> StationSelection:
        """Switch to live TV using confirmed states, not fixed startup delays."""
        if type(station_id) is not int or not 1 <= station_id <= 65535:
            raise HomeAssistantError("Ungültige Sender-ID.")
        if self.watch_lock.locked():
            raise HomeAssistantError("Senderwahl läuft bereits.")
        if self.record_lock.locked():
            raise HomeAssistantError("Eine andere TV-Aktion läuft bereits.")
        async with self.watch_lock:
            self._control_revision += 1
            revision = self._control_revision
            # The explicit watch action also prevents an in-progress EPG
            # refresh from returning the TV to standby.
            await self.async_refresh()
            self._check_watch_intent(revision)
            known = station_catalog(self.guide.stations)
            if not self.guide.stations and self.schedule_cache:
                known = self.schedule_cache.catalog
            if known and not any(row["station_id"] == station_id for row in known):
                raise HomeAssistantError("Sender nicht in der TV-Senderliste gefunden.")
            if self.phase == "off":
                if not wake_if_off:
                    raise HomeAssistantError("Der Fernseher ist im Standby. Bitte Einschalten bestätigen.")
                if not await self._wake_for_epg(revision):
                    raise HomeAssistantError("TV-Zustand hat sich geändert. Bitte erneut versuchen.")
                await self._wait_watch_status(lambda:self.phase == "on" and not self.shutdown,
                                              revision, 90)
            elif self.phase != "on" or self.shutdown:
                raise HomeAssistantError("TV-Zustand wird noch ermittelt. Bitte warten.")
            self._check_watch_intent(revision)
            if not self.guide.stations:
                if self._guide_task and not self._guide_task.done():
                    await asyncio.shield(self._guide_task)
                if not self.guide.stations:
                    self.guide.reload_at = 0
                    await self.hass.async_add_executor_job(self.guide.refresh_stations)
            self._check_watch_intent(revision)
            station = self.guide.stations.get(station_id)
            if not station or station[3] != "TV":
                raise HomeAssistantError("Sender nicht in der TV-Senderliste gefunden.")
            if not self.tuner_active:
                async with self.lock:
                    self._check_watch_intent(revision)
                    if self.phase != "on" or self.shutdown:
                        raise HomeAssistantError("TV nicht mehr erreichbar.")
                    await self._await_tv_write(self.tv.select, 0)
                await self.async_refresh()
                await self._wait_watch_status(lambda: self.tuner_active and not self.shutdown,
                                              revision, 20)
            async with self.lock:
                self._check_watch_intent(revision)
                if not self.tuner_active or self.shutdown:
                    raise HomeAssistantError("TV-Eingang nicht bestätigt.")
                await self._await_tv_write(tune_station, self.tv.host, station_id)
            deadline = asyncio.get_running_loop().time() + 15
            while asyncio.get_running_loop().time() < deadline:
                self._check_watch_intent(revision)
                if self.phase != "on" or self.shutdown:
                    raise HomeAssistantError("Fernseher nicht mehr erreichbar.")
                try:
                    actual = await self.hass.async_add_executor_job(get_station_id, self.tv.host)
                except (MetzError, OSError):
                    actual = None
                self._check_watch_intent(revision)
                if actual == station_id:
                    # Publish the verified main-picture station immediately.
                    # Discard any old guide worker still reading the previous
                    # station; the next poll fills the new now/next details.
                    if self.tuner_active and (not self.programme or self.programme.station_id != actual):
                        self._clear_programme()
                        self.programme = Programme(actual, station[0], station[1], station[2], None)
                        self.async_update_listeners()
                    return {"station_id": actual, "station_name": station[0]}
                await asyncio.sleep(2)
            raise HomeAssistantError("Senderwechsel wurde vom Fernseher nicht bestätigt.")

    async def program_recording(
        self, station_id: int, start: str, duration_minutes: int, wake_if_off: bool,
        expected_event_id: int | None = None, expected_end: str | None = None,
    ) -> RecordingResult:
        """Program and verify a timer, optionally restoring an owned wake."""
        begin = _timer_start(start)
        if not (type(station_id) is int and 1 <= station_id <= 65535
                and type(duration_minutes) is int and 1 <= duration_minutes <= 65535
                and time() < begin <= 0xFFFFFFFF - duration_minutes * 60):
            raise HomeAssistantError("Ungültiger oder bereits begonnener Aufnahmetimer.")
        if (expected_event_id is None) != (expected_end is None):
            raise HomeAssistantError("EPG-ID und Ende gemeinsam angeben.")
        end = _timer_start(expected_end) if expected_end is not None else None
        if end is not None and not (begin < end <= begin + duration_minutes * 60 < end + 60):
            raise HomeAssistantError("Ungültiges EPG-Zeitfenster.")
        if (self.record_lock.locked() or self.watch_lock.locked()
                or (self.schedule_cache and self.schedule_cache.manual_busy)):
            raise HomeAssistantError("Eine andere TV-Aktion läuft bereits.")
        async with self.record_lock:
            self._control_revision += 1
            revision = self._control_revision
            woke = False
            station_before: int | None = None
            result: TimerCreateResult | None = None
            problem: str | None = None
            cancelled = False
            try:
                await self.async_refresh()
                if self._control_revision != revision:
                    raise HomeAssistantError("TV-Bedienung hat sich geändert.")
                if self.phase == "off":
                    if not wake_if_off:
                        raise HomeAssistantError("Fernseher ist im Standby. Bitte Einschalten bestätigen.")
                    woke = await self._wake_for_epg(revision)
                    if not woke:
                        raise HomeAssistantError("TV-Zustand hat sich geändert.")
                    if not await self._wait_epg_phase("on", 90):
                        raise HomeAssistantError("Fernseher antwortet nach Einschalten nicht.")
                    if self.tuner_active:
                        try:
                            station_before = await self.hass.async_add_executor_job(get_station_id, self.tv.host)
                        except (MetzError, OSError):
                            pass
                elif self.phase != "on" or self.shutdown:
                    raise HomeAssistantError("TV-Zustand wird noch ermittelt. Bitte warten.")
                if self._control_revision != revision:
                    raise HomeAssistantError("TV-Bedienung hat sich geändert.")
                if not self.guide.stations:
                    if self._guide_task and not self._guide_task.done():
                        await asyncio.shield(self._guide_task)
                    if not self.guide.stations:
                        self.guide.reload_at = 0
                        await self.hass.async_add_executor_job(self.guide.refresh_stations)
                station = self.guide.stations.get(station_id)
                if not station or station[3] != "TV":
                    raise HomeAssistantError("Sender nicht in der TV-Senderliste gefunden.")
                # Validate the selected programme against the TV's current EPG.
                # This also permits safely using older cached data while off.
                if expected_event_id is not None:
                    # Topas 65TY91 / V2.33A returned no matching programme for
                    # a narrow 20–30-minute query, even with freshly read EPG.
                    # A wider read returns the event; keep the exact identity
                    # and timestamps below, never broaden the actual timer.
                    window_start = max(0, begin - _EPG_VALIDATION_PADDING)
                    window_end = min(0xFFFFFFFF, end + _EPG_VALIDATION_PADDING)
                    async with self.epg_lock:
                        events = await self.hass.async_add_executor_job(
                            get_epg_events, self.tv.host, station_id, window_start, window_end)
                    if not any(event.event_id == expected_event_id and
                               event.start_utc == begin and event.end_utc == end
                               for event in events):
                        _LOGGER.debug("Recording EPG mismatch: station=%s expected=(%s,%s,%s), "
                                      "window=(%s,%s), returned=%s", station_id, expected_event_id,
                                      begin, end, window_start, window_end,
                                      [(event.event_id, event.start_utc, event.end_utc) for event in events[:10]])
                        raise HomeAssistantError("Programmdaten haben sich geändert. Bitte aktualisieren.")
                async with self.timer_lock:
                    if (self._control_revision != revision or self.phase != "on" or self.shutdown):
                        raise HomeAssistantError("TV-Bedienung hat sich geändert.")
                    result = await self._await_tv_write(
                        create_recording_timer, self.tv.host, station_id, station[1], start, duration_minutes,
                        self.guide.stations, expected_event_id)
                    if self.schedule_cache and "timers" in result:
                        await self.schedule_cache.replace_timers(result["timers"])
            except asyncio.CancelledError:
                cancelled = True
                # A timer write may have completed even though its caller was
                # canceled. Re-read the authoritative list on the next poll.
                if self.schedule_cache is not None:
                    self.schedule_cache.next_timer_poll = 0
                raise
            except (HomeAssistantError, MetzError, OSError, ValueError) as exc:
                problem = str(exc)
            finally:
                restored = False
                # Do not send a new power command during cancellation/unload.
                if woke and not cancelled:
                    if self.phase == "off":
                        restored = True
                    elif self.phase == "on":
                        try:
                            if await self._standby_for_epg(revision, station_before):
                                restored = await self._wait_epg_phase("off", 75)
                        except (HomeAssistantError, MetzError, OSError, ValueError):
                            pass
                power_result: PowerResult = "standby" if restored else "kept_on" if woke else "unchanged"
            if problem is not None:
                if power_result == "kept_on":
                    problem += " · TV nicht automatisch ausgeschaltet; Zustand prüfen."
                raise HomeAssistantError(problem)
            # A successful path always has a verified result; failures raise above.
            return {**cast(TimerCreateResult, result), "power_result": power_result}

    async def refresh_cached_timers(self) -> None:
        cache = self.schedule_cache
        if (not cache or self.phase != "on" or self.shutdown
                or self.timer_lock.locked() or self.record_lock.locked()
                or monotonic() < cache.next_timer_poll):
            return
        async with self.timer_lock:
            if self.phase != "on" or self.shutdown:
                return
            cache.next_timer_poll = monotonic() + 30
            try:
                result = await self.hass.async_add_executor_job(read_timers, self.tv.host, self.guide.stations)
                await cache.replace_timers(result["timers"])
            except (MetzError, OSError, ValueError):
                # Retain confirmed timers when TV is unreachable, never wake
                # solely to paint the EPG card.
                pass

    def require_schedule_cache(self) -> ScheduleCache:
        """Require an initialized EPG cache before starting any EPG cache action."""
        cache = self.schedule_cache
        if cache is None:
            raise HomeAssistantError("EPG-Speicher ist noch nicht verfügbar.")
        return cache

    def start_manual_epg_refresh(self, wake_if_off: bool) -> None:
        cache = self.require_schedule_cache()
        if (self.record_lock.locked() or self.watch_lock.locked()
                or cache.manual_busy or cache.refreshing or self._epg_task_active()):
            raise HomeAssistantError("EPG refresh is already running")
        cache.manual_busy = True
        cache.manual_status = "checking"
        cache.manual_initial_power = None
        cache.manual_keep_on = False
        cache.manual_message = "Checking the TV state"
        coro = self._manual_epg_refresh(wake_if_off)
        try:
            task = self._entry.async_create_background_task(
                self.hass, coro, "Metz manual EPG refresh")
        except Exception:
            coro.close()
            self._manual_epg_failed(cache, "EPG-Aktualisierung konnte nicht gestartet werden.")
            raise
        self._manual_epg_task = task
        task.add_done_callback(partial(self._manual_epg_done, cache))

    @staticmethod
    def _manual_epg_failed(cache: ScheduleCache, message: str) -> None:
        cache.manual_busy = False
        cache.manual_status = "error"
        cache.manual_message = message

    def _manual_epg_done(self, cache: ScheduleCache, task: asyncio.Task[None]) -> None:
        # Handles cancellation before the coroutine has even entered its try.
        # A late callback must never modify the state of a newer refresh.
        if self._manual_epg_task is not task:
            return
        self._manual_epg_task = None
        if task.cancelled():
            if cache.manual_busy or cache.manual_status != "error":
                self._manual_epg_failed(cache, "EPG-Aktualisierung abgebrochen; TV-Zustand prüfen.")
        else:
            error = task.exception()
            # Preserve a specific failure already reported by the coroutine.
            if cache.manual_busy or (error is not None and cache.manual_status != "error"):
                self._manual_epg_failed(cache, "EPG-Aktualisierung nicht abgeschlossen.")

    def keep_epg_tv_on(self) -> None:
        if (self.schedule_cache and self.schedule_cache.manual_busy
                and self.schedule_cache.manual_status != "returning"):
            self._control_revision += 1
            self.schedule_cache.manual_message = "TV will be left on"
            self.schedule_cache.manual_keep_on = True

    async def _wait_epg_phase(self, phase: PowerPhase, seconds: float) -> bool:
        deadline = asyncio.get_running_loop().time() + seconds
        while asyncio.get_running_loop().time() < deadline:
            if self.phase == phase and self.shutdown is None:
                return True
            await asyncio.sleep(2)
            await self.async_refresh()
        return False

    async def _wake_for_epg(self, revision: int) -> bool:
        async with self.lock:
            if self._control_revision != revision or self.phase != "off" or self.shutdown:
                return False
            if not self.mac:
                raise HomeAssistantError("Wake-on-LAN requires a configured MAC address")
            await self._wake()
            self.async_set_updated_data(Status({}, None, None))
            return True

    async def _standby_for_epg(self, revision: int, station: int | None) -> bool:
        # The SOAP endpoint also reports on during the TV's own EPG-standby.
        # Only a refresh that actually sent WoL from an observed off state
        # can ever reach here. Never navigate an HDMI/CEC shutdown dialog.
        async with self.timer_lock:
            async with self.lock:
                if self._control_revision != revision or self.phase != "on" or self.shutdown or station is None:
                    return False
                status = await self.hass.async_add_executor_job(self.tv.status)
                if not status.is_on or status.active != 0:
                    return False
                current = await self.hass.async_add_executor_job(get_station_id, self.tv.host)
                if current != station:
                    return False
                timers = await self.hass.async_add_executor_job(get_timers, self.tv.host)
                now = time()
                # Do not risk disturbing ongoing or imminent recordings,
                # including a possible configured recording lead-in.
                if any(t.end > now and t.start <= now + 1800 for t in timers):
                    return False
                if self._control_revision != revision or self.phase != "on" or self.shutdown:
                    return False
                try:
                    await self._await_tv_write(self.tv.key, "off")
                except asyncio.CancelledError:
                    # The standby command may already have been delivered.
                    # Let polling determine the actual power state.
                    self._note_shutdown()
                    raise
                self._note_shutdown()
                return True

    async def _manual_epg_refresh(self, wake_if_off: bool) -> None:
        cache = self.require_schedule_cache()
        woke = False
        station: int | None = None
        revision = self._control_revision
        problem: str | None = None
        interrupted = False
        try:
            # Always obtain a fresh status even if the dashboard was off/on
            # when clicked. The natural EPG standby can answer this as on.
            await self.async_refresh()
            cache.manual_initial_power = self.phase
            if self.phase == "off":
                if not wake_if_off:
                    raise HomeAssistantError("TV is off; waking was not requested")
                cache.manual_status = "waking"
                cache.manual_message = "Waking TV for EPG"
                woke = await self._wake_for_epg(revision)
                if not woke:
                    raise HomeAssistantError("TV state or user intent changed; no wake sent")
                if not await self._wait_epg_phase("on", 90):
                    raise HomeAssistantError("TV did not become reachable after Wake-on-LAN")
                if self.tuner_active:
                    try:
                        station = await self.hass.async_add_executor_job(get_station_id, self.tv.host)
                    except (MetzError, OSError):
                        pass  # No reliable station comparison -> no automatic standby.
            elif self.phase != "on" or self.shutdown:
                raise HomeAssistantError("TV power state is not stable; no automatic power action")
            cache.manual_status = "refreshing"
            cache.manual_message = "Reading EPG data"
            # First-use refresh is actionable even when no stations have
            # been selected and the TV has just been woken.
            if not cache.watched:
                if not self.guide.stations:
                    if self._guide_task and not self._guide_task.done():
                        await asyncio.shield(self._guide_task)
                    if not self.guide.stations and self.phase == "on":
                        self.guide.reload_at = 0
                        await self.hass.async_add_executor_job(self.guide.refresh_stations)
                if self.phase != "on":
                    raise HomeAssistantError("TV became unavailable before the station list was loaded")
                stations = sorted(station_catalog(self.guide.stations),
                                  key=lambda row: (row["channel_number"] is None,
                                                   row["channel_number"] or 65536,
                                                   row["station_id"]))
                if not stations:
                    raise HomeAssistantError("No TV stations received; try again when the TV is ready")
                if not cache.watched:  # A user may have selected stations meanwhile.
                    await cache.configure([row["station_id"] for row in stations[:6]],
                                          cache.days, self.guide.stations)
            await cache.refresh(self)
        except asyncio.CancelledError:
            interrupted = True
            raise
        except (HomeAssistantError, MetzError, OSError, ValueError) as exc:
            problem = str(exc)
        except Exception as exc:
            # Unexpected errors are not successful refreshes. Do not send a
            # cleanup power command when the state may be inconsistent.
            problem = str(exc) or "EPG-Aktualisierung nicht abgeschlossen."
            interrupted = True
            raise
        finally:
            restored = False
            try:
                # Restore an owned wake after ordinary failures, but not
                # after cancellation or an unexpected error.
                if woke and not interrupted:
                    if self.phase == "off":
                        restored = True
                    elif self.phase == "on":
                        cache.manual_status = "standby"
                        try:
                            if await self._standby_for_epg(revision, station):
                                cache.manual_status = "returning"
                                restored = await self._wait_epg_phase("off", 75)
                        except (HomeAssistantError, MetzError, OSError, ValueError) as exc:
                            problem = problem or str(exc)
                    if not restored and not cache.manual_keep_on:
                        problem = (problem + ". " if problem else "") + "TV not automatically returned to standby; check its state"
            except asyncio.CancelledError:
                interrupted = True
                raise
            except Exception as exc:
                problem = str(exc) or "EPG-Aktualisierung nicht abgeschlossen."
                raise
            finally:
                # Even cancellation during standby restoration must release the
                # UI busy flag. The done callback also covers pre-start cancel.
                cache.manual_busy = False
                if interrupted:
                    self._manual_epg_failed(
                        cache, problem or "EPG-Aktualisierung abgebrochen; TV-Zustand prüfen.")
                else:
                    cache.manual_status = "error" if problem else "kept_on" if woke and cache.manual_keep_on and not restored else "complete"
                    cache.manual_message = problem or (
                        "TV intentionally left on" if cache.manual_status == "kept_on" else
                        "EPG refresh ended; TV returned to standby" if woke else
                        "EPG refresh ended; TV power state unchanged")

    async def _async_update_data(self) -> Status:
        status = await self._poll_status()
        if self.phase == "on" and status.active != 0:
            self._clear_programme()
        if self.phase == "on" and not self.shutdown and (status.active == 0 or monotonic() >= self.guide.reload_at) and (self._guide_task is None or self._guide_task.done()):
            self._guide_task = self._entry.async_create_background_task(
                self.hass, self._read_programme(self._generation), "Metz programme guide"
            )
        self._schedule_epg_refresh()
        return status

    async def _poll_status(self) -> Status:
        async with self.lock:
            empty = Status({}, None, None)
            if self.shutdown:
                check = self.shutdown
                if self.phase == "on":
                    # Keep navigation available until the TV stops reporting power on.
                    try:
                        status = await self.hass.async_add_executor_job(self.tv.status)
                    except MetzError as exc:
                        if not isinstance(exc.__cause__, OSError):
                            raise UpdateFailed(str(exc)) from exc
                        self.failures += 1
                        if self.failures == 1:
                            return self.data if self.data is not None else empty
                    else:
                        self.failures = 0
                        if status.is_on:
                            if ((self.data is not None and status.active != self.data.active)
                                    or monotonic() - check.started >= 15):
                                self.shutdown = None
                                self.transition("on")
                            return status
                    self.failures = 0
                    check.started = monotonic()
                    self.transition("turning_off")
                reachable = await ping(self.tv.host)
                now = monotonic()
                if check.ready(now, reachable):
                    # Without a usable ping command, check SOAP after the 30-second fallback delay.
                    if reachable is None:
                        try:
                            status = await self.hass.async_add_executor_job(self.tv.status)
                        except MetzError as exc:
                            if not isinstance(exc.__cause__, OSError):
                                raise UpdateFailed(str(exc)) from exc
                        else:
                            self.shutdown = None
                            self.transition("on" if status.is_on else "unknown")
                            return status
                    self.shutdown = None
                    self.transition("off")
                    if check.pending:
                        try:
                            await self._wake()
                        except OSError as exc:
                            raise UpdateFailed(str(exc)) from exc
                    return empty
                # If shutdown remains unconfirmed after 60 seconds, discard the queued wake request.
                if now - check.started < 60:
                    return empty
                self.shutdown = None
                self.transition("unknown")
                if check.pending:
                    _LOGGER.warning(
                        "Shutdown timed out, skipping pending Wake-on-LAN"
                    )
            # Wait 20 seconds after WoL before polling SOAP. The Topas took about 28 seconds to reply.
            if self.started is not None and monotonic() - self.started < 20:
                return empty
            try:
                status = await self.hass.async_add_executor_job(self.tv.status)
            except MetzError as exc:
                if self.started is not None:
                    # The 60-second deadline is checked after each failed SOAP call, so a call can overrun it.
                    if monotonic() - self.started < 60:
                        return empty
                    self.started = None
                    self.transition("unknown")
                    raise UpdateFailed("Wake-on-LAN timed out") from exc
                if not isinstance(exc.__cause__, OSError):
                    self.transition("unknown")
                    raise UpdateFailed(str(exc)) from exc
                # Infer standby after three connection failures since the last successful poll.
                # A network outage can look identical to standby.
                self.failures += 1
                if self.phase != "off":
                    self.transition("off" if self.failures >= 3 else "unknown")
                return empty
            self.started = None
            self.failures = 0
            self.transition("on" if status.is_on else "unknown")
            return status
