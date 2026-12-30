"""Remote key sequences."""
import asyncio
from math import isfinite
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
        repeats = kwargs.get("num_repeats")
        repeats = 1 if repeats is None else repeats
        delay = kwargs.get("delay_secs")
        delay = 0.4 if delay is None else delay
        # Reject invalid parameters before the first key can reach the TV.
        if type(repeats) is not int or repeats < 1:
            raise ServiceValidationError("Number of repeats must be a positive integer")
        try:
            valid_delay = type(delay) in (int, float) and delay >= 0 and isfinite(delay)
        except OverflowError:
            valid_delay = False
        if not valid_delay:
            raise ServiceValidationError("Delay must be a finite nonnegative number")
        first = True
        for _ in range(repeats):
            for key in keys:
                if not first:
                    await asyncio.sleep(delay)
                await self.press(key)
                first = False
        await self.coordinator.async_request_refresh()
