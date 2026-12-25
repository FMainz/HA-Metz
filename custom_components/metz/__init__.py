"""Local Metz Classic integration."""
import asyncio
from datetime import timedelta
import logging
from time import monotonic
from functools import partial

import voluptuous as vol
from homeassistant.core import SupportsResponse
from homeassistant.helpers.service import async_register_platform_entity_service, async_set_service_schema
from homeassistant.const import Platform
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

# Status und Fernbedienung nutzen RCRService über SOAP, Sonderfunktionen mecari über TCP.
from .client import Client, MetzError, Status
from .mecari import execute
from .guide import Guide
from .power import Shutdown, ping
from .wol import wake
from .screen import ScreenToggle

DOMAIN = "metz"
PLATFORMS = [Platform.MEDIA_PLAYER, Platform.REMOTE, Platform.BUTTON, Platform.SELECT, Platform.NUMBER]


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


class Coordinator(DataUpdateCoordinator):
    def __init__(self, hass, entry):
        super().__init__(hass, logging.getLogger(__name__), name=DOMAIN,
                         config_entry=entry, update_interval=timedelta(seconds=15))
        self.tv = Client(entry.data["host"])
        self._entry = entry
        self.epg_lock = asyncio.Lock()
        self.guide = Guide(self.tv.host)
        self.programme = None
        self._guide_task = None
        self._generation = 0
        self.lock = asyncio.Lock()
        self.screen = ScreenToggle()
        self.muted = None

        self.mac = entry.data.get("mac")
        self.phase = "unknown"
        self.card_unlocked = False
        self.shutdown = None
        self.started = None
        self.failures = 0

    def transition(self, phase):
        if phase in ("off", "turning_off", "turning_on") and phase != self.phase:
            self.screen.reset()
            self.muted = None
        if phase != "on":
            self.card_unlocked = False
            self._clear_programme()
        self.phase = phase
        # Poll every 15 seconds in normal operation and every second during transitions.
        self.update_interval = timedelta(seconds=1 if phase.startswith("turning") else 15)

    async def _wake(self):
        await self.hass.async_add_executor_job(wake, self.mac)
        self.started = monotonic()
        self.transition("turning_on")

    async def turn_on(self):
        if not self.mac:
            raise HomeAssistantError("Wake-on-LAN requires a configured MAC address")
        async with self.lock:
            if self.shutdown:
                # The Topas ignores WoL during shutdown. Queue one wake request until standby.
                self.shutdown.pending = True
                return
            if self.started is not None or self.phase == "on":
                return
            try:
                await self._wake()
            except OSError as exc:
                raise HomeAssistantError(str(exc)) from exc
            self.async_set_updated_data(Status({}, None, None))

    @property
    def tuner_active(self):
        return self.phase == "on" and self.data is not None and self.data.active == 0

    async def select_channel(self, digits):
        if not (1 <= len(digits) <= 4 and digits.isascii() and digits.isdecimal()
                and int(digits) > 0):
            raise HomeAssistantError("Enter a channel number from 1 to 9999")
        async with self.lock:
            if not self.tuner_active:
                raise HomeAssistantError("Select Metz-TV first")
            try:
                for index, digit in enumerate(digits):
                    if index:
                        await asyncio.sleep(0.3)
                    await self.hass.async_add_executor_job(self.tv.key, digit)
            except MetzError as exc:
                raise HomeAssistantError(str(exc)) from exc

    async def special(self, number):
        await self.command(partial(execute, self.tv.host), number)

    async def mute(self, target=None):
        """Share the last inferred state across the player, remote and button."""
        async with self.lock:
            if target is not None and target == self.muted:
                return
            # The mute key toggles sound. The TV does not report its mute state,
            # so assume sound is on until the first successful toggle.
            if self.muted is None and target is False:
                return
            try:
                await self.hass.async_add_executor_job(self.tv.key, "mute")
            except MetzError as exc:
                raise HomeAssistantError(str(exc)) from exc
            self.muted = not self.muted
            self.async_update_listeners()

    async def command(self, method, value):
        if method == self.tv.key and value == "mute":
            return await self.mute()
        async with self.lock:
            try:
                result = await self.hass.async_add_executor_job(method, value)
            except (MetzError, OSError) as exc:
                raise HomeAssistantError(str(exc)) from exc
            if method == self.tv.key and value in ("off", "power"):
                self.started = None
                self.failures = 0
                self.shutdown = Shutdown(monotonic())
                # An acknowledged key can open the CEC chooser while the TV stays on.
                if self.phase == "on" and self.data is not None:
                    self.update_interval = timedelta(seconds=1)
                    self.async_set_updated_data(self.data)
                else:
                    self.transition("turning_off")
                    self.async_set_updated_data(Status({}, None, None))
            return result

    def _clear_programme(self):
        self._generation += 1
        self.programme = None

    async def _read_programme(self, generation):
        # No SOAP lock while the optional TCP service is busy or unavailable.
        previous = self.guide.stations
        if self.tuner_active:
            result = await self.hass.async_add_executor_job(self.guide.read)
        else:
            await self.hass.async_add_executor_job(self.guide.refresh_stations)
            result = None
        if previous != self.guide.stations and self.hass.data.get(DOMAIN, {}).get(self._entry.entry_id) is self:
            update_choices(self.hass)
        if generation == self._generation and self.tuner_active and result != self.programme:
            self.programme = result
            self.async_update_listeners()

    async def _async_update_data(self):
        status = await self._poll_status()
        if self.phase == "on" and status.active != 0:
            self._clear_programme()
        if self.phase == "on" and not self.shutdown and (status.active == 0 or monotonic() >= self.guide.reload_at) and (self._guide_task is None or self._guide_task.done()):
            self._guide_task = self._entry.async_create_background_task(
                self.hass, self._read_programme(self._generation), "Metz programme guide"
            )
        return status

    async def _poll_status(self):
        async with self.lock:
            empty = Status({}, None, None)
            if self.shutdown:
                check = self.shutdown
                if self.phase == "on":
                    # Keep navigation available until the TV stops reporting power on.
                    try:
                        status = await self.hass.async_add_executor_job(self.tv.status)
                    except MetzError as exc:
                        if not isinstance(exc.__cause__, OSError):
                            raise UpdateFailed(str(exc)) from exc
                        self.failures += 1
                        if self.failures == 1:
                            return self.data
                    else:
                        self.failures = 0
                        if status.is_on:
                            if status.active != self.data.active or monotonic() - check.started >= 15:
                                self.shutdown = None
                                self.transition("on")
                            return status
                    self.failures = 0
                    check.started = monotonic()
                    self.transition("turning_off")
                reachable = await ping(self.tv.host)
                now = monotonic()
                if check.ready(now, reachable):
                    # Without a usable ping command, check SOAP after the 30-second fallback delay.
                    if reachable is None:
                        try:
                            status = await self.hass.async_add_executor_job(self.tv.status)
                        except MetzError as exc:
                            if not isinstance(exc.__cause__, OSError):
                                raise UpdateFailed(str(exc)) from exc
                        else:
                            self.shutdown = None
                            self.transition("on" if status.is_on else "unknown")
                            return status
                    self.shutdown = None
                    self.transition("off")
                    if check.pending:
                        try:
                            await self._wake()
                        except OSError as exc:
                            raise UpdateFailed(str(exc)) from exc
                    return empty
                # If shutdown remains unconfirmed after 60 seconds, discard the queued wake request.
                if now - check.started < 60:
                    return empty
                self.shutdown = None
                self.transition("unknown")
                if check.pending:
                    logging.getLogger(__name__).warning(
                        "Shutdown timed out, skipping pending Wake-on-LAN"
                    )
            # Wait 20 seconds after WoL before polling SOAP. The Topas took about 28 seconds to reply.
            if self.started is not None and monotonic() - self.started < 20:
                return empty
            try:
                status = await self.hass.async_add_executor_job(self.tv.status)
            except MetzError as exc:
                if self.started is not None:
                    # The 60-second deadline is checked after each failed SOAP call, so a call can overrun it.
                    if monotonic() - self.started < 60:
                        return empty
                    self.started = None
                    self.transition("unknown")
                    raise UpdateFailed("Wake-on-LAN timed out") from exc
                if not isinstance(exc.__cause__, OSError):
                    self.transition("unknown")
                    raise UpdateFailed(str(exc)) from exc
                # Infer standby after three connection failures since the last successful poll.
                # A network outage can look identical to standby.
                self.failures += 1
                if self.phase != "off":
                    self.transition("off" if self.failures >= 3 else "unknown")
                return empty
            self.started = None
            self.failures = 0
            self.transition("on" if status.is_on else "unknown")
            return status


async def async_setup(hass, config):
    if "frontend" in hass.config.components:
        from pathlib import Path
        from homeassistant.components.frontend import add_extra_js_url
        from homeassistant.components.http import StaticPathConfig
        from homeassistant.loader import async_get_integration

        url = "/metz/metz-remote-card.js"
        path = Path(__file__).parent / "frontend" / "metz-remote-card.js"
        integration = await async_get_integration(hass, DOMAIN)
        await hass.http.async_register_static_paths([StaticPathConfig(url, str(path), False)])
        add_extra_js_url(hass, f"{url}?v={integration.version}")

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
    return True


async def async_setup_entry(hass, entry):
    coordinator = Coordinator(hass, entry)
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


async def async_unload_entry(hass, entry):
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        hass.data[DOMAIN].pop(entry.entry_id, None)
        update_choices(hass)
    return unloaded
