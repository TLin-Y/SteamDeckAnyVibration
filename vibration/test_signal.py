import asyncio
import contextlib
import logging

from device.controller import HAPTIC_SWEEP, LEFT, RIGHT, SIDES, ControllerHandle
from vibration.timeline import OUTPUT, Timeline

SIDES_BY_NAME = {"right": (RIGHT,), "left": (LEFT,), "both": SIDES}
RUMBLE_REFRESH_S = 0.05


class TestSignal:
    def __init__(self, controller: ControllerHandle, timeline: Timeline, log: logging.Logger) -> None:
        self.controller = controller
        self.timeline = timeline
        self.log = log
        self._rumble: asyncio.Task | None = None

    async def play(self, s: dict) -> None:
        await self.stop()
        controller = self.controller.get()
        mode, sides, duration_ms = s["mode"], SIDES_BY_NAME[s["side"]], int(s["duration_ms"])
        if mode == "rumble":
            self._rumble = asyncio.create_task(self._hold_rumble(s, duration_ms))
            return
        loop = asyncio.get_running_loop()
        for side in sides:
            if mode == "pulse":
                period_us = max(int(s["on_us"]) + int(s["off_us"]), 1)
                controller.pulse(side, s["on_us"], s["off_us"], duration_ms * 1000 // period_us)
            elif mode == "sweep":
                controller.haptic(side, HAPTIC_SWEEP, duration_ms=duration_ms, gain_db=s["gain_db"],
                                  sweep_start=s["sweep_start"], sweep_end=s["sweep_end"])
            else:
                controller.tone(side, s["freq"], duration_ms, s["gain_db"], s["lfo_freq"], s["lfo_depth"])
                self.timeline.add(OUTPUT, side, int(s["gain_db"]))
                loop.call_later(duration_ms / 1000, self.timeline.add, OUTPUT, side, None)

    async def _hold_rumble(self, s: dict, duration_ms: int) -> None:
        controller = self.controller.get()
        low = int(s["rumble_low"]) * 0xFFFF // 100
        high = int(s["rumble_high"]) * 0xFFFF // 100
        gain = int(s["gain_db"])
        loop = asyncio.get_running_loop()
        end = loop.time() + duration_ms / 1000
        try:
            while loop.time() < end:
                controller.rumble(low, high, gain, gain)
                await asyncio.sleep(RUMBLE_REFRESH_S)
        finally:
            with contextlib.suppress(OSError):
                controller.rumble(0, 0)

    async def stop(self) -> None:
        if self._rumble and not self._rumble.done():
            self._rumble.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._rumble
        self._rumble = None
        self.controller.stop()
