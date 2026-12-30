"""Local Metz Classic integration."""
import asyncio
from datetime import timedelta
import logging
from time import monotonic, time
from functools import partial

import voluptuous as vol
from homeassistant.core import SupportsResponse
from homeassistant.helpers.service import async_register_platform_entity_service, async_set_service_schema
from homeassistant.const import Platform
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

# Status und Fernbedienung nutzen RCRService über SOAP, Sonderfunktionen mecari über TCP.
from .client import Client, MetzError, Status
from .mecari import execute, get_station_id, get_timers, tune_station, get_epg_events
from .guide import Guide, Programme, create_recording_timer, read_timers, _timer_start
from .schedule_cache import ScheduleCache, MAX_DAYS, station_catalog
from .power import Shutdown, ping
from .wol import wake
from .screen import ScreenToggle

DOMAIN = "metz"
PLATFORMS = [Platform.MEDIA_PLAYER, Platform.REMOTE, Platform.BUTTON, Platform.SELECT, Platform.NUMBER]


def update_choices(hass):
    """The HA action description is shared by all configured TVs."""
    devices = hass.data.get(DOMAIN, {})
    all_label = "Alle TV-Sender" if hass.config.language == "de" else "All TV stations"
    options = [{"label": all_label, "value": "all"}]
    for entry_id, coordinator in devices.items():
        prefix = f"{coordinator.tv.host} · " if len(devices) > 1 else ""
        for uid, (name, slot, _, kind) in coordinator.guide.stations.items():
            if kind == "TV" and 1 <= uid <= 65535:
                label = f"{slot} · {name}" if slot else f"{name} (ID {uid})"
                options.append({"label": prefix + label, "value": f"{entry_id}:{uid}"})
    for action in ("epg_details", "epg_schedule"):
        fields = {
            # A required UI field avoids the second enable checkbox.
            # The service schema still accepts existing calls without this flag.
            "only_with_data": {"required": True, "default": False, "selector": {"boolean": {}}},
            "stations": {"selector": {"select": {
                "options": options, "multiple": True, "mode": "dropdown", "sort": False,
            }}},
            "station_id": {"selector": {"number": {"min": 1, "max": 65535, "mode": "box"}}},
        }
        if action == "epg_schedule":
            fields["hours"] = {"default": 6, "selector": {
                "number": {"min": 1, "max": 24, "mode": "box"}}}
        async_set_service_schema(hass, DOMAIN, action, {
            "target": {"entity": {"integration": DOMAIN, "domain": "media_player"}},
            "fields": fields,
        })


