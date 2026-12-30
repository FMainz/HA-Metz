"""Direct channel entry on the built-in tuner."""
from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.exceptions import ServiceValidationError

from .entity import MetzEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([ChannelNumber(entry.runtime_data)])


class ChannelNumber(MetzEntity, NumberEntity):
    _attr_translation_key = "channel"
    _attr_mode = NumberMode.BOX
    _attr_native_min_value = 1
    _attr_native_max_value = 9999
    _attr_native_step = 1

    @property
    def native_value(self):
        info = self.coordinator.programme
        return info.slot if self.coordinator.tuner_active and info else None

    def __init__(self, coordinator):
        super().__init__(coordinator)
        self._attr_unique_id = f"{self._attr_unique_id}_channel"

    @property
    def available(self):
        return super().available and self.coordinator.tuner_active

    async def async_set_native_value(self, value):
        if not float(value).is_integer():
            raise ServiceValidationError("Enter a whole channel number")
        await self.coordinator.select_channel(str(int(value)))
