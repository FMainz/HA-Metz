"""Set up and unload the local Metz Classic integration."""
from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.helpers.config_validation import config_entry_only_config_schema

from .const import DOMAIN, PLATFORMS
from .coordinator import Coordinator
from .schedule_cache import ScheduleCache
from .services import register_services, update_choices

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.typing import ConfigType


CONFIG_SCHEMA = config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    if "frontend" in hass.config.components:
        from pathlib import Path
        from homeassistant.components.frontend import add_extra_js_url
        from homeassistant.components.http import StaticPathConfig
        from homeassistant.loader import async_get_integration

        integration = await async_get_integration(hass, DOMAIN)
        for filename in ("metz-remote-card.js", "metz-epg-card.js"):
            url = f"/metz/{filename}"
            path = Path(__file__).parent / "frontend" / filename
            await hass.http.async_register_static_paths([StaticPathConfig(url, str(path), False)])
            add_extra_js_url(hass, f"{url}?v={integration.version}")

    register_services(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry[Coordinator]) -> bool:
    from homeassistant.helpers.storage import Store
    coordinator = Coordinator(hass, entry)
    coordinator.schedule_cache = ScheduleCache(Store(hass, 1, f"metz.epg.{entry.entry_id}"))
    await coordinator.schedule_cache.load()
    if entry.data.get("mac"):
        # A configured TV may be asleep when Home Assistant restarts.
        await coordinator.async_refresh()
    else:
        await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator
    update_choices(hass)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry[Coordinator]) -> bool:
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        hass.data[DOMAIN].pop(entry.entry_id, None)
        update_choices(hass)
    return unloaded