class Coordinator(DataUpdateCoordinator):
    def __init__(self, hass, entry):
        super().__init__(hass, logging.getLogger(__name__), name=DOMAIN,
                         config_entry=entry, update_interval=timedelta(seconds=15))
        self.tv = Client(entry.data["host"])
        self._entry = entry
        self.epg_lock = asyncio.Lock()
        self.timer_lock = asyncio.Lock()
        self.watch_lock = asyncio.Lock()
        self.record_lock = asyncio.Lock()
        self.guide = Guide(self.tv.host)
        self.programme = None
        self._guide_task = None
        self.schedule_cache = None
        self._schedule_task = None
        self._control_revision = 0
        self._generation = 0
        self.lock = asyncio.Lock()
        self.screen = ScreenToggle()
        self.muted = None

        self.mac = entry.data.get("mac")
        self.phase = "unknown"
        self.card_unlocked = False
        self.shutdown = None
        self.started = None
        self.failures = 0

    def transition(self, phase):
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

    async def _wake(self):
        await self.hass.async_add_executor_job(wake, self.mac)
        self.started = monotonic()
        self.transition("turning_on")

    async def turn_on(self):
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
    def tuner_active(self):
        return self.phase == "on" and self.data is not None and self.data.active == 0

    async def select_channel(self, digits):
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
                    await self.hass.async_add_executor_job(self.tv.key, digit)
            except MetzError as exc:
                raise HomeAssistantError(str(exc)) from exc

    async def special(self, number):
        await self.command(partial(execute, self.tv.host), number)

    async def mute(self, target=None):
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
                await self.hass.async_add_executor_job(self.tv.key, "mute")
            except MetzError as exc:
                raise HomeAssistantError(str(exc)) from exc
            self.muted = not self.muted
            self.async_update_listeners()

    async def command(self, method, value):
        self._control_revision += 1
        if method == self.tv.key and value == "mute":
            return await self.mute()
        async with self.lock:
            try:
                result = await self.hass.async_add_executor_job(method, value)
            except (MetzError, OSError) as exc:
                raise HomeAssistantError(str(exc)) from exc
            if method == self.tv.key and value in ("off", "power"):
                self._note_shutdown()
            return result

    def _note_shutdown(self):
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

    def _clear_programme(self):
        self._generation += 1
        self.programme = None

    async def _read_programme(self, generation):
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

    def _schedule_epg_refresh(self):
        cache = self.schedule_cache
        if (cache and cache.watched and self.phase == "on" and not self.shutdown
                and not self.record_lock.locked()
                and not cache.manual_busy and not cache.refreshing
                and asyncio.get_running_loop().time() >= cache.next_refresh
                and (self._schedule_task is None or self._schedule_task.done())):
            self._schedule_task = self._entry.async_create_background_task(
                self.hass, cache.refresh(self), "Metz cached EPG")

    def _check_watch_intent(self, revision):
        if revision != self._control_revision:
            raise HomeAssistantError("Senderwahl durch eine andere TV-Bedienung abgebrochen.")

    async def _wait_watch_status(self, predicate, revision, seconds):
        deadline = asyncio.get_running_loop().time() + seconds
        while asyncio.get_running_loop().time() < deadline:
            self._check_watch_intent(revision)
            if predicate():
                return
            await asyncio.sleep(2)
            await self.async_refresh()
        raise HomeAssistantError("Fernseher oder gewünschte Quelle hat nicht rechtzeitig geantwortet.")

    async def watch_station(self, station_id, wake_if_off):
        """Switch to live TV using confirmed states, not fixed startup delays."""
        if type(station_id) is not int or not 1 <= station_id <= 65535:
            raise HomeAssistantError("Ungültige Sender-ID.")
        if self.watch_lock.locked():
            raise HomeAssistantError("Senderwahl läuft bereits.")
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
                    await self._guide_task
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
                    await self.hass.async_add_executor_job(self.tv.select, 0)
                await self.async_refresh()
                await self._wait_watch_status(lambda: self.tuner_active and not self.shutdown,
                                              revision, 20)
            async with self.lock:
                self._check_watch_intent(revision)
                if not self.tuner_active or self.shutdown:
                    raise HomeAssistantError("TV-Eingang nicht bestätigt.")
                await self.hass.async_add_executor_job(tune_station, self.tv.host, station_id)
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

    async def program_recording(self, station_id, start, duration_minutes, wake_if_off,
                                expected_event_id=None, expected_end=None):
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
            station_before = None
            result = None
            problem = None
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
                        await self._guide_task
                    if not self.guide.stations:
                        self.guide.reload_at = 0
                        await self.hass.async_add_executor_job(self.guide.refresh_stations)
                station = self.guide.stations.get(station_id)
                if not station or station[3] != "TV":
                    raise HomeAssistantError("Sender nicht in der TV-Senderliste gefunden.")
                # Validate the selected programme against the TV's current EPG.
                # This also permits safely using older cached data while off.
                if expected_event_id is not None:
                    async with self.epg_lock:
                        events = await self.hass.async_add_executor_job(
                            get_epg_events, self.tv.host, station_id, begin, end)
                    if not any(event.event_id == expected_event_id and
                               event.start_utc == begin and event.end_utc == end
                               for event in events):
                        raise HomeAssistantError("Programmdaten haben sich geändert. Bitte aktualisieren.")
                async with self.timer_lock:
                    if (self._control_revision != revision or self.phase != "on" or self.shutdown):
                        raise HomeAssistantError("TV-Bedienung hat sich geändert.")
                    result = await self.hass.async_add_executor_job(
                        create_recording_timer, self.tv.host, station_id, station[1], start, duration_minutes)
                    if self.schedule_cache and "timers" in result:
                        await self.schedule_cache.replace_timers(result["timers"])
            except (HomeAssistantError, MetzError, OSError, ValueError) as exc:
                problem = str(exc)
            finally:
                restored = False
                if woke:
                    if self.phase == "off":
                        restored = True
                    elif self.phase == "on":
                        try:
                            if await self._standby_for_epg(revision, station_before):
                                restored = await self._wait_epg_phase("off", 75)
                        except (HomeAssistantError, MetzError, OSError, ValueError):
                            pass
                power_result = "standby" if restored else "kept_on" if woke else "unchanged"
            if problem is not None:
                if power_result == "kept_on":
                    problem += " · TV nicht automatisch ausgeschaltet; Zustand prüfen."
                raise HomeAssistantError(problem)
            return {**result, "power_result": power_result}

    async def refresh_cached_timers(self):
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
                result = await self.hass.async_add_executor_job(read_timers, self.tv.host)
                await cache.replace_timers(result["timers"])
            except (MetzError, OSError, ValueError):
                # Retain confirmed timers when TV is unreachable, never wake
                # solely to paint the EPG card.
                pass

    def start_manual_epg_refresh(self, wake_if_off):
        cache = self.schedule_cache
        if self.record_lock.locked() or cache.manual_busy or cache.refreshing or (self._schedule_task and not self._schedule_task.done()):
            raise HomeAssistantError("EPG refresh is already running")
        cache.manual_busy = True
        cache.manual_status = "checking"
        cache.manual_initial_power = None
        cache.manual_keep_on = False
        cache.manual_message = "Checking the TV state"
        self._schedule_task = self._entry.async_create_background_task(
            self.hass, self._manual_epg_refresh(wake_if_off), "Metz manual EPG refresh")

    def keep_epg_tv_on(self):
        if (self.schedule_cache and self.schedule_cache.manual_busy
                and self.schedule_cache.manual_status != "returning"):
            self._control_revision += 1
            self.schedule_cache.manual_message = "TV will be left on"
            self.schedule_cache.manual_keep_on = True

    async def _wait_epg_phase(self, phase, seconds):
        deadline = asyncio.get_running_loop().time() + seconds
        while asyncio.get_running_loop().time() < deadline:
            if self.phase == phase and self.shutdown is None:
                return True
            await asyncio.sleep(2)
            await self.async_refresh()
        return False

    async def _wake_for_epg(self, revision):
        async with self.lock:
            if self._control_revision != revision or self.phase != "off" or self.shutdown:
                return False
            if not self.mac:
                raise HomeAssistantError("Wake-on-LAN requires a configured MAC address")
            await self._wake()
            self.async_set_updated_data(Status({}, None, None))
            return True

    async def _standby_for_epg(self, revision, station):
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
                await self.hass.async_add_executor_job(self.tv.key, "off")
                self._note_shutdown()
                return True

    async def _manual_epg_refresh(self, wake_if_off):
        cache = self.schedule_cache
        woke = False
        station = None
        revision = self._control_revision
        problem = None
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
                        await self._guide_task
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
        except (HomeAssistantError, MetzError, OSError, ValueError) as exc:
            problem = str(exc)
        finally:
            # Even a failed EPG fetch should restore a temporarily awakened
            # television, but only when ownership and current input are safe.
            restored = False
            if woke:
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
            cache.manual_busy = False
            cache.manual_status = "error" if problem else "kept_on" if woke and cache.manual_keep_on and not restored else "complete"
            cache.manual_message = problem or (
                "TV intentionally left on" if cache.manual_status == "kept_on" else
                "EPG refresh ended; TV returned to standby" if woke else
                "EPG refresh ended; TV power state unchanged")

    async def _async_update_data(self):
        status = await self._poll_status()
        if self.phase == "on" and status.active != 0:
            self._clear_programme()
        if self.phase == "on" and not self.shutdown and (status.active == 0 or monotonic() >= self.guide.reload_at) and (self._guide_task is None or self._guide_task.done()):
            self._guide_task = self._entry.async_create_background_task(
                self.hass, self._read_programme(self._generation), "Metz programme guide"
            )
        self._schedule_epg_refresh()
        return status

    async def _poll_status(self):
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
                            return self.data
                    else:
                        self.failures = 0
                        if status.is_on:
                            if status.active != self.data.active or monotonic() - check.started >= 15:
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
                    logging.getLogger(__name__).warning(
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


def _whole_number(value):
    # Number selectors may supply integral floats. Never truncate fractions,
    # treat booleans as timer IDs, or accept a nonnumeric string.
    if type(value) is int:
        return value
    if type(value) is float and value.is_integer():
        return int(value)
    if isinstance(value, str) and value.isascii() and value.isdecimal():
        return int(value)
    raise vol.Invalid("Expected a whole number")


async def async_setup(hass, config):
    if "frontend" in hass.config.components:
        from pathlib import Path
        from homeassistant.components.frontend import add_extra_js_url
        from homeassistant.components.http import StaticPathConfig
        from homeassistant.loader import async_get_integration

        integration = await async_get_integration(hass, DOMAIN)
        for filename in ("metz-remote-card.js", "metz-epg-card.js"):
            url = f"/metz/{filename}"
            path = Path(__file__).parent / "frontend" / filename
            await hass.http.async_register_static_paths([StaticPathConfig(url, str(path), False)])
            add_extra_js_url(hass, f"{url}?v={integration.version}")

    for action in ("epg_details", "epg_schedule"):
        schema = {vol.Optional("station_id"): vol.All(vol.Coerce(int), vol.Range(min=1, max=65535))}
        schema[vol.Optional("stations")] = [str]
        schema[vol.Optional("only_with_data", default=False)] = bool
        if action == "epg_schedule":
            schema[vol.Optional("hours", default=6)] = vol.All(vol.Coerce(int), vol.Range(min=1, max=24))
        async_register_platform_entity_service(
            hass, DOMAIN, action, entity_domain="media_player",
            schema=schema, func=f"async_{action}", supports_response=SupportsResponse.ONLY,
        )
    async_register_platform_entity_service(
        hass, DOMAIN, "get_timers", entity_domain="media_player",
        schema={}, func="async_get_timers", supports_response=SupportsResponse.ONLY,
    )
    async_register_platform_entity_service(
        hass, DOMAIN, "create_timer", entity_domain="media_player",
        schema={
            vol.Required("station_id"): vol.All(_whole_number, vol.Range(min=1, max=65535)),
            vol.Required("start"): str,
            vol.Required("duration_minutes"): vol.All(_whole_number, vol.Range(min=1, max=65535)),
            vol.Optional("wake_if_off", default=False): bool,
            vol.Optional("expected_event_id"): vol.All(_whole_number, vol.Range(min=0, max=65535)),
            vol.Optional("expected_end"): str,
        },
        func="async_create_timer", supports_response=SupportsResponse.OPTIONAL,
    )
    async_register_platform_entity_service(
        hass, DOMAIN, "delete_timer", entity_domain="media_player",
        schema={vol.Required("timer_id"): vol.All(_whole_number, vol.Range(min=1, max=0xFFFFFFFF))},
        func="async_delete_timer", supports_response=SupportsResponse.OPTIONAL,
    )
    async_register_platform_entity_service(
        hass, DOMAIN, "get_epg_cache", entity_domain="media_player",
        schema={}, func="async_get_epg_cache", supports_response=SupportsResponse.ONLY,
    )
    async_register_platform_entity_service(
        hass, DOMAIN, "configure_epg_cache", entity_domain="media_player",
        schema={vol.Required("station_ids"): vol.All(
                    [vol.All(_whole_number, vol.Range(min=1, max=65535))],
                    vol.Length(max=65535)),
                vol.Optional("days", default=3): vol.All(_whole_number, vol.Range(min=1, max=MAX_DAYS))},
        func="async_configure_epg_cache", supports_response=SupportsResponse.OPTIONAL,
    )
    async_register_platform_entity_service(
        hass, DOMAIN, "refresh_epg_cache", entity_domain="media_player",
        schema={vol.Optional("wake_if_off", default=False): bool},
        func="async_refresh_epg_cache", supports_response=SupportsResponse.OPTIONAL,
    )
    async_register_platform_entity_service(
        hass, DOMAIN, "keep_epg_tv_on", entity_domain="media_player",
        schema={}, func="async_keep_epg_tv_on", supports_response=SupportsResponse.OPTIONAL,
    )
    async_register_platform_entity_service(
        hass, DOMAIN, "watch_station", entity_domain="media_player",
        schema={
            vol.Required("station_id"): vol.All(_whole_number, vol.Range(min=1, max=65535)),
            vol.Optional("wake_if_off", default=False): bool,
        },
        func="async_watch_station", supports_response=SupportsResponse.OPTIONAL,
    )
    return True


async def async_setup_entry(hass, entry):
    from homeassistant.helpers.storage import Store
    coordinator = Coordinator(hass, entry)
    coordinator.schedule_cache = ScheduleCache(Store(hass, 1, f"metz.epg.{entry.entry_id}"))
    await coordinator.schedule_cache.load()
    if entry.data.get("mac"):
        # A configured TV may be asleep when Home Assistant restarts.
        await coordinator.async_refresh()
    else:
        await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator
    update_choices(hass)
    return True


async def async_unload_entry(hass, entry):
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        hass.data[DOMAIN].pop(entry.entry_id, None)
        update_choices(hass)
    return unloaded
