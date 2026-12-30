"""Register Home Assistant actions and update their station selectors."""
import voluptuous as vol
from homeassistant.core import SupportsResponse
from homeassistant.helpers.service import async_register_platform_entity_service, async_set_service_schema

from .const import DOMAIN
from .schedule_cache import MAX_DAYS


def update_choices(hass):
    """The HA action description is shared by all configured TVs."""
    devices = hass.data.get(DOMAIN, {})
    all_label = "Alle TV-Sender" if hass.config.language == "de" else "All TV stations"
    options = [{"label": all_label, "value": "all"}]
    for entry_id, coordinator in devices.items():
        prefix = f"{coordinator.tv.host} · " if len(devices) > 1 else ""
        for uid, (name, slot, _, kind) in coordinator.guide.stations.items():
            if kind == "TV" and 1 <= uid <= 65535:
                label = f"{slot} · {name}" if slot else f"{name} (ID {uid})"
                options.append({"label": prefix + label, "value": f"{entry_id}:{uid}"})
    for action in ("epg_details", "epg_schedule"):
        fields = {
            # A required UI field avoids the second enable checkbox.
            # The service schema still accepts existing calls without this flag.
            "only_with_data": {"required": True, "default": False, "selector": {"boolean": {}}},
            "stations": {"selector": {"select": {
                "options": options, "multiple": True, "mode": "dropdown", "sort": False,
            }}},
            "station_id": {"selector": {"number": {"min": 1, "max": 65535, "mode": "box"}}},
        }
        if action == "epg_schedule":
            fields["hours"] = {"default": 6, "selector": {
                "number": {"min": 1, "max": 24, "mode": "box"}}}
        async_set_service_schema(hass, DOMAIN, action, {
            "target": {"entity": {"integration": DOMAIN, "domain": "media_player"}},
            "fields": fields,
        })


def _whole_number(value):
    # Number selectors may supply integral floats. Never truncate fractions,
    # treat booleans as timer IDs, or accept a nonnumeric string.
    if type(value) is int:
        return value
    if type(value) is float and value.is_integer():
        return int(value)
    if isinstance(value, str) and value.isascii() and value.isdecimal():
        return int(value)
    raise vol.Invalid("Expected a whole number")


def register_services(hass):
    """Register entity actions once during integration setup."""
    for action in ("epg_details", "epg_schedule"):
        schema = {vol.Optional("station_id"): vol.All(vol.Coerce(int), vol.Range(min=1, max=65535))}
        schema[vol.Optional("stations")] = [str]
        schema[vol.Optional("only_with_data", default=False)] = bool
        if action == "epg_schedule":
            schema[vol.Optional("hours", default=6)] = vol.All(vol.Coerce(int), vol.Range(min=1, max=24))
        async_register_platform_entity_service(
            hass, DOMAIN, action, entity_domain="media_player",
            schema=schema, func=f"async_{action}", supports_response=SupportsResponse.ONLY,
        )
    async_register_platform_entity_service(
        hass, DOMAIN, "get_timers", entity_domain="media_player",
        schema={}, func="async_get_timers", supports_response=SupportsResponse.ONLY,
    )
    async_register_platform_entity_service(
        hass, DOMAIN, "create_timer", entity_domain="media_player",
        schema={
            vol.Required("station_id"): vol.All(_whole_number, vol.Range(min=1, max=65535)),
            vol.Required("start"): str,
            vol.Required("duration_minutes"): vol.All(_whole_number, vol.Range(min=1, max=65535)),
            vol.Optional("wake_if_off", default=False): bool,
            vol.Optional("expected_event_id"): vol.All(_whole_number, vol.Range(min=0, max=65535)),
            vol.Optional("expected_end"): str,
        },
        func="async_create_timer", supports_response=SupportsResponse.OPTIONAL,
    )
    async_register_platform_entity_service(
        hass, DOMAIN, "delete_timer", entity_domain="media_player",
        schema={vol.Required("timer_id"): vol.All(_whole_number, vol.Range(min=1, max=0xFFFFFFFF))},
        func="async_delete_timer", supports_response=SupportsResponse.OPTIONAL,
    )
    async_register_platform_entity_service(
        hass, DOMAIN, "get_epg_cache", entity_domain="media_player",
        schema={}, func="async_get_epg_cache", supports_response=SupportsResponse.ONLY,
    )
    async_register_platform_entity_service(
        hass, DOMAIN, "configure_epg_cache", entity_domain="media_player",
        schema={vol.Required("station_ids"): vol.All(
                    [vol.All(_whole_number, vol.Range(min=1, max=65535))],
                    vol.Length(max=65535)),
                vol.Optional("days", default=3): vol.All(_whole_number, vol.Range(min=1, max=MAX_DAYS))},
        func="async_configure_epg_cache", supports_response=SupportsResponse.OPTIONAL,
    )
    async_register_platform_entity_service(
        hass, DOMAIN, "refresh_epg_cache", entity_domain="media_player",
        schema={vol.Optional("wake_if_off", default=False): bool},
        func="async_refresh_epg_cache", supports_response=SupportsResponse.OPTIONAL,
    )
    async_register_platform_entity_service(
        hass, DOMAIN, "keep_epg_tv_on", entity_domain="media_player",
        schema={}, func="async_keep_epg_tv_on", supports_response=SupportsResponse.OPTIONAL,
    )
    async_register_platform_entity_service(
        hass, DOMAIN, "watch_station", entity_domain="media_player",
        schema={
            vol.Required("station_id"): vol.All(_whole_number, vol.Range(min=1, max=65535)),
            vol.Optional("wake_if_off", default=False): bool,
        },
        func="async_watch_station", supports_response=SupportsResponse.OPTIONAL,
    )
