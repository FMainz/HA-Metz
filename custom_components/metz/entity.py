"""Common device information."""
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from .const import DOMAIN


class MetzEntity(CoordinatorEntity):
    _attr_has_entity_name = True

    def __init__(self, coordinator):
        super().__init__(coordinator)
        host = coordinator.tv.host
        identity = coordinator._entry.data.get("identity", host)
        self._attr_unique_id = identity
        self._attr_device_info = {
            "identifiers": {(DOMAIN, identity)}, "manufacturer": "Metz",
            "name": f"Metz Classic {host}",
        }

    @property
    def extra_state_attributes(self):
        data = self.coordinator.data
        # Keep the raw SOAP PowerState (0 means on for the Topas 65TY91) separate
        # from power_phase (on, off, unknown, turning_on or turning_off). The remote state
        # represents the dashboard button lock independently of TV power.
        return {"power_state_raw": data.power if data else None,
                "power_phase": self.coordinator.phase}

    async def async_turn_on(self, **kwargs):
        await self.coordinator.turn_on()

    async def press(self, key):
        await self.coordinator.command(self.coordinator.tv.key, key)

    async def async_turn_off(self, **kwargs):
        await self.press("off")
