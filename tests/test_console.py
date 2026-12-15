from io import BytesIO
import unittest
from unittest.mock import Mock, patch
from tools import metz_test as m


class ConsoleTest(unittest.TestCase):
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
        data = bytes.fromhex("00000002 01fd 00000011") + bytes(9) + bytes.fromhex("00000016 00000027")
        sock.makefile.return_value = BytesIO(data)
        self.assertEqual(m.functions("192.0.2.1"), [22, 39])
        sock.sendall.assert_called_once_with(bytes.fromhex("000000070147000001006d"))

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
        ack = bytes.fromhex("00000002 01fd")
        sock.makefile.side_effect = [
            BytesIO(ack + bytes.fromhex("0000000d") + bytes(9) + bytes.fromhex("00000009")),
            BytesIO(ack + bytes.fromhex("00000001 00")),
        ]
        m.execute("192.0.2.1", 9)
        sock.sendall.assert_called_with(bytes.fromhex("0000000b 01470000 01 006c 00000009"))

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
