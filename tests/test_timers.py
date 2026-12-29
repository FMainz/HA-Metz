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


class TimerWriteTest(unittest.TestCase):
    @patch("tools.metz_test.native._counter", iter([1]))
    @patch("tools.metz_test.native.socket.create_connection")
    def test_create_frame(self, connect):
        sock = connect.return_value.__enter__.return_value
        sock.makefile.return_value = BytesIO(bytes.fromhex(
            "00000007 01fd0001010098 0000000d 01110001010098 0000 01003ce6"))
        self.assertEqual(m.native.create_timer("tv", 61, 0x6B243130, 15), 0x01003CE6)
        sock.sendall.assert_called_once_with(bytes.fromhex(
            "00000010 01470001010098 01 003d 6b243130 000f"))

    @patch("tools.metz_test.native._counter", iter([1]))
    @patch("tools.metz_test.native.socket.create_connection")
    def test_delete_frame(self, connect):
        sock = connect.return_value.__enter__.return_value
        sock.makefile.return_value = BytesIO(bytes.fromhex(
            "00000007 01fd000101009b 00000009 0111000101009b 0000"))
        m.native.delete_timer("tv", 0x01003CE6)
        sock.sendall.assert_called_once_with(bytes.fromhex(
            "0000000c 0147000101009b 01 01003ce6"))

    @patch("tools.metz_test.native.mecari")
    def test_reject_bad_inputs_before_sending(self, send):
        for args in ((0, 1700000000, 10), (65536, 1700000000, 10),
                     (True, 1700000000, 10), (61, -1, 10),
                     (61, 0xFFFFFFFF, 1), (61, 1700000000, 0),
                     (61, 1700000000, 65536), (61, 1700000000, 2.5)):
            with self.assertRaises(ValueError):
                m.native.create_timer("tv", *args)
        for timer_id in (0, -1, 2**32, True, 1.5):
            with self.assertRaises(ValueError):
                m.native.delete_timer("tv", timer_id)
        send.assert_not_called()

    @patch("tools.metz_test.native.mecari")
    def test_reject_non_success_and_bad_lengths(self, send):
        for data in ("", "00", "0000", "0000000000", "00000000000100", "01ff00000000", "000100000000"):
            send.return_value = bytes(7) + bytes.fromhex(data)
            with self.assertRaises(m.MetzError):
                m.native.create_timer("tv", 61, 1700000000, 10)
        for data in ("", "00", "000000", "01ff", "0001"):
            send.return_value = bytes(7) + bytes.fromhex(data)
            with self.assertRaises(m.MetzError):
                m.native.delete_timer("tv", 123)

    @patch("builtins.print")
    @patch("builtins.input", return_value="ja")
    @patch("tools.metz_test.time.time", return_value=1700000000)
    @patch("tools.metz_test.show_station")
    @patch("tools.metz_test.native.get_timers")
    @patch("tools.metz_test.native.create_timer", return_value=123)
    def test_create_console_and_verify(self, create, get, station, clock, confirm, output):
        timer = m.native.TimerEntry(123, 1, 1700003600, 1700003900, 4, "", bytes(8), "Test", "")
        get.side_effect = [[], [timer]]
        m.command(Mock(host="tv"), None, "timeranlegen 61 +60 5")
        create.assert_called_once_with("tv", 61, 1700003600, 5, trace=output)
        self.assertEqual(get.call_count, 2)
        confirm.assert_called_once()
        self.assertTrue(any("Timer 123 vorhanden" in str(c) for c in output.call_args_list))

    @patch("builtins.print")
    @patch("builtins.input", return_value="nein")
    @patch("tools.metz_test.time.time", return_value=1700000000)
    @patch("tools.metz_test.show_station")
    @patch("tools.metz_test.native.get_timers", return_value=[])
    @patch("tools.metz_test.native.create_timer")
    def test_cancel_create_and_reject_past(self, create, get, station, clock, confirm, output):
        m.command(Mock(host="tv"), None, "timeranlegen 61 +60 5")
        create.assert_not_called()
        for line in ("timeranlegen 61 +0 5", "timeranlegen 61 +60 0",
                     "timeranlegen 61 2025-01-01T10:00 5"):
            with self.assertRaises(ValueError):
                m.command(Mock(host="tv"), None, line)
        create.assert_not_called()

    @patch("builtins.print")
    @patch("builtins.input", return_value="ja")
    @patch("tools.metz_test.time.time", return_value=1700000000)
    @patch("tools.metz_test.native.get_timers")
    @patch("tools.metz_test.native.delete_timer")
    def test_delete_only_specific_future_timer(self, delete, get, clock, confirm, output):
        timer = m.native.TimerEntry(123, 1, 1700003600, 1700003900, 4, "", bytes(8), "Test", "")
        get.side_effect = [[timer], [timer], []]
        m.command(Mock(host="tv"), None, "timerloeschen 123")
        delete.assert_called_once_with("tv", 123, trace=output)
        output.assert_called_with("Timer 123 ist nicht mehr in der Timerliste.")

    @patch("builtins.print")
    @patch("builtins.input", return_value="ja")
    @patch("tools.metz_test.time.time", return_value=1700000000)
    @patch("tools.metz_test.native.get_timers")
    @patch("tools.metz_test.native.delete_timer")
    def test_never_delete_running_missing_or_changed_timer(self, delete, get, clock, confirm, output):
        future = m.native.TimerEntry(123, 1, 1700003600, 1700003900, 4, "", bytes(8), "Test", "")
        active = future._replace(start=1699999999)
        for snapshots in ([[]], [[active]], [[future], [future._replace(title="Changed")]]):
            get.side_effect = snapshots
            with self.assertRaises(ValueError):
                m.command(Mock(host="tv"), None, "timerloeschen 123")
        delete.assert_not_called()

    @patch("builtins.print")
    @patch("builtins.input", return_value="ja")
    @patch("tools.metz_test.time.time", return_value=1700000000)
    @patch("tools.metz_test.show_station")
    @patch("tools.metz_test.native.get_timers", return_value=[])
    @patch("tools.metz_test.native.create_timer", side_effect=m.MetzError("Timeout"))
    def test_ambiguous_create_is_not_retried(self, create, get, station, clock, confirm, output):
        with self.assertRaisesRegex(m.MetzError, "nicht blind erneut anlegen"):
            m.command(Mock(host="tv"), None, "timeranlegen 61 +60 5")
        create.assert_called_once()

    @patch("builtins.print")
    @patch("builtins.input", return_value="nein")
    @patch("tools.metz_test.time.time", return_value=1700000000)
    @patch("tools.metz_test.native.get_timers")
    @patch("tools.metz_test.native.delete_timer")
    def test_cancel_delete(self, delete, get, clock, confirm, output):
        get.return_value = [m.native.TimerEntry(123, 1, 1700003600, 1700003900, 4,
                                               "", bytes(8), "Test", "")]
        m.command(Mock(host="tv"), None, "timerloeschen 123")
        delete.assert_not_called()

    def test_iso_timestamp_with_timezone(self):
        self.assertEqual(m._timer_start("2026-12-29t20:15+01:00"),
                         m._timer_start("2026-12-29t19:15z"))
        with self.assertRaises(ValueError):
            m._timer_start("2026-12-29t20:15")
