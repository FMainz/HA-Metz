"""Metz Classic menu shortcuts and TV power control."""
from homeassistant.components.button import ButtonEntity

from .entity import MetzEntity
from .mecari import KNOWN


KEY_ACTIONS = (
    "mute", "ch_up", "ch_down", "vol_up", "vol_down",
    "epg", "menu", "up", "down", "left", "right", "ok", "back", "exit",
)


async def async_setup_entry(hass, entry, async_add_entities):
    actions = ["screen" if number == 22 else number for number in KNOWN if number not in (43, 44)]
    actions.extend(KEY_ACTIONS)
    actions.append("status")
    actions.append("tv_power" if entry.data.get("mac") else "off")
    async_add_entities([MetzButton(entry.runtime_data, action) for action in actions])


class MetzButton(MetzEntity, ButtonEntity):
    def __init__(self, coordinator, action):
        super().__init__(coordinator)
        self.action = action
        self._attr_unique_id = f"{coordinator.tv.host}_{action}"
        self._attr_translation_key = f"function_{action}"

    @property
    def available(self):
        if self.action == "tv_power":
            return self.coordinator.phase != "turning_on"
        return self.action == "status" or (
            super().available and self.coordinator.phase == "on"
        )

    async def async_press(self):
        if self.action == "tv_power":
            if self.coordinator.phase == "on":
                await self.async_turn_off()
            elif self.coordinator.phase != "turning_on":
                await self.coordinator.turn_on()
        elif self.action == "off":
            await self.async_turn_off()
        elif self.action == "status":
            await self.coordinator.async_request_refresh()
        elif self.action in KEY_ACTIONS:
            await self.press(self.action)
        elif self.action == "screen":
            await self.coordinator.screen.press(self.coordinator.special, self.press)
        else:
            await self.coordinator.special(self.action)
