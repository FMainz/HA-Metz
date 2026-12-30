"""Metz Classic menu shortcuts and TV power control."""
from homeassistant.components.button import ButtonEntity

from homeassistant.const import EntityCategory
from homeassistant.exceptions import ServiceValidationError

from .const import DOMAIN
from .entity import MetzEntity
from .mecari import FUNCTION_NAMES, functions


# No automatic exit: 13 → 14 replaces the dialog, while 15/16 can
# switch the source underneath it. An exit could close an unrelated menu.
# 20 opens the same manual as the help key. 37 toggles the front display.
DEFAULT_FUNCTIONS = (4, 5, 6, 9, 10, 11, 15, 16, 17, 18, 20, 28, 31, 37, 39)
OPTIONAL_FUNCTIONS = (1, 2, 3, 8, 12, 13, 14, 19, 22, 24, 25, 26, 27, 43, 44)


COLOR_KEYS = ("red", "green", "yellow", "blue")
KEY_ACTIONS = (
    *COLOR_KEYS,
    "pip", "text", "f1", "f2", "f3", "home", "portal",
    "play", "pause", "stop", "record", "rewind", "forward",
    "mute", "ch_up", "ch_down", "vol_up", "vol_down",
    "epg", "menu", "up", "down", "left", "right", "ok", "back", "exit",
)


async def async_setup_entry(hass, entry, async_add_entities):
    actions = [*DEFAULT_FUNCTIONS, *OPTIONAL_FUNCTIONS, *KEY_ACTIONS,
                "screen", "screen_on", "status", "functions", "off"]
    optional = {*OPTIONAL_FUNCTIONS, "screen_on", "functions"}
    if entry.data.get("mac"):
        actions.extend(("tv_power", "wake"))
        optional.update(("off", "wake"))
    async_add_entities([
        MetzButton(entry.runtime_data, action, enabled=action not in optional)
        for action in actions
    ])


class MetzButton(MetzEntity, ButtonEntity):
    def __init__(self, coordinator, action, *, enabled=True):
        super().__init__(coordinator)
        self.action = action
        self._attr_entity_registry_enabled_default = enabled
        self._ids = None
        if action == "functions":
            self._attr_entity_category = EntityCategory.DIAGNOSTIC
        self._attr_unique_id = f"{self._attr_unique_id}_{action}"
        self._attr_translation_key = f"function_{action}"

    @property
    def extra_state_attributes(self):
        attrs = super().extra_state_attributes
        if self._ids is not None:
            attrs.update(function_ids=self._ids, function_count=len(self._ids),
                         unknown_ids=[i for i in self._ids if i not in FUNCTION_NAMES])
        return attrs

    @property
    def icon(self):
        if self.action == "mute":
            return "mdi:volume-off" if self.coordinator.muted else "mdi:volume-high"
        return super().icon

    @property
    def available(self):
        if self.action in ("tv_power", "wake"):
            return bool(self.coordinator.mac) and self.coordinator.phase != "turning_on"
        return self.action == "status" or (
            super().available and self.coordinator.phase == "on"
        )

    async def async_press(self):
        # A stale entity may still be called after its MAC was removed.
        if self.action in ("tv_power", "wake") and not self.coordinator.mac:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="wake_requires_mac")
        if self.action == "tv_power":
            # For off or unknown states, turn_on sends a Wake-on-LAN packet.
            # During shutdown it queues the request. Ignore presses during startup.
            if self.coordinator.phase == "on":
                await self.async_turn_off()
            elif self.coordinator.phase != "turning_on":
                await self.coordinator.turn_on()
        elif self.action == "wake":
            await self.coordinator.turn_on()
        elif self.action == "functions":
            self._ids = await self.coordinator.command(functions, self.coordinator.tv.host)
            self.async_write_ha_state()
        elif self.action == "off":
            await self.async_turn_off()
        elif self.action == "status":
            await self.coordinator.async_request_refresh()
        elif self.action in KEY_ACTIONS:
            await self.press(self.action)
        elif self.action in ("screen", "screen_on", 22):
            restore = {"screen_on": True, 22: False}.get(self.action)
            await self.coordinator.screen.press(self.coordinator.special, self.press, restore=restore)
        else:
            await self.coordinator.special(self.action)
