import asyncio
import sys
import unittest
from pathlib import Path
from unittest.mock import AsyncMock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "custom_components/metz"))
from screen import ScreenToggle


class ScreenTest(unittest.IsolatedAsyncioTestCase):
    async def test_burst(self):
        toggle = ScreenToggle()
        events = []
        async def send(value):
            events.append((value, asyncio.get_running_loop().time()))
        await toggle.press(send, send)
        await asyncio.gather(*(toggle.press(send, send) for _ in range(10)))
        self.assertEqual([x for x, _ in events], [22, "back"])
        self.assertGreaterEqual(events[1][1] - events[0][1], 0.999)
        await toggle.press(send, send)
        self.assertEqual(events[-1][0], 22)

    async def test_error_retries_same_action(self):
        toggle = ScreenToggle()
        send = AsyncMock(side_effect=[OSError(), None])
        with self.assertRaises(OSError):
            await toggle.press(send, send)
        await toggle.press(send, send)
        send.assert_awaited_with(22)

    async def test_reset_discards_pending(self):
        toggle = ScreenToggle()
        send = AsyncMock()
        await toggle.press(send, send)
        pending = asyncio.create_task(toggle.press(send, send))
        await asyncio.sleep(0)
        toggle.reset()
        await pending
        send.assert_awaited_once_with(22)
        await toggle.press(send, send)
        send.assert_awaited_with(22)

    async def test_explicit_controls_update_toggle(self):
        toggle = ScreenToggle()
        send = AsyncMock()
        for restore, expected in [(False, 22), (None, "back"), (True, "exit"), (None, 22)]:
            toggle._next_send = 0
            await toggle.press(send, send, restore=restore)
            send.assert_awaited_with(expected)
