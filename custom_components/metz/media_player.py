"""Metz source selection and relative volume control."""
import asyncio

from homeassistant.components.media_player import (
    MediaPlayerState, MediaPlayerDeviceClass, MediaPlayerEntity, MediaPlayerEntityFeature as Feature,
)
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError

from .client import MetzError
from .const import EPG_DEFAULT_HOURS, EPG_DEFAULT_ONLY_WITH_DATA, STATION_ID_MIN, STATION_ID_MAX
from .guide import create_recording_timer, delete_recording_timer, read_epg, read_timers

from .sources import SourceEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([MetzPlayer(entry.runtime_data)])


class MetzPlayer(SourceEntity, MediaPlayerEntity):
    _attr_name = None
    _attr_device_class = MediaPlayerDeviceClass.TV

    @property
    def _programme(self):
        return self.coordinator.programme if self.coordinator.tuner_active else None

    @property
    def media_content_type(self):
        return "channel" if self._programme else None

    @property
    def media_channel(self):
        info = self._programme
        if not info:
            return None
        if info.slot is None:
            return info.name
        return f"{info.slot} · {info.name}" if info.name else str(info.slot)

    @property
    def media_title(self):
        info = self._programme
        if not info:
            return None
        return (info.epg.title if info.epg else None) or info.name

    @property
    def extra_state_attributes(self):
        attrs = super().extra_state_attributes
        if info := self._programme:
            attrs.update(info.attributes())
        return attrs

    @property
    def supported_features(self):
        features = Feature.SELECT_SOURCE | Feature.VOLUME_STEP | Feature.VOLUME_MUTE | Feature.TURN_OFF
        if self.coordinator.mac:
            features |= Feature.TURN_ON
        if self.coordinator.tuner_active:
            features |= Feature.NEXT_TRACK | Feature.PREVIOUS_TRACK | Feature.PLAY_MEDIA
        return features

    async def _timer_action(self, action, *args):
        c = self.coordinator
        # Serialize timer reads and changes for a TV. Re-check power state
        # when acquiring the lock; a waiting action must not wake the TV.
        async with c.timer_lock:
            if c.phase != "on":
                raise ServiceValidationError(translation_domain="metz", translation_key="tv_off")
            try:
                if action is read_timers:
                    result = await self.hass.async_add_executor_job(action, c.tv.host, *args)
                else:
                    # Timer writes are irreversible once sent. Keep the timer
                    # lock until the already-submitted executor job finishes.
                    result = await c._await_tv_write(action, c.tv.host, *args)
                if c.schedule_cache is not None:
                    if "timers" in result:
                        await c.schedule_cache.replace_timers(result["timers"])
                    elif action is delete_recording_timer and result.get("deleted"):
                        await c.schedule_cache.forget_timer(result["timer_id"])
                return result
            except asyncio.CancelledError:
                if action is not read_timers and c.schedule_cache is not None:
                    c.schedule_cache.next_timer_poll = 0
                raise
            except ValueError as exc:
                raise ServiceValidationError(str(exc)) from exc
            except (MetzError, OSError) as exc:
                raise HomeAssistantError(f"Timer: {exc}") from exc

    async def async_get_timers(self):
        return await self._timer_action(read_timers, self.coordinator.guide.stations)

    async def async_create_timer(self, station_id, start, duration_minutes,
                                 wake_if_off=False, expected_event_id=None, expected_end=None):
        c = self.coordinator
        if wake_if_off or expected_event_id is not None or expected_end is not None:
            return await c.program_recording(station_id, start, duration_minutes,
                                             wake_if_off, expected_event_id, expected_end)
        if c.phase != "on":
            raise ServiceValidationError(translation_domain="metz", translation_key="tv_off")
        station = c.guide.stations.get(station_id)
        if not station or station[3] != "TV":
            raise ServiceValidationError(translation_domain="metz", translation_key="timer_station")
        return await self._timer_action(
            create_recording_timer, station_id, station[1], start, duration_minutes, c.guide.stations
        )

    async def async_delete_timer(self, timer_id):
        return await self._timer_action(delete_recording_timer, timer_id)

    async def async_watch_station(self, station_id, wake_if_off=False):
        try:
            return await self.coordinator.watch_station(station_id, wake_if_off)
        except (MetzError, OSError) as exc:
            raise HomeAssistantError(f"Senderwahl fehlgeschlagen: {exc}") from exc

    async def async_get_epg_cache(self):
        c = self.coordinator
        cache = c.require_schedule_cache()
        await c.refresh_cached_timers()
        return cache.snapshot(c.guide.stations)

    async def async_configure_epg_cache(self, station_ids, days=3):
        c = self.coordinator
        cache = c.require_schedule_cache()
        try:
            await cache.configure(station_ids, days, c.guide.stations)
        except ValueError as exc:
            raise ServiceValidationError(str(exc)) from exc
        c._schedule_epg_refresh()
        return cache.snapshot(c.guide.stations)

    async def async_refresh_epg_cache(self, wake_if_off=False):
        c = self.coordinator
        cache = c.require_schedule_cache()
        c.start_manual_epg_refresh(wake_if_off)
        return cache.snapshot(c.guide.stations)

    async def async_keep_epg_tv_on(self):
        c = self.coordinator
        cache = c.require_schedule_cache()
        c.keep_epg_tv_on()
        return cache.snapshot(c.guide.stations)

    async def async_epg_details(self, station_id=None, stations=None,
                                only_with_data=EPG_DEFAULT_ONLY_WITH_DATA):
        return await self._query_epg(station_id, None, stations, only_with_data)

    async def async_epg_schedule(self, station_id=None, hours=EPG_DEFAULT_HOURS, stations=None,
                                 only_with_data=EPG_DEFAULT_ONLY_WITH_DATA):
        return await self._query_epg(station_id, hours, stations, only_with_data)

    async def _query_epg(self, station_id, hours, stations, only_with_data):
        c = self.coordinator
        if c.phase != "on":
            raise ServiceValidationError(translation_domain="metz", translation_key="tv_off")
        if stations and station_id is not None:
            raise ServiceValidationError(translation_domain="metz", translation_key="conflict")
        if not stations and station_id is None and not c.tuner_active:
            raise ServiceValidationError(translation_domain="metz", translation_key="choose_station")
        ids = [station_id]
        if stations:
            valid = {f"{c._entry.entry_id}:{uid}": uid
                     for uid, row in c.guide.stations.items()
                     if row[3] == "TV" and STATION_ID_MIN <= uid <= STATION_ID_MAX}
            if "all" in stations:
                ids = list(valid.values())
            elif all(key in valid for key in stations):
                ids = list(dict.fromkeys(valid[key] for key in stations))
            else:
                ids = []
            if not ids:
                raise ServiceValidationError(translation_domain="metz", translation_key="no_stations")
        async with c.epg_lock:
            if len(ids) == 1 and "all" not in (stations or []):
                return await self._read_station(ids[0], hours)
            results = []
            successful = failed = empty = 0
            for uid in ids:
                if c.phase != "on":
                    break
                try:
                    data = await self._read_station(uid, hours)
                except HomeAssistantError as exc:
                    failed += 1
                    cause = exc.__cause__
                    if not only_with_data:
                        results.append(self._with_station({
                            "station_id": uid, "error": str(cause or exc),
                        }))
                    if isinstance(cause, OSError) or isinstance(
                        getattr(cause, "__cause__", None), OSError
                    ):
                        break
                    continue
                has_data = bool(data.get("events")) if hours is not None else any(
                    data[key].get(field) for key in ("current", "next")
                    for field in ("title", "short", "long")
                )
                if has_data:
                    successful += 1
                else:
                    empty += 1
                if has_data or not only_with_data:
                    results.append(data)
            return {
                "summary": {"requested": len(ids), "with_data": successful,
                            "empty": empty, "failed": failed},
                "remaining": len(ids) - successful - empty - failed,
                "stations": results,
            }

    async def _read_station(self, station_id, hours):
        try:
            data = await self.hass.async_add_executor_job(
                read_epg, self.coordinator.tv.host, station_id, hours
            )
        except (MetzError, OSError, ValueError) as exc:
            raise HomeAssistantError(str(exc)) from exc
        return self._with_station(data)

    def _with_station(self, data):
        station = self.coordinator.guide.stations.get(data["station_id"])
        if station:
            data["station_name"] = station[0]
            if station[1] is not None:
                data["channel_number"] = station[1]
        return data

    async def async_media_next_track(self):
        await self.press("ch_up")

    async def async_media_previous_track(self):
        await self.press("ch_down")

    async def async_play_media(self, media_type, media_id, **kwargs):
        if media_type != "channel":
            raise ServiceValidationError("Only channel numbers are supported")
        await self.coordinator.select_channel(str(media_id))

    @property
    def state(self):
        # The TV reports its input, but no separate live playback status.
        if self.coordinator.tuner_active:
            return MediaPlayerState.PLAYING
        return {"on": MediaPlayerState.ON, "off": MediaPlayerState.OFF}.get(
            self.coordinator.phase
        )

    @property
    def source_list(self):
        return list(self.labels.values())

    @property
    def source(self):
        return self.selected_input

    async def async_select_source(self, source):
        await self.select_input(source)

    @property
    def is_volume_muted(self):
        return self.coordinator.muted

    async def async_mute_volume(self, mute):
        await self.coordinator.mute(mute)

    async def async_volume_up(self):
        await self.press("vol_up")

    async def async_volume_down(self):
        await self.press("vol_down")
