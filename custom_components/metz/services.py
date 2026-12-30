"""Register Home Assistant actions and update their station selectors."""
from __future__ import annotations

from typing import TYPE_CHECKING

import voluptuous as vol
from homeassistant.core import SupportsResponse
from homeassistant.helpers.service import async_register_platform_entity_service, async_set_service_schema

from .const import (
    DOMAIN, EPG_DEFAULT_HOURS, EPG_DEFAULT_ONLY_WITH_DATA,
    EPG_MAX_HOURS, EPG_MIN_HOURS, STATION_ID_MAX, STATION_ID_MIN,
)
from .schedule_cache import MAX_DAYS

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant


def _epg_number_field(minimum, maximum, **description):
    """Provide one numeric range for validation and its HA selector."""
    return (
        vol.All(vol.Coerce(int), vol.Range(min=minimum, max=maximum)),
        {"selector": {"number": {"min": minimum, "max": maximum, "mode": "box"}},
         **description},
    )


def _epg_action_fields(options):
    """Single definition for each action's validation and dynamic UI fields.

    All EPG parameters remain optional for API callers. A required
    only_with_data UI field intentionally avoids a second enable checkbox.
    """
    for action, with_hours in (("epg_details", False), ("epg_schedule", True)):
        fields = {
            "only_with_data": (
                bool,
                {"required": True, "default": EPG_DEFAULT_ONLY_WITH_DATA,
                 "selector": {"boolean": {}}},
            ),
            "stations": (
                [str],
                {"selector": {"select": {
                    "options": options, "multiple": True, "mode": "dropdown", "sort": False,
                }}},
            ),
            "station_id": _epg_number_field(STATION_ID_MIN, STATION_ID_MAX),
        }
        if with_hours:
            fields["hours"] = _epg_number_field(
                EPG_MIN_HOURS, EPG_MAX_HOURS, default=EPG_DEFAULT_HOURS)
        yield action, fields


def update_choices(hass: HomeAssistant) -> None:
    """The HA action description is shared by all configured TVs."""
    devices = hass.data.get(DOMAIN, {})
    all_label = "Alle TV-Sender" if hass.config.language == "de" else "All TV stations"
    options = [{"label": all_label, "value": "all"}]
    for entry_id, coordinator in devices.items():
        prefix = f"{coordinator.tv.host} · " if len(devices) > 1 else ""
        for uid, (name, slot, _, kind) in coordinator.guide.stations.items():
            if kind == "TV" and STATION_ID_MIN <= uid <= STATION_ID_MAX:
                label = f"{slot} · {name}" if slot else f"{name} (ID {uid})"
                options.append({"label": prefix + label, "value": f"{entry_id}:{uid}"})
    for action, definitions in _epg_action_fields(options):
        async_set_service_schema(hass, DOMAIN, action, {
            "target": {"entity": {"integration": DOMAIN, "domain": "media_player"}},
            "fields": {name: description for name, (_, description) in definitions.items()},
        })


def _whole_number(value: object) -> int:
    # Number selectors may supply integral floats. Never truncate fractions,
    # treat booleans as timer IDs, or accept a nonnumeric string.
    if type(value) is int:
        return value
    if type(value) is float and value.is_integer():
        return int(value)
    if isinstance(value, str) and value.isascii() and value.isdecimal():
        return int(value)
    raise vol.Invalid("Expected a whole number")


def register_services(hass: HomeAssistant) -> None:
    """Register entity actions once during integration setup."""
    for action, definitions in _epg_action_fields([]):
        schema = {
            vol.Optional(name, **({"default": description["default"]}
                                   if "default" in description else {})): validator
            for name, (validator, description) in definitions.items()
        }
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
            vol.Required("station_id"): vol.All(_whole_number, vol.Range(min=STATION_ID_MIN, max=STATION_ID_MAX)),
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
                    [vol.All(_whole_number, vol.Range(min=STATION_ID_MIN, max=STATION_ID_MAX))],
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
            vol.Required("station_id"): vol.All(_whole_number, vol.Range(min=STATION_ID_MIN, max=STATION_ID_MAX)),
            vol.Optional("wake_if_off", default=False): bool,
        },
        func="async_watch_station", supports_response=SupportsResponse.OPTIONAL,
    )
