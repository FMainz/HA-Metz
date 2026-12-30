"""Read-only UPnP archive discovery and metadata browsing."""
import importlib.util
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET

path = Path(__file__).resolve().parents[1] / "tools" / "metz_archive.py"
spec = importlib.util.spec_from_file_location("metz_archive_test", path)
archive = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = archive
spec.loader.exec_module(archive)
HOST = "192.0.2.1"
LOCATION = f"http://{HOST}:49400/description.xml"
TYPE = archive.CD_PREFIX + "1"


def description(kind="MediaServer", control="/services/cds/control"):
    return f'''<root><device><deviceType>urn:schemas-upnp-org:device:{kind}:1</deviceType>
    <serviceList><service><serviceType>{TYPE}</serviceType><controlURL>{control}</controlURL>
    </service></serviceList></device></root>'''.encode()


def response(items, total):
    root = ET.Element("Response")
    body = ET.SubElement(root, "Result")
    didl = ET.Element(f"{{{archive.DIDL_NS}}}DIDL-Lite")
    for id_, title in items:
        item = ET.SubElement(didl, f"{{{archive.DIDL_NS}}}item", id=id_)
        ET.SubElement(item, f"{{{archive.DC_NS}}}title").text = title
        ET.SubElement(item, f"{{{archive.DC_NS}}}date").text = "2026-12-30"
        ET.SubElement(item, f"{{{archive.UPNP_NS}}}class").text = "object.item.videoItem"
        ET.SubElement(item, f"{{{archive.DIDL_NS}}}res", duration="0:12:34").text = "http://example.invalid/media"
    body.text = ET.tostring(didl, encoding="unicode")
    ET.SubElement(root,"NumberReturned").text=str(len(items))
    ET.SubElement(root,"TotalMatches").text=str(total)
    return ET.tostring(root)


class ArchiveTest(unittest.TestCase):
    def test_media_server_only(self):
        self.assertIsNone(archive.directory_from_description(description("MediaRenderer"), LOCATION, HOST))
        directory = archive.directory_from_description(description(), LOCATION, HOST)
        self.assertEqual(directory.control_url, f"http://{HOST}:49400/services/cds/control")
        self.assertEqual(directory.service_type, TYPE)

    def test_reject_foreign_control(self):
        with self.assertRaises(archive.ArchiveError):
            archive.directory_from_description(description(control="http://192.0.2.9/control"), LOCATION, HOST)

    @patch.object(archive, "discover_locations", return_value=[LOCATION])
    @patch.object(archive, "_http", return_value=description("MediaRenderer"))
    def test_only_renderer_not_an_archive(self, http, discover):
        with self.assertRaisesRegex(archive.ArchiveError, "Kein Media Server"):
            archive.discover_directory(HOST)
        http.assert_called_once_with(HOST, LOCATION)

    def test_browse_metadata_never_downloads_media(self):
        directory = archive.Directory(TYPE, f"http://{HOST}:49400/control")
        with patch.object(archive, "_http", side_effect=[response([("a", "Test 1")], 2),
                                                       response([("b", "Test 2")], 2)]) as http:
            entries = archive.browse(HOST, directory, "archive&test")
        self.assertEqual([e.title for e in entries], ["Test 1", "Test 2"])
        self.assertEqual(entries[0].duration, "0:12:34")
        self.assertEqual(http.call_count, 2)
        for i, call in enumerate(http.call_args_list):
            host, url, method, raw, headers = call.args
            self.assertEqual((host, url, method), (HOST, directory.control_url, "POST"))
            self.assertEqual(headers["SOAPAction"], f'"{TYPE}#Browse"')
            xml = ET.fromstring(raw)
            self.assertEqual(xml.findtext(".//ObjectID"), "archive&test")
            self.assertEqual(xml.findtext(".//StartingIndex"), str(i))

    def test_reject_incomplete_pagination(self):
        directory = archive.Directory(TYPE, f"http://{HOST}:49400/control")
        with patch.object(archive, "_http", return_value=response([], 2)):
            with self.assertRaisesRegex(archive.ArchiveError, "unvollständiges"):
                archive.browse(HOST, directory)

    def test_reject_doctype(self):
        with self.assertRaises(archive.ArchiveError):
            archive.parse_browse(b'<!DOCTYPE root [<!ENTITY x "test">]><root/>')

    def test_recordings_ignore_live_tv_and_follow_pvr_folders(self):
        directory = archive.Directory(TYPE, f"http://{HOST}:49400/control")
        e = archive.Entry
        tree = {
            "0": [e("tv", "TV", "container"), e("radio", "Radio", "container"),
                  e("pvr", "MetzPVR (internal)", "container")],
            "pvr": [e("one", "Heute", "item", "2026-12-30T21:25:00", "00:35:00"),
                    e("sub", "Serien", "container")],
            "sub": [e("two", "Gestern", "item", "2026-12-29", "02:10:00")],
        }
        with patch.object(archive, "browse", side_effect=lambda host, d, id_="0": tree[id_]) as browse:
            rows = archive.list_recordings(HOST,directory)
        self.assertEqual([entry.title for _,entry in rows],["Heute","Gestern"])
        self.assertEqual(rows[1][0], "MetzPVR (internal) / Serien")
        self.assertEqual([c.args[2] if len(c.args)>2 else "0" for c in browse.call_args_list], ["0","pvr","sub"])

    def test_no_pvr_does_not_browse_tv(self):
        directory = archive.Directory(TYPE, f"http://{HOST}:49400/control")
        with patch.object(archive, "browse", return_value=[archive.Entry("tv","TV","container")]) as browse:
            with self.assertRaisesRegex(archive.ArchiveError,"Kein MetzPVR"):
                archive.list_recordings(HOST,directory)
        browse.assert_called_once()
