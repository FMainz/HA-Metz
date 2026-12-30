"""Verify the runtime schema and dynamic HA dialog share EPG definitions."""
import unittest
from unittest.mock import Mock, patch

from test_power import load_module


class EpgServicesTest(unittest.TestCase):
    def setUp(self):
        self.m = load_module()
        self.s = self.m.services
        # Record the Voluptuous arguments without requiring Home Assistant.
        self.vol = Mock()
        self.vol.Optional.side_effect = lambda name, **kw: ("optional", name, tuple(kw.items()))
        self.vol.Required.side_effect = lambda name, **kw: ("required", name, tuple(kw.items()))
        self.vol.All.side_effect = lambda *validators: validators
        self.vol.Coerce.side_effect = lambda kind: ("coerce", kind)
        self.vol.Range.side_effect = lambda **kw: ("range", kw)
        self.enterContext(patch.object(self.s, "vol", self.vol))

    def definitions(self, hass):
        self.s.async_register_platform_entity_service.reset_mock()
        self.s.async_set_service_schema.reset_mock()
        self.s.register_services(hass)
        self.s.update_choices(hass)
        actions = {call.args[2]: call.kwargs for call
                   in self.s.async_register_platform_entity_service.call_args_list}
        dialogs = {call.args[2]: call.args[3]["fields"] for call
                   in self.s.async_set_service_schema.call_args_list}
        self.assertEqual(set(dialogs), {"epg_details", "epg_schedule"})
        for name, fields in dialogs.items():
            action = actions[name]
            self.assertEqual(action["func"], f"async_{name}")
            self.assertEqual(action["supports_response"], self.s.SupportsResponse.ONLY)
            self.assertEqual(action["entity_domain"], "media_player")
            self.assertEqual({key[1] for key in action["schema"]}, set(fields))
            for (marker, key, defaults), validator in action["schema"].items():
                self.assertEqual(marker, "optional")
                field = fields[key]
                self.assertEqual(dict(defaults),
                                 {"default": field["default"]} if "default" in field else {})
                selector = field["selector"]
                if "number" in selector:
                    self.assertEqual(validator, (
                        ("coerce", int), ("range", {k: selector["number"][k] for k in ("min", "max")})
                    ))
                elif "boolean" in selector:
                    self.assertIs(validator, bool)
                    self.assertTrue(field["required"])
                else:
                    self.assertEqual(validator, [str])
        return dialogs

    def test_existing_contract(self):
        # The radio station and invalid IDs must never become EPG choices.
        a = Mock(tv=Mock(host="tv-a"), guide=Mock(stations={
            90: ("Erste", 1, "TV", "TV"),
            0: ("Invalid", 2, "TV", "TV"),
            289: ("Radio", 3, "Radio", "Radio"),
            65536: ("Invalid", 4, "TV", "TV"),
        }))
        b = Mock(tv=Mock(host="tv-b"), guide=Mock(stations={
            61: ("ZDF", 2, "TV", "TV"),
        }))
        hass = Mock(data={"metz": {"a": a, "b": b}}, config=Mock(language="de"))
        fields = self.definitions(hass)
        self.assertEqual(set(fields["epg_details"]), {"station_id", "stations", "only_with_data"})
        self.assertEqual(set(fields["epg_schedule"]), {*fields["epg_details"], "hours"})
        for definition in fields.values():
            self.assertEqual(definition["station_id"]["selector"]["number"],
                             {"min": 1, "max": 65535, "mode": "box"})
            self.assertIs(definition["only_with_data"]["default"], False)
            self.assertEqual(definition["stations"]["selector"]["select"]["options"], [
                {"label": "Alle TV-Sender", "value": "all"},
                {"label": "tv-a · 1 · Erste", "value": "a:90"},
                {"label": "tv-b · 2 · ZDF", "value": "b:61"},
            ])
        self.assertEqual(fields["epg_schedule"]["hours"], {
            "default": 6, "selector": {"number": {"min": 1, "max": 24, "mode": "box"}},
        })

    def test_shared_numeric_limits_and_defaults(self):
        hass = Mock(data={}, config=Mock(language="en"))
        with patch.multiple(self.s, EPG_MIN_HOURS=2, EPG_MAX_HOURS=12,
                            EPG_DEFAULT_HOURS=8, EPG_DEFAULT_ONLY_WITH_DATA=True):
            fields = self.definitions(hass)
        self.assertEqual(fields["epg_schedule"]["hours"], {
            "default": 8, "selector": {"number": {"min": 2, "max": 12, "mode": "box"}},
        })
        for definition in fields.values():
            self.assertIs(definition["only_with_data"]["default"], True)
            self.assertEqual(definition["stations"]["selector"]["select"]["options"],
                             [{"label": "All TV stations", "value": "all"}])
