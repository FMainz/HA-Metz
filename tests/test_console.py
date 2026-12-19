from io import BytesIO
from itertools import count
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
from tools import metz_test as m


class ConsoleTest(unittest.TestCase):
    @patch("builtins.print")
    @patch("tools.metz_test.native.socket.create_connection")
    def test_station_list_export(self, connect, output):
        data = bytes(range(256)) * 300
        ack = bytes.fromhex("00000007 01fd00010100ea")
        reply = bytes.fromhex("011100010100ea0000") + data
        sock = connect.return_value.__enter__.return_value
        sock.makefile.return_value = BytesIO(ack + len(reply).to_bytes(4, "big") + reply)
        with TemporaryDirectory() as folder, patch.object(m, "STATION_DIR", Path(folder)):
            m.command(m.Client("192.0.2.1"), None, "senderliste")
            saved, = Path(folder).iterdir()
            self.assertEqual(saved.suffix, ".mst50")
            self.assertEqual(saved.read_bytes(), data)
        sock.sendall.assert_called_once_with(bytes.fromhex("00000007 014700010100ea"))

    @patch("tools.metz_test.native.mecari")
    def test_station_list_errors(self, call):
        with TemporaryDirectory() as folder, patch.object(m, "STATION_DIR", Path(folder)):
            for tail in ("", "00", "0000", "0101", "0102abcd"):
                call.return_value = bytes.fromhex("011100010100ea" + tail)
                with self.assertRaises(m.MetzError):
                    m.export_stations("tv")
            self.assertFalse(list(Path(folder).iterdir()))

    @patch("builtins.print")
    @patch("tools.metz_test.native.socket.create_connection")
    def test_station_query(self, connect, output):
        sock = connect.return_value.__enter__.return_value
        sock.makefile.return_value = BytesIO(bytes.fromhex(
            "00000007 01fd000101009a 0000000b 0111000101009a 0000 1234"))
        m.command(m.Client("192.0.2.1"), None, "sender")
        sock.sendall.assert_called_once_with(bytes.fromhex("00000007 0147000101009a"))
        output.assert_called_with("Sender-ID im Hauptbild: 4660 (0x1234)")

    @patch("tools.metz_test.native.mecari")
    def test_station_response(self, call):
        header = bytes.fromhex("0111000101009a")
        for data in ("", "00", "0000", "000001", "0102", "01020001"):
            call.return_value = header + bytes.fromhex(data)
            with self.assertRaises(m.MetzError):
                m.native.get_station_id("tv")
        call.return_value = header + bytes.fromhex("0000123401")
        trace = Mock()
        self.assertEqual(m.native.get_station_id("tv", trace=trace), 4660)
        trace.assert_called_once()

    @patch("builtins.print")
    @patch("tools.metz_test.native.socket.create_connection")
    def test_volume_diagnostics(self, connect, output):
        sock = connect.return_value.__enter__.return_value
        stream = sock.makefile.return_value.__enter__.return_value
        stream.read.side_effect = [bytes.fromhex("00000007"), bytes.fromhex("01fd0001010004")]
        stream.read1.side_effect = [bytes(2), bytes.fromhex("0009"), bytes.fromhex("0111"),
                                    bytes.fromhex("00010100041000")]
        m.command(m.Client("192.0.2.1"), None, "voltest")
        sock.sendall.assert_called_once_with(bytes.fromhex("00000007 01470001010004"))
        output.assert_called_with("Lautstärke: 16 %")

    def test_partial_volume_timeout(self):
        for chunks, expected in (([], "0 von 4"), ([bytes.fromhex("00000009"), b"x"], "5 von 13")):
            stream, trace = Mock(), Mock()
            stream.read1.side_effect = chunks + [TimeoutError()]
            with self.assertRaises(TimeoutError):
                m.native._trace_reply(Mock(), stream, trace)
            self.assertIn(expected, trace.call_args.args[0])

    def setUp(self):
        counter = patch.object(m.native, "_counter", count(1))
        counter.start()
        self.addCleanup(counter.stop)

    @patch("tools.metz_test.native.frame")
    @patch("tools.metz_test.native.socket.create_connection")
    def test_timeout_stage(self, connect, frame):
        frame.side_effect = [TimeoutError(), bytes.fromhex("01fd0002010004"), TimeoutError()]
        for stage in ("Empfangsbestätigung", "Antwort nach erfolgreichem ACK"):
            with self.assertRaisesRegex(m.MetzError, stage):
                m.native.get_volume("tv")

    @patch("tools.metz_test.native.frame")
    @patch("tools.metz_test.native.socket.create_connection")
    def test_rejected_and_mismatched_frames(self, connect, frame):
        frame.side_effect = [bytes.fromhex(x) for x in (
            "01fe0001010004", "01fd0001010004", "01fd0003010004", "011100020100040100")]
        for reason in ("NACK", "Unerwartete Bestätigung", "Unerwartete Antwort"):
            with self.assertRaisesRegex(m.MetzError, reason):
                m.native.get_volume("tv")

    @patch("builtins.print")
    @patch("tools.metz_test.native.socket.create_connection")
    def test_volume_frames(self, connect, output):
        tv = m.Client("192.0.2.1")
        sock = connect.return_value.__enter__.return_value
        for line, code, request, message in (
            ("lautstärke", "0004", "00000007 01470001010004", "Lautstärke: 12 %"),
            ("vol 13", "0003", "00000008 01470002010003 0d",
             "Angefordert: 13 %, TV meldet: 12 %"),
        ):
            seq = "0001" if code == "0004" else "0002"
            ack = bytes.fromhex("00000007 01fd" + seq + "01")
            reply = bytes.fromhex("00000009 0111" + seq + "01" + code + "0c00")
            sock.makefile.return_value = BytesIO(ack + bytes.fromhex(code) + reply)
            m.command(tv, None, line)
            sock.sendall.assert_called_with(bytes.fromhex(request))
            output.assert_called_with(message)
        self.assertEqual(sock.sendall.call_count, 2)

    @patch("tools.metz_test.native.mecari")
    def test_volume_limits(self, call):
        for value in (0, 100):
            call.return_value = bytes.fromhex("01110000010003") + bytes([value, 0])
            self.assertEqual(m.native.set_volume("tv", value), value)
            call.assert_called_with("tv", 3, bytes([value]))
        call.reset_mock()
        for value in (-1, 101, 2.5, True):
            with self.assertRaises(ValueError):
                m.native.set_volume("tv", value)
        for line in ("vol -1", "vol 101", "vol 1 2", "lautstaerke 2.5"):
            with self.assertRaises(ValueError):
                m.command(Mock(), None, line)
        call.assert_not_called()

    @patch("tools.metz_test.native.mecari")
    def test_invalid_volume_replies(self, call):
        for data in ("", "01110000010004 10", "01110000010004 1001",
                     "01110000010004 6500", "01110000010003 1000",
                     "01fd0000010004 1000", "01110000010004 100000"):
            call.return_value = bytes.fromhex(data)
            with self.assertRaises(m.MetzError):
                m.native.get_volume("tv")

    @patch("builtins.print")
    def test_controls(self, output):
        tv = Mock()
        tv.status.return_value.sources = {0: "TV", 16: "HDMI"}
        for key in ["+", "-", "mute", "p+", "p-", "aus", "ok"]:
            m.command(tv, None, key)
        self.assertEqual([c.args[0] for c in tv.key.call_args_list],
                         ["vol_up","vol_down","mute","ch_up","ch_down","off","ok"])
        m.command(tv, None, "quelle 0")
        with self.assertRaises(ValueError):
            m.command(tv, None, "quelle 99")
        tv.select.assert_called_once_with(0)

    @patch("tools.metz_test.native.socket.create_connection")
    def test_functions(self, connect):
        sock = connect.return_value.__enter__.return_value
        data = bytes.fromhex("00000007 01fd000101006d 00000011 0111000101006d0000") + bytes.fromhex("00000016 00000027")
        sock.makefile.return_value = BytesIO(data)
        self.assertEqual(m.functions("192.0.2.1"), [22, 39])
        sock.sendall.assert_called_once_with(bytes.fromhex("000000070147000101006d"))

    def test_invalid_frame(self):
        for data in (b"", bytes.fromhex("00000002 01"), bytes.fromhex("ffffffff")):
            with self.assertRaises(m.MetzError):
                m.native.frame(BytesIO(data))

    @patch("tools.metz_test.native.mecari")
    def test_unknown_blocked(self, call):
        with self.assertRaises(m.MetzError):
            m.execute("192.0.2.1", 1)
        call.assert_not_called()

    @patch("tools.metz_test.native.mecari", return_value=bytes(9))
    def test_missing_blocked(self, call):
        with self.assertRaises(m.MetzError):
            m.execute("192.0.2.1", 9)
        call.assert_called_once_with("192.0.2.1", 0x6D)

    @patch("builtins.print")
    @patch("tools.metz_test.native.socket.create_connection")
    def test_execute(self, connect, output):
        sock = connect.return_value.__enter__.return_value
        sock.makefile.side_effect = [
            BytesIO(bytes.fromhex("00000007 01fd000101006d 0000000d 0111000101006d0000 00000009")),
            BytesIO(bytes.fromhex("00000007 01fd000201006c 00000009 0111000201006c0000")),
        ]
        m.execute("192.0.2.1", 9)
        sock.sendall.assert_called_with(bytes.fromhex("0000000b 01470002 01 006c 00000009"))

    @patch("builtins.print")
    @patch("tools.metz_test.wake")
    @patch("tools.metz_test.ping", return_value=True)
    def test_boot(self, ping, wake, output):
        tv = Mock()
        m.command(tv, "02:00:00:00:00:01", "boot")
        wake.assert_called_once()
        ping.assert_called_once_with(tv.host)
        tv.status.assert_called_once()
        self.assertEqual(output.call_count, 3)
