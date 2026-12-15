"""Metz Classic menu shortcuts and independent Wake-on-LAN button."""
from homeassistant.components.button import ButtonEntity

from .entity import MetzEntity
from .mecari import KNOWN, functions


KEY_ACTIONS = (
    "mute", "ch_up", "ch_down", "vol_up", "vol_down",
    "epg", "menu", "up", "down", "left", "right", "ok", "back", "exit", "off",
)


async def async_setup_entry(hass, entry, async_add_entities):
    actions = ["screen" if number == 22 else number for number in KNOWN]
    actions.extend(KEY_ACTIONS)
    actions.extend(("status", "functions"))
    if entry.data.get("mac"):
        actions.append("wake")
    async_add_entities([MetzButton(entry.runtime_data, action) for action in actions])


class MetzButton(MetzEntity, ButtonEntity):
    def __init__(self, coordinator, action):
        super().__init__(coordinator)
        self.action = action
        self._ids = None
        self._attr_unique_id = f"{coordinator.tv.host}_{action}"
        self._attr_translation_key = "wake" if action == "wake" else f"function_{action}"

    @property
    def available(self):
        return self.action in ("wake", "status") or (
            super().available and self.coordinator.phase == "on"
        )

    @property
    def extra_state_attributes(self):
        attrs = super().extra_state_attributes
        if self.action == "functions" and self._ids is not None:
            attrs["function_ids"] = self._ids
            attrs["function_count"] = len(self._ids)
            attrs["unknown_ids"] = [i for i in self._ids if i not in KNOWN]
        return attrs

    async def async_press(self):
        if self.action == "wake":
            await self.coordinator.turn_on()
        elif self.action == "status":
            await self.coordinator.async_request_refresh()
        elif self.action == "functions":
            self._ids = await self.coordinator.command(functions, self.coordinator.tv.host)
            self.async_write_ha_state()
        elif self.action in KEY_ACTIONS:
            await self.press(self.action)
        elif self.action == "screen":
            await self.coordinator.screen.press(self.coordinator.special, self.press)
        else:
            await self.coordinator.special(self.action)
