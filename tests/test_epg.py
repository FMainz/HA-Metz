from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from tools import metz_test as m


class EpgTest(unittest.TestCase):
    @patch("tools.metz_test.native._counter", iter([1]))
    @patch("tools.metz_test.native.socket.create_connection")
    def test_now_next(self, connect):
        sock = connect.return_value.__enter__.return_value
        ack = bytes.fromhex("00000007 01fd0001010095")
        reply = (bytes.fromhex("01110001010095 0000 01 003d") + "Fußball".encode()
                 + bytes.fromhex("00 005a 65000000") + b"News\0\0\x0f")
        sock.makefile.return_value = BytesIO(ack + len(reply).to_bytes(4, "big") + reply)
        result = m.native.get_now_next("tv", 61)
        self.assertEqual(result, ("Fußball", 90, 0x65000000, "News", 15))
        sock.sendall.assert_called_once_with(bytes.fromhex("0000000b 01470001010095 0001003d"))

    @patch("tools.metz_test.native.mecari")
    def test_invalid(self, call):
        for uid in (0, -1, 65536, True):
            with self.assertRaises(ValueError):
                m.native.get_now_next("tv", uid)
        call.assert_not_called()
        for tail in ("", "0101", "000002", "000001", "000001005a",
                     "000001003d41", "000001003d0000016500000041"):
            call.return_value = bytes(7) + bytes.fromhex(tail)
            with self.assertRaises(m.MetzError):
                m.native.get_now_next("tv", 61)

    @patch("builtins.print")
    @patch("tools.metz_test.native.get_station_id", return_value=90)
    @patch("tools.metz_test.native.get_now_next")
    def test_read_only(self, query, current, output):
        tv = Mock(host="tv")
        query.return_value = m.native.NowNext("Test", 10, 1700000000, "News", 5)
        with TemporaryDirectory() as folder, patch.object(m, "STATION_DIR", Path(folder)):
            m.command(tv, None, "epginfo 61")
            current.assert_not_called()
            query.assert_called_once_with("tv", 61, trace=output)
            m.command(tv, None, "epginfo")
            current.assert_called_once_with("tv")
            query.assert_called_with("tv", 90, trace=output)
        tv.key.assert_not_called()
        tv.select.assert_not_called()
        m.command(tv, None, "epg")
        tv.key.assert_called_once_with("epg")

    @patch("tools.metz_test.native.mecari")
    def test_details(self, call):
        header = bytes.fromhex("01110001010097000001003d")
        call.return_value = header + "Krimi\0Ein Rätsel\0\0Bericht\0".encode()
        self.assertEqual(m.native.get_epg_details("tv", 61),
                         ("Krimi", "Ein Rätsel", "", "Bericht"))
        call.assert_called_once_with("tv", 0x97, bytes.fromhex("01003d"), trace=None)
        call.return_value = header + bytes(4)
        self.assertEqual(m.native.get_epg_details("tv", 61), ("", "", "", ""))

    @patch("tools.metz_test.native.mecari")
    def test_detail_errors(self, call):
        for data in (b"", bytes(3), b"a\0b\0c\0d", bytes(5)):
            call.return_value = bytes.fromhex("01110001010097000001003d") + data
            with self.assertRaises(m.MetzError):
                m.native.get_epg_details("tv", 61)

    @patch("builtins.print")
    @patch("tools.metz_test.native.mecari")
    def test_detail_commands(self, call, output):
        tv = Mock(host="tv")
        call.side_effect = [
            bytes(7) + bytes.fromhex("0000003d"),
            bytes(7) + bytes.fromhex("000001003d") + bytes(10),
            bytes(7) + bytes.fromhex("000001003d") + b"Test\0\0\0\0",
        ]
        with TemporaryDirectory() as folder, patch.object(m, "STATION_DIR", Path(folder)):
            m.command(tv, None, "epgdetail")
        self.assertEqual([c.args[1] for c in call.call_args_list], [0x9a, 0x95, 0x97])
        output.assert_any_call("Jetzt · Kurzinfo: Test")
        self.assertFalse(tv.method_calls)

    @patch("tools.metz_test.native.mecari")
    def test_schedule(self, call):
        header = bytes.fromhex("01110001010099000001003d")
        first = bytes.fromhex("0001 65000000 65000100 08") + bytes(8)
        second = bytes.fromhex("0002 65000100 65000200 00") + bytes(8)
        call.return_value = (header + second + b"News\0\0\0" + first
                             + "Ärzte\0Folge 1\0Beschreibung\0".encode())
        events = m.native.get_epg_events("tv", 61, 0x65000000, 0x65000200)
        call.assert_called_once_with("tv", 0x99, bytes.fromhex("01003d 65000000 65000200"), trace=None)
        self.assertEqual([e.title for e in events], ["Ärzte", "News"])
        self.assertEqual(events[0].long, "Beschreibung")
        query = m.native.get_epg_events
        self.assertEqual(query("tv", 61, 0x65000100, 0x65000180), events[1:])
        self.assertEqual(query("tv", 61, 0x65000080, 0x65000100), events[:1])
        for tail in (first[:12], first + b"News\0\0"):
            call.return_value = header + tail
            with self.assertRaises(m.MetzError):
                m.native.get_epg_events("tv", 61, 1, 2)
        call.return_value = header
        self.assertEqual(m.native.get_epg_events("tv", 61, 1, 2), [])

    @patch("tools.metz_test.native.mecari")
    def test_radio_error(self, call):
        call.return_value = bytes.fromhex("0111000601009901ff010121")
        with self.assertRaisesRegex(m.MetzError, "289.*0x0099.*01 ff"):
            m.native.get_epg_events("tv", 289, 1, 2)

    @patch("builtins.print")
    @patch("tools.metz_test.native.get_station_id", return_value=90)
    @patch("tools.metz_test.native.get_epg_events", return_value=[])
    def test_schedule_console(self, query, current, output):
        tv = Mock(host="tv")
        with patch.object(m, "show_station"), patch.object(m.time, "time", return_value=100):
            for bad in ("epgliste 61 0", "epgliste 61 25", "epgliste x"):
                with self.assertRaises(ValueError):
                    m.command(tv, None, bad)
            query.assert_not_called()
            m.command(tv, None, "epgliste 61 12")
            query.assert_called_once_with("tv", 61, 100, 43300, trace=output)
            current.assert_not_called()
            m.command(tv, None, "epgliste")
            query.assert_called_with("tv", 90, 100, 21700, trace=output)
        self.assertFalse(tv.method_calls)
