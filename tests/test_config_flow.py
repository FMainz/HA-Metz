"""Simulate the Home Assistant config-flow entry points without TV I/O."""
import importlib
import sys
import types
import unittest
from unittest.mock import AsyncMock, Mock, patch

from test_power import load_module


class ConfigFlowStub:
    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__()

    def add_suggested_values_to_schema(self, schema, defaults):
        self.suggestions = defaults
        return schema


class ConfigFlowTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        module = load_module()
        fake_vol = Mock()
        fake_vol.Schema.side_effect = lambda value: value
        fake_vol.Required.side_effect = lambda value: value
        fake_vol.Optional.side_effect = lambda value: value
        with patch.dict(sys.modules, {
            "test_metz": module, "test_metz.const": module.const,
            "test_metz.client": module.client,
            "test_metz.wol": module.wol,
            "homeassistant.config_entries": types.SimpleNamespace(ConfigFlow=ConfigFlowStub),
            "voluptuous": fake_vol,
        }):
            self.mod = importlib.import_module("test_metz.config_flow")
        self.flow = self.mod.MetzFlow()
        self.entry = Mock(entry_id="old", data={"host": "192.0.2.1", "mac": "02:00:00:00:00:01"})
        self.flow._get_reconfigure_entry = Mock(return_value=self.entry)
        self.flow.async_set_unique_id = AsyncMock(return_value=None)
        self.flow._abort_if_unique_id_configured = Mock()
        self.flow._async_current_entries = Mock(return_value=[])
        self.flow.async_show_form = Mock(side_effect=lambda **kw: kw)
        self.flow.async_create_entry = Mock(side_effect=lambda **kw: kw)
        self.flow.async_update_reload_and_abort = Mock(side_effect=lambda entry, **kw: kw)
        self.flow.hass = Mock(async_add_executor_job=AsyncMock(return_value=module.client.Status({}, 0, 0)))

    async def test_reconfigure_prefills_old_endpoint(self):
        result = await self.flow.async_step_reconfigure()
        self.assertEqual(result["step_id"], "reconfigure")
        self.assertEqual(self.flow.suggestions, self.entry.data)
        self.flow.hass.async_add_executor_job.assert_not_awaited()

    async def test_reconfigure_updates_same_entry_and_preserves_identity(self):
        result = await self.flow.async_step_reconfigure({"host": "192.0.2.8", "mac": "02-00-00-00-00-02"})
        self.assertEqual(result["unique_id"], "192.0.2.8")
        self.assertEqual(result["data_updates"], {
            "host": "192.0.2.8", "mac": "02:00:00:00:00:02", "identity": "192.0.2.1",
        })
        self.flow.async_update_reload_and_abort.assert_called_once_with(self.entry, **result)
        self.flow.async_create_entry.assert_not_called()
        self.flow.hass.async_add_executor_job.assert_awaited_once()
        self.assertEqual(self.flow.hass.async_add_executor_job.await_args.args[0].__name__, "status")

    async def test_only_generated_config_title_follows_ip(self):
        self.entry.title = "Metz 192.0.2.1"
        result = await self.flow.async_step_reconfigure({"host": "192.0.2.8"})
        self.assertEqual(result["title"], "Metz 192.0.2.8")
        self.entry.title = "Mein Fernseher"
        result = await self.flow.async_step_reconfigure({"host": "192.0.2.9"})
        self.assertNotIn("title", result)

    async def test_mac_only_reconfiguration_can_remove_mac(self):
        self.flow.async_set_unique_id.return_value = self.entry
        result = await self.flow.async_step_reconfigure({"host": "192.0.2.1"})
        self.assertEqual(result["data_updates"]["mac"], "")
        self.assertEqual(result["data_updates"]["identity"], "192.0.2.1")

    async def test_identity_survives_multiple_changes(self):
        self.entry.data = {"host": "192.0.2.8", "mac": "", "identity": "192.0.2.1"}
        result = await self.flow.async_step_reconfigure({"host": "192.0.2.9"})
        self.assertEqual(result["data_updates"]["identity"], "192.0.2.1")

    async def test_duplicate_host_rejected_before_io(self):
        self.flow.async_set_unique_id.return_value = Mock(entry_id="other")
        result = await self.flow.async_step_reconfigure({"host": "192.0.2.2"})
        self.assertEqual(result["errors"], {"host": "already_configured"})
        self.flow.hass.async_add_executor_job.assert_not_awaited()
        self.flow.async_update_reload_and_abort.assert_not_called()

    async def test_bad_values_and_connection_errors_do_not_update_entry(self):
        result = await self.flow.async_step_reconfigure({"host": "bad"})
        self.assertEqual(result["errors"], {"host": "invalid_ip"})
        result = await self.flow.async_step_reconfigure({"host": "192.0.2.2", "mac": "bad"})
        self.assertEqual(result["errors"], {"mac": "invalid_mac"})
        self.flow.hass.async_add_executor_job.assert_not_awaited()
        self.flow.hass.async_add_executor_job.side_effect = self.mod.MetzError("bad response")
        result = await self.flow.async_step_reconfigure({"host": "192.0.2.2"})
        self.assertEqual(result["errors"], {"base": "cannot_connect"})
        self.flow.async_update_reload_and_abort.assert_not_called()

    async def test_new_entry_can_reuse_old_ip_without_registry_collision(self):
        self.entry.data = {"host": "192.0.2.8", "mac": "", "identity": "192.0.2.1"}
        self.flow._async_current_entries.return_value = [self.entry]
        result = await self.flow.async_step_user({"host": "192.0.2.1"})
        self.assertEqual(result["data"]["host"], "192.0.2.1")
        self.assertNotEqual(result["data"]["identity"], self.entry.data["identity"])
        self.assertEqual(len(result["data"]["identity"]), 32)

    async def test_normal_initial_setup_keeps_legacy_data_shape(self):
        result = await self.flow.async_step_user({"host": "192.0.2.1"})
        self.assertEqual(result["data"], {"host": "192.0.2.1", "mac": ""})
        self.flow._abort_if_unique_id_configured.assert_called_once()


