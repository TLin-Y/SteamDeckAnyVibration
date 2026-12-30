import asyncio
import contextlib
import logging

from capture.commands import Rumble
from device.controller import HAPTIC_SWEEP, LEFT, RIGHT, RUMBLE_PLAIN, SIDES, ControllerHandle, scaled
from device.virtual_pad import VirtualPad
from vibration.pads import Pad
from vibration.timeline import OUTPUT, Timeline

SIDES_BY_NAME = {"right": (RIGHT,), "left": (LEFT,), "both": SIDES}
RUMBLE_REFRESH_S = 0.05
# Steam repeats the last rumble once more before it stops a pad.
PAD_SETTLE_S = 0.15


class TestSignal:
    def __init__(self, controller: ControllerHandle, timeline: Timeline, log: logging.Logger) -> None:
        self.controller = controller
        self.timeline = timeline
        self.log = log
        self._rumble: asyncio.Task | None = None
        self._lock = asyncio.Lock()

    async def play(self, s: dict) -> None:
        async with self._lock:
            await self._stop()
            self._play(s)

    def _play(self, s: dict) -> None:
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

    async def play_on_pad(self, s: dict, pad: Pad) -> None:
        """Plays at the gain itself, so the capture must leave this rumble alone."""
        gain_db = int(s["gain_db"])
        strong = scaled(int(s["rumble_low"]) * 0xFFFF // 100, gain_db)
        weak = scaled(int(s["rumble_high"]) * 0xFFFF // 100, gain_db)
        async with self._lock:
            await self._stop()
            output = VirtualPad(pad.index)
            pad.forced = False
            try:
                await asyncio.to_thread(output.play, strong, weak)
            except Exception:
                pad.forced = None
                raise
            self._rumble = asyncio.create_task(self._stop_pad(pad, output, int(s["duration_ms"])))

    async def _stop_pad(self, pad: Pad, output: VirtualPad, duration_ms: int) -> None:
        try:
            await asyncio.sleep(duration_ms / 1000)
        finally:
            output.close()
            await asyncio.sleep(PAD_SETTLE_S)
            pad.forced = None

    async def _hold_rumble(self, s: dict, duration_ms: int) -> None:
        controller = self.controller.get()
        low = int(s["rumble_low"]) * 0xFFFF // 100
        high = int(s["rumble_high"]) * 0xFFFF // 100
        test = controller.adjusted(Rumble(RUMBLE_PLAIN, 0xFFFF, low, high, 0, 0), int(s["gain_db"]))
        loop = asyncio.get_running_loop()
        end = loop.time() + duration_ms / 1000
        try:
            while loop.time() < end:
                controller.rumble(test.left, test.right, test.left_gain, test.right_gain)
                await asyncio.sleep(RUMBLE_REFRESH_S)
        finally:
            with contextlib.suppress(OSError):
                controller.rumble(0, 0)

    async def stop(self) -> None:
        async with self._lock:
            await self._stop()

    async def _stop(self) -> None:
        if self._rumble and not self._rumble.done():
            self._rumble.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._rumble
        self._rumble = None
        self.controller.stop()
