"""Metz Classic menu shortcuts and independent Wake-on-LAN button."""
from homeassistant.components.button import ButtonEntity

from .entity import MetzEntity
from .mecari import KNOWN


KEY_ACTIONS = ("mute", "ch_up", "ch_down", "vol_up", "vol_down")


async def async_setup_entry(hass, entry, async_add_entities):
    actions = ["screen" if number == 22 else number for number in KNOWN]
    actions.extend(KEY_ACTIONS)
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
        elif self.action in KEY_ACTIONS:
            await self.press(self.action)
        elif self.action == "screen":
            await self.coordinator.screen.press(self.coordinator.special, self.press)
        else:
            await self.coordinator.special(self.action)
