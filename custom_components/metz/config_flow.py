"""Set up or reconfigure a Metz TV by IPv4 address."""
from uuid import uuid4

import voluptuous as vol
from homeassistant.config_entries import ConfigFlow

from .const import DOMAIN
from .client import Client, MetzError
from .wol import normalize_mac


class MetzFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def _connection_schema(self, defaults=None):
        schema = vol.Schema({vol.Required("host"): str, vol.Optional("mac"): str})
        return self.add_suggested_values_to_schema(schema, defaults or {})

    async def _validate_connection(self, user_input, entry=None):
        """Check connection parameters without changing the TV or its config entry."""
        field = "host"
        try:
            tv = Client(user_input["host"].strip())
            field = "mac"
            mac = user_input.get("mac", "").strip()
            if mac:
                mac = normalize_mac(mac)
            existing = await self.async_set_unique_id(tv.host)
            if entry is None:
                self._abort_if_unique_id_configured()
            elif existing is not None and existing.entry_id != entry.entry_id:
                return None, {"host": "already_configured"}
            await self.hass.async_add_executor_job(tv.status)
        except ValueError:
            return None, {field: "invalid_ip" if field == "host" else "invalid_mac"}
        except MetzError:
            return None, {"base": "cannot_connect"}
        return {"host": tv.host, "mac": mac}, {}

    async def async_step_user(self, user_input=None):
        errors = {}
        if user_input is not None:
            data, errors = await self._validate_connection(user_input)
            if data is not None:
                # A previous TV may have moved away from this IP. Its original
                # entity/device registry IDs remain reserved for that TV.
                identities = {
                    entry.data.get("identity", entry.data.get("host"))
                    for entry in self._async_current_entries(include_ignore=True)
                }
                if data["host"] in identities:
                    data["identity"] = uuid4().hex
                return self.async_create_entry(title=f"Metz {data['host']}", data=data)
        return self.async_show_form(step_id="user", errors=errors,
                                    data_schema=self._connection_schema(user_input))

    async def async_step_reconfigure(self, user_input=None):
        """Change the endpoint of the same TV, preserving its registry identity."""
        entry = self._get_reconfigure_entry()
        errors = {}
        if user_input is not None:
            data, errors = await self._validate_connection(user_input, entry)
            if data is not None:
                # Older entries used the original host address for entity and
                # device identifiers. Freeze it before moving the endpoint.
                data["identity"] = entry.data.get("identity", entry.data["host"])
                # Keep any user-defined title; update the generated IP-based
                # title so the settings page reflects the current endpoint.
                title_options = {}
                if entry.title == f"Metz {entry.data['host']}":
                    title_options["title"] = f"Metz {data['host']}"
                return self.async_update_reload_and_abort(
                    entry, unique_id=data["host"], data_updates=data, **title_options,
                )
        defaults = user_input if user_input is not None else {
            "host": entry.data["host"], "mac": entry.data.get("mac", ""),
        }
        return self.async_show_form(step_id="reconfigure", errors=errors,
                                    data_schema=self._connection_schema(defaults))
