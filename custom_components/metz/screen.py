"""Alternate screen commands without claiming to know the panel state."""
import asyncio
import time


class ScreenToggle:
    def __init__(self):
        self._lock = asyncio.Lock()
        self._waiting = False
        self._next_send = 0.0
        self._restore = False
        self._generation = 0

    def reset(self):
        self._generation += 1
        self._restore = False

    async def press(self, special, key):
        if self._waiting:
            return
        generation = self._generation
        queued = True
        self._waiting = True
        try:
            async with self._lock:
                delay = self._next_send - time.monotonic()
                if delay > 0:
                    await asyncio.sleep(delay)
                if generation != self._generation:
                    return
                queued = False
                self._waiting = False
                try:
                    if self._restore:
                        await key("back")
                    else:
                        await special(22)
                    if generation == self._generation:
                        self._restore = not self._restore
                finally:
                    self._next_send = time.monotonic() + 1
        finally:
            # Only clear this caller's queue slot if cancelled while waiting.
            if queued:
                self._waiting = False
