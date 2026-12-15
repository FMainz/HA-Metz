"""Metz source selection and relative volume control."""
from homeassistant.components.media_player import (
    MediaPlayerState, MediaPlayerDeviceClass, MediaPlayerEntity, MediaPlayerEntityFeature as Feature,
)
from .sources import SourceEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([MetzPlayer(entry.runtime_data)])


class MetzPlayer(SourceEntity, MediaPlayerEntity):
    _attr_name = None
    _attr_device_class = MediaPlayerDeviceClass.TV
    _attr_supported_features = Feature.SELECT_SOURCE | Feature.VOLUME_STEP | Feature.TURN_OFF

    def __init__(self, coordinator):
        super().__init__(coordinator)
        if coordinator.mac:
            self._attr_supported_features |= Feature.TURN_ON

    @property
    def state(self):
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

    async def async_volume_up(self):
        await self.press("vol_up")

    async def async_volume_down(self):
        await self.press("vol_down")
