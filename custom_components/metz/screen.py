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

    async def press(self, special, key, *, restore=None):
        # Während der Wartezeit höchstens einen Tastendruck vormerken.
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
                    # Nach dem Laden oder einem erkannten TV-Neustart beginnt
                    # der Wechseltaster mit Funktion 22 (Bild aus), danach folgt Zurück.
                    # Wurde das Bild anderweitig aktiviert, kann Zurück ein Menü
                    # schließen. Der nächste Druck sendet wieder Funktion 22.
                    turn_on = self._restore if restore is None else restore
                    if turn_on:
                        await key("back" if restore is None else "exit")
                    else:
                        await special(22)
                    if generation == self._generation:
                        self._restore = not turn_on
                finally:
                    # Mindestens eine Sekunde Abstand zwischen den Befehlen.
                    self._next_send = time.monotonic() + 1
        finally:
            # Only clear this caller's queue slot if cancelled while waiting.
            if queued:
                self._waiting = False
