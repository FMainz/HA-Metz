"""Set up a Metz TV by IPv4 address."""
import voluptuous as vol
from homeassistant.config_entries import ConfigFlow

from .const import DOMAIN
from .client import Client, MetzError
from .wol import normalize_mac


class MetzFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        errors = {}
        if user_input is not None:
            try:
                field = "host"
                tv = Client(user_input["host"].strip())
                field = "mac"
                mac = user_input.get("mac", "").strip()
                if mac:
                    mac = normalize_mac(mac)
                await self.async_set_unique_id(tv.host)
                self._abort_if_unique_id_configured()
                await self.hass.async_add_executor_job(tv.status)
            except ValueError:
                errors[field] = "invalid_ip" if field == "host" else "invalid_mac"
            except MetzError:
                errors["base"] = "cannot_connect"
            else:
                return self.async_create_entry(title=f"Metz {tv.host}", data={"host": tv.host, "mac": mac})
        return self.async_show_form(step_id="user", errors=errors,
                                    data_schema=vol.Schema({vol.Required("host"): str, vol.Optional("mac"): str}))
