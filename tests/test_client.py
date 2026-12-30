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
        self.conn = patcher.start().return_value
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
