"""Metz source selection and relative volume control."""
from homeassistant.components.media_player import (
    MediaPlayerState, MediaPlayerDeviceClass, MediaPlayerEntity, MediaPlayerEntityFeature as Feature,
)
from homeassistant.exceptions import ServiceValidationError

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
