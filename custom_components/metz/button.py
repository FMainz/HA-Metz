"""Metz Classic menu shortcuts and independent Wake-on-LAN button."""
from homeassistant.components.button import ButtonEntity

from .entity import MetzEntity
from .mecari import KNOWN


async def async_setup_entry(hass, entry, async_add_entities):
    actions = [*KNOWN, "exit"]
    if entry.data.get("mac"):
        actions.append("wake")
    async_add_entities([MetzButton(entry.runtime_data, action) for action in actions])


class MetzButton(MetzEntity, ButtonEntity):
    def __init__(self, coordinator, action):
        super().__init__(coordinator)
        self.action = action
        self._attr_unique_id = f"{coordinator.tv.host}_{action}"
        self._attr_translation_key = "wake" if action == "wake" else f"function_{action}"

    @property
    def available(self):
        return self.action == "wake" or (
            super().available and self.coordinator.phase == "on"
        )

    async def async_press(self):
        if self.action == "wake":
            await self.coordinator.turn_on()
        elif self.action == "exit":
            await self.press("exit")
        else:
            await self.coordinator.special(self.action)
