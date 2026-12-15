"""Direct source selection for Metz Classic."""
from homeassistant.components.select import SelectEntity

from .sources import SourceEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([MetzInput(entry.runtime_data)])


class MetzInput(SourceEntity, SelectEntity):
    _attr_translation_key = "input_source"
    _attr_icon = "mdi:video-input-hdmi"

    def __init__(self, coordinator):
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.tv.host}_input"

    @property
    def available(self):
        return super().available and self.coordinator.phase == "on" and bool(self.labels)

    @property
    def options(self):
        return list(self.labels.values())

    @property
    def current_option(self):
        return self.selected_input

    async def async_select_option(self, option):
        await self.select_input(option)