class RegistryIdentityTest(unittest.TestCase):
    def test_device_and_all_platform_identifiers_survive_ip_change(self):
        # Reuse the existing isolated HA entity-platform fixtures.
        import test_controls
        fixture = test_controls.ControlsTest()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        old_ip = "192.0.2.1"
        new_ip = "192.0.2.8"

        def entities(host, identity=None):
            data = {"host": host}
            if identity is not None:
                data["identity"] = identity
            coordinator = Mock(tv=Mock(host=host), _entry=Mock(data=data))
            return [
                fixture.player.MetzPlayer(coordinator),
                fixture.remote.MetzRemote(coordinator),
                fixture.select.MetzInput(coordinator),
                fixture.number.ChannelNumber(coordinator),
                fixture.button.MetzButton(coordinator, "ok"),
            ]

        before = entities(old_ip)
        after = entities(new_ip, old_ip)
        reclaimed_ip = entities(old_ip, "fresh-identity")
        self.assertEqual([e._attr_unique_id for e in before],
                         [old_ip, old_ip, old_ip + "_input", old_ip + "_channel", old_ip + "_ok"])
        self.assertEqual([e._attr_unique_id for e in before], [e._attr_unique_id for e in after])
        self.assertTrue(all(e._attr_device_info["identifiers"] == {("metz", old_ip)} for e in after))
        self.assertTrue(all(e._attr_device_info["identifiers"] == {("metz", "fresh-identity")}
                            for e in reclaimed_ip))
        self.assertFalse({e._attr_unique_id for e in before} &
                         {e._attr_unique_id for e in reclaimed_ip})
