# Die Tests simulieren HTTP-Antworten und benötigen weder Fernseher noch Home Assistant.
# Alle Tests im Projektverzeichnis ausführen: python3 -m unittest discover -s tests

import sys
import unittest
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "custom_components/metz"))
import client


class ProtocolTest(unittest.TestCase):
    def setUp(self):
        patcher = patch.object(client, "HTTPConnection")
        self.connection = patcher.start()
        self.conn = self.connection.return_value
        self.addCleanup(patcher.stop)
        self.response = self.conn.getresponse.return_value
        self.response.status = 200
        self.tv = client.Client("192.0.2.1")

    def reply(self, action, fields=""):
        self.response.read.return_value = (
            f'<Envelope><Body><u:{action}Response xmlns:u="{client.SERVICE}">'
            f'{fields}</u:{action}Response></Body></Envelope>'
        ).encode()

    def test_status(self):
        self.reply("GetDeviceList", "<DeviceList>0;TV;0x10;HDMI &amp; PC;</DeviceList>"
                   "<ActiveDevice>16</ActiveDevice><PowerState>2</PowerState>")
        self.assertEqual(self.tv.status(), client.Status({0:"TV",16:"HDMI & PC"},16,2))
        self.conn.close.assert_called_once()

    def test_raw_status_response(self):
        self.reply("GetDeviceList", "<DeviceList>0;TV</DeviceList>"
                   "<ActiveDevice>0</ActiveDevice><PowerState>0</PowerState>"
                   "<UnknownField>example</UnknownField>")
        bodies = []
        self.assertEqual(self.tv.status(on_response=bodies.append),
                         client.Status({0: "TV"}, 0, 0))
        self.assertEqual(bodies, [self.response.read.return_value])
        self.conn.request.assert_called_once()

    def test_raw_status_before_parse_error(self):
        self.response.read.return_value = b"<invalid"
        bodies = []
        with self.assertRaises(client.MetzError):
            self.tv.status(on_response=bodies.append)
        self.assertEqual(bodies, [b"<invalid"])

    def test_topas_65ty91_on(self):
        self.reply("GetDeviceList",
                   "<DeviceList>0x00;Metz-TV;0x10;HDMI 1 (Chromeplayer);"
                   "0x11;HDMI 2 (Blu-ray);0x12;HDMI 3;0x13;HDMI 4;"
                   "0x14;Cinch AV;0x15;Cinch Audio</DeviceList>"
                   "<ActiveDevice>0</ActiveDevice><PowerState>0</PowerState>")
        status = self.tv.status()
        self.assertIs(status.is_on, True)
        self.assertEqual(status.sources[status.active], "Metz-TV")
        self.assertEqual(list(status.sources), [0, 16, 17, 18, 19, 20, 21])
        self.assertEqual(status.sources[16], "HDMI 1 (Chromeplayer)")

    def test_unverified_power(self):
        for value in (None, 1, 2):
            self.assertIsNone(client.Status({}, 0, value).is_on)

    def test_select(self):
        self.reply("SendKeyCode")
        self.tv.select(16)
        method, path, body, headers = self.conn.request.call_args.args
        self.assertEqual((method, path), ("POST", "/services/rcr/control/RCRService"))
        self.assertEqual(headers["SOAPAction"], '"urn:metz.de:service:RCRService:1#SendKeyCode"')
        self.assertEqual(ET.fromstring(body).findtext(".//KeyCode"), "255")
        self.assertEqual(ET.fromstring(body).findtext(".//DestinationDevice"), "16")

    def test_mute(self):
        self.reply("SendKeyCode")
        self.tv.key("mute")
        self.assertIn(b"<KeyCode>35</KeyCode>", self.conn.request.call_args.args[2])

    def test_unknown_key_fails_before_network(self):
        for name in ("mut", "", None, []):
            with self.subTest(name=name):
                with self.assertRaisesRegex(client.MetzError, "Unknown key"):
                    self.tv.key(name)
        self.connection.assert_not_called()

    def test_response_at_limit_is_valid(self):
        self.reply("GetDeviceList", "<DeviceList>0;TV</DeviceList>")
        body = self.response.read.return_value
        self.response.read.return_value = body + b" " * (client.MAX_RESPONSE_BYTES - len(body))
        self.assertEqual(self.tv.status(), client.Status({0: "TV"}, None, None))
        self.response.read.assert_called_once_with(client.MAX_RESPONSE_BYTES + 1)
        self.conn.close.assert_called_once()

    def test_oversize_response_is_rejected_before_parse(self):
        self.response.read.return_value = b"x" * (client.MAX_RESPONSE_BYTES + 1)
        bodies = []
        with patch.object(client.ET, "fromstring") as parse:
            with self.assertRaisesRegex(client.MetzError, "SOAP response exceeds 262144 bytes"):
                self.tv.status(on_response=bodies.append)
            parse.assert_not_called()
        self.assertEqual(bodies, [])
        self.response.read.assert_called_once_with(client.MAX_RESPONSE_BYTES + 1)
        self.conn.close.assert_called_once()

    def test_optional_source_address(self):
        self.reply("GetDeviceList", "<DeviceList>0;TV</DeviceList>")
        self.tv.status()
        self.connection.assert_called_once_with("192.0.2.1", 49200, timeout=4, source_address=None)
        self.connection.reset_mock()
        tv = client.Client("192.0.2.1", source_address="192.0.2.2")
        tv.status()
        self.connection.assert_called_once_with("192.0.2.1", 49200, timeout=4,
                                                source_address=("192.0.2.2", 0))
        for invalid in ("not-an-ip", "::1"):
            with self.assertRaises(ValueError):
                client.Client("192.0.2.1", source_address=invalid)

    def test_invalid_soap_arguments_fail_before_network(self):
        for action, args in (("bad<action", {}), ("GetDeviceList", {"bad<param": 1}),
                             ("GetDeviceList", {"Param": "abc"})):
            with self.subTest(action=action, args=args):
                with self.assertRaises(client.MetzError):
                    self.tv.call(action, **args)
        self.connection.assert_not_called()

    def test_invalid_list(self):
        for fields in ({}, {"DeviceList":"1;TV;2"}, {"DeviceList":"abc;TV"}):
            with self.assertRaises(client.MetzError):
                client.parse_status(fields)

    def test_fault(self):
        self.response.read.return_value = b"<Fault/>"
        with self.assertRaises(client.MetzError):
            self.tv.status()

    def test_timeout(self):
        self.conn.request.side_effect = TimeoutError
        with self.assertRaises(client.MetzError):
            self.tv.status()
        self.conn.close.assert_called_once()

    def test_http_error(self):
        self.response.status = 500
        with self.assertRaises(client.MetzError):
            self.tv.status()
