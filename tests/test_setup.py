"""Integration entry-point tests without a live Home Assistant or TV."""
import sys
import types
import unittest
from unittest.mock import AsyncMock, Mock, patch

from test_power import load_module


class SetupTest(unittest.IsolatedAsyncioTestCase):
    async def test_config_entry_schema_and_setup_without_frontend(self):
        m = load_module()
        m.config_entry_only_config_schema.assert_called_once_with(m.DOMAIN)
        self.assertIs(m.CONFIG_SCHEMA, m.config_entry_only_config_schema.return_value)
        hass = Mock(config=Mock(components=set()))
        hass.http.async_register_static_paths = AsyncMock()
        self.assertTrue(await m.async_setup(hass, {}))
        hass.http.async_register_static_paths.assert_not_awaited()
        self.assertEqual(
            len(m.services.async_register_platform_entity_service.call_args_list), 10
        )

    async def test_frontend_and_all_actions_registered(self):
        m = load_module()
        hass = Mock(config=Mock(components={"frontend"}))
        hass.http.async_register_static_paths = AsyncMock()
        frontend = types.SimpleNamespace(add_extra_js_url=Mock())
        http = types.SimpleNamespace(StaticPathConfig=Mock(side_effect=lambda *v: v))
        loader = types.SimpleNamespace(async_get_integration=AsyncMock(
            return_value=Mock(version="0.3.0-beta.1")))
        with patch.dict(sys.modules, {
            "homeassistant.components.frontend": frontend,
            "homeassistant.components.http": http,
            "homeassistant.loader": loader,
        }):
            self.assertTrue(await m.async_setup(hass, {}))
        self.assertEqual(hass.http.async_register_static_paths.await_count, 2)
        for args in http.StaticPathConfig.call_args_list:
            url, path, cache_headers = args.args
            self.assertTrue(path.endswith(url.replace("/metz/", "/frontend/")))
            self.assertFalse(cache_headers)
        self.assertEqual(
            [x.args[1] for x in frontend.add_extra_js_url.call_args_list],
            ["/metz/metz-remote-card.js?v=0.3.0-beta.1",
             "/metz/metz-epg-card.js?v=0.3.0-beta.1"],
        )
        self.assertEqual(
            {x.args[2] for x in m.services.async_register_platform_entity_service.call_args_list},
            {"epg_details", "epg_schedule", "get_timers", "create_timer", "delete_timer",
             "get_epg_cache", "configure_epg_cache", "refresh_epg_cache",
             "keep_epg_tv_on", "watch_station"},
        )

    async def test_entry_setup_and_unload(self):
        for mac in (None, "02:00:00:00:00:01"):
            with self.subTest(mac=mac):
                m = load_module()
                hass = Mock(data={})
                hass.config_entries.async_forward_entry_setups = AsyncMock()
                hass.config_entries.async_unload_platforms = AsyncMock(return_value=True)
                entry = Mock(entry_id="tv", data={"host": "192.0.2.1", "mac": mac})
                coordinator = Mock(async_refresh=AsyncMock(),
                                   async_config_entry_first_refresh=AsyncMock())
                cache = Mock(load=AsyncMock())
                store = types.SimpleNamespace(Store=Mock())
                with patch.dict(sys.modules, {"homeassistant.helpers.storage": store}), \
                        patch.object(m, "Coordinator", return_value=coordinator), \
                        patch.object(m, "ScheduleCache", return_value=cache), \
                        patch.object(m, "update_choices") as choices:
                    self.assertTrue(await m.async_setup_entry(hass, entry))
                    self.assertIs(entry.runtime_data, coordinator)
                    self.assertIs(coordinator.schedule_cache, cache)
                    cache.load.assert_awaited_once()
                    store.Store.assert_called_once_with(hass, 1, "metz.epg.tv")
                    if mac:
                        coordinator.async_refresh.assert_awaited_once()
                        coordinator.async_config_entry_first_refresh.assert_not_called()
                    else:
                        coordinator.async_config_entry_first_refresh.assert_awaited_once()
                        coordinator.async_refresh.assert_not_called()
                    hass.config_entries.async_forward_entry_setups.assert_awaited_once_with(entry, m.PLATFORMS)
                    self.assertIs(hass.data[m.DOMAIN]["tv"], coordinator)
                    hass.config_entries.async_unload_platforms.return_value = False
                    self.assertFalse(await m.async_unload_entry(hass, entry))
                    self.assertIn("tv", hass.data[m.DOMAIN])
                    hass.config_entries.async_unload_platforms.return_value = True
                    self.assertTrue(await m.async_unload_entry(hass, entry))
                    self.assertNotIn("tv", hass.data[m.DOMAIN])
                    self.assertEqual(choices.call_count, 2)
