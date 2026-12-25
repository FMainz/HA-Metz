"""Remote key sequences."""
import asyncio
from homeassistant.components.remote import RemoteEntity
from homeassistant.exceptions import ServiceValidationError
from .client import KEYS
from .entity import MetzEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([MetzRemote(entry.runtime_data)])


class MetzRemote(MetzEntity, RemoteEntity):
    _attr_translation_key = "remote_control"
    _attr_entity_registry_enabled_default = True

    @property
    def is_on(self):
        return self.coordinator.card_unlocked

    async def async_turn_on(self, **kwargs):
        self.coordinator.card_unlocked = self.coordinator.phase == "on"
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs):
        self.coordinator.card_unlocked = False
        self.async_write_ha_state()

    # The lock applies only to dashboard buttons, never to service calls.

    async def async_send_command(self, command, **kwargs):
        keys = [command] if isinstance(command, str) else list(command)
        if kwargs.get("hold_secs", 0):
            raise ServiceValidationError("Holding keys is not supported")
        for key in keys:
            if key not in KEYS:
                raise ServiceValidationError(f"Unknown Metz key: {key}")
        first = True
        for _ in range(kwargs.get("num_repeats", 1)):
            for key in keys:
                if not first:
                    await asyncio.sleep(kwargs.get("delay_secs", 0.4))
                await self.press(key)
                first = False
        await self.coordinator.async_request_refresh()
