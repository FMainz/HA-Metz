from io import BytesIO
import unittest
from unittest.mock import Mock, patch

from tools import metz_test as m


class TimerTest(unittest.TestCase):
    @patch("tools.metz_test.native._counter", iter([2]))
    @patch("tools.metz_test.native.socket.create_connection")
    def test_topas_recording(self, connect):
        # Observed header and first fields, synthetic tail of the same size.
        sock = connect.return_value.__enter__.return_value
        sock.makefile.return_value = BytesIO(
            bytes.fromhex("00000007 01fd00020100f5 0000003b 011100020100f5 "
                          "000001 01003ce6 3ce6 6b243130 6b2434b4 0001")
            + b"Das Erste HD\0" + bytes(8) + b"Tagesschau\0\0")
        timer, = m.native.get_timers("tv")
        self.assertEqual((timer.timer_id, timer.event_id, timer.program),
                         (0x01003CE6, 0x3CE6, 1))
        self.assertEqual(timer.end - timer.start, 900)
        self.assertEqual(timer.title, "Tagesschau")

    @patch("builtins.print")
    @patch("tools.metz_test.native._counter", iter([1]))
    @patch("tools.metz_test.native.socket.create_connection")
    def test_topas_timer_status(self, connect, output):
        sock = connect.return_value.__enter__.return_value
        sock.makefile.return_value = BytesIO(bytes.fromhex(
            "00000007 01fd00010100f5 00000009 011100010100f501ff"))
        m.command(Mock(host="192.0.2.1"), None, "timer")
        output.assert_any_call("Timerstatus 01 ff (als leere Liste interpretiert)")
        output.assert_called_with("Keine Timer hinterlegt.")
        sock.sendall.assert_called_once_with(bytes.fromhex("00000007 014700010100f5"))

    @patch("builtins.print")
    @patch("tools.metz_test.native._counter", iter([1]))
    @patch("tools.metz_test.native.socket.create_connection")
    def test_empty_list_read_only(self, connect, output):
        sock = connect.return_value.__enter__.return_value
        sock.makefile.return_value = BytesIO(bytes.fromhex(
            "00000007 01fd00010100f5 00000008 011100010100f501"))
        tv = Mock(host="192.0.2.1")
        m.command(tv, None, "timer")
        sock.sendall.assert_called_once_with(bytes.fromhex("00000007 014700010100f5"))
        output.assert_called_with("Keine Timer hinterlegt.")
        self.assertFalse(tv.method_calls)

    @patch("tools.metz_test.native.mecari")
    def test_multiple(self, call):
        first = bytes.fromhex("00010002 0003 65000000 65000100 005a")
        second = bytes.fromhex("00000004 0005 65000100 65000200 003d")
        call.return_value = (bytes(7) + b"\x01" + second + bytes(11)
                             + first + b"Logo\0" + bytes(8) + "Ärzte\0Folge 1\0".encode())
        a, b = m.native.get_timers("tv")
        self.assertEqual(a, (65538, 3, 0x65000000, 0x65000100, 90, "Logo",
                             bytes(8), "Ärzte", "Folge 1"))
        self.assertEqual((b.timer_id, b.title, b.short), (4, "", ""))

    @patch("tools.metz_test.native.mecari")
    def test_invalid_is_not_empty(self, call):
        for data in (b"", b"\x02", b"\x01\xfe", b"\x00\x00\x01\xff",
                     b"\x01\xff\x00", b"\x01" + bytes(16),
                     b"\x01" + bytes(20), b"\x01" + bytes(26)):
            call.return_value = bytes(7) + data
            with self.assertRaises(m.MetzError):
                m.native.get_timers("tv")
