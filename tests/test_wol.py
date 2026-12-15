import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "custom_components/metz"))
import wol


class WakeTest(unittest.TestCase):
    def test_format(self):
        for value in ("02-AB-CD-00-11-22", "02abcd001122", "02:ab:cd:00:11:22"):
            self.assertEqual(wol.normalize_mac(value), "02:ab:cd:00:11:22")

    @patch("wol.socket.socket")
    def test_packet(self, factory):
        wol.wake("02:ab:cd:00:11:22")
        sock = factory.return_value.__enter__.return_value
        sock.sendto.assert_called_once_with(
            bytes([255]*6 + [2,171,205,0,17,34]*16), ("255.255.255.255", 9)
        )

    @patch("wol.socket.socket")
    def test_invalid(self, factory):
        for value in ("", "ff:ff:ff:ff:ff:ff", "000000000000", "not a mac"):
            with self.assertRaises(ValueError):
                wol.wake(value)
        factory.assert_not_called()
