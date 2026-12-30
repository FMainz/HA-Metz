"""Transition timing for a Metz TV. All timestamps are monotonic seconds."""
from __future__ import annotations

import asyncio
from typing import Literal

PowerPhase = Literal["unknown", "off", "turning_on", "on", "turning_off"]


async def ping(host: str) -> bool | None:
    """Return None if the system has no usable ping command."""
    try:
        proc = await asyncio.create_subprocess_exec(
            "ping", "-n", "-c", "1", "-W", "1", host,
            stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL,
        )
    except OSError:
        return None
    try:
        code = await asyncio.wait_for(proc.wait(), 2)
    except TimeoutError:
        return None
    finally:
        if proc.returncode is None:
            proc.kill()
            await proc.wait()
    return {0: True, 1: False}.get(code)


class Shutdown:
    def __init__(self, now: float) -> None:
        self.started = now
        self.silent_since: float | None = None
        self.pending = False

    def ready(self, now: float, reachable: bool | None) -> bool:
        # The Topas can briefly respond again during shutdown. Each reply restarts
        # the 10-second silence window before we consider sending WoL.
        if reachable:
            self.silent_since = None
            return False
        if self.silent_since is None:
            self.silent_since = now
        delay = 30 if reachable is None else 10
        return now - self.silent_since >= delay
