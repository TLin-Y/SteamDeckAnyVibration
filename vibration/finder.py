import asyncio
import logging
import statistics
import time

from device.controller import SIDES, ControllerHandle
from device.motion_meter import MotionMeter
from vibration.timeline import Timeline

MIN_HZ = 40
MAX_HZ = 300
COARSE_STEP_HZ = 10
FINE_STEP_HZ = 5
FINE_SPAN_HZ = 10
FINE_REPEATS = 2
TONE_MS = 600
SETTLE_S = 0.25
GAP_S = 0.35
WARMUP_S = 0.5


def fine_frequencies(peak: int) -> list[int]:
    span = range(peak - FINE_SPAN_HZ, peak + FINE_SPAN_HZ + 1, FINE_STEP_HZ)
    return [f for f in span if MIN_HZ <= f <= MAX_HZ]


def best_frequency(curve: dict[int, float]) -> int:
    """Vertex of a parabola through the loudest point and its 5 Hz neighbours, rounded to 5 Hz, so a single
    noisy reading cannot decide the result."""
    peak = max(curve, key=curve.__getitem__)
    best = float(peak)
    left, right = curve.get(peak - FINE_STEP_HZ), curve.get(peak + FINE_STEP_HZ)
    if left is not None and right is not None:
        curvature = left - 2 * curve[peak] + right
        if curvature < 0:
            best = peak + FINE_STEP_HZ * (left - right) / (2 * curvature)
    return int(FINE_STEP_HZ * round(best / FINE_STEP_HZ))


class FrequencyFinder:
    """Plays a tone at each frequency with the Deck still on a desk and measures it with the motion sensor:
    a coarse sweep first, then a finer one around the strongest frequency."""

    def __init__(self, controller: ControllerHandle, timeline: Timeline, meter: MotionMeter,
                 log: logging.Logger) -> None:
        self.controller = controller
        self.timeline = timeline
        self.meter = meter
        self.log = log
        self.status: dict = {"state": "idle"}
        self._task: asyncio.Task | None = None

    @property
    def running(self) -> bool:
        return self._task is not None and not self._task.done()

    def start(self) -> None:
        coarse = list(range(MIN_HZ, MAX_HZ + 1, COARSE_STEP_HZ))
        fine_tones = FINE_REPEATS * (2 * FINE_SPAN_HZ // FINE_STEP_HZ + 1)
        self.status = {"state": "running", "done": 0, "total": len(coarse) + fine_tones,
                       "frequency": None, "results": [], "best": None, "error": None}
        self._task = asyncio.create_task(self._run(coarse))

    def cancel(self) -> None:
        if self.running:
            self._task.cancel()

    async def _measure(self, freq: int) -> float | None:
        self.status["frequency"] = freq
        controller = self.controller.get()
        for side in SIDES:
            controller.tone(side, freq, TONE_MS, 0)
        started = time.monotonic()
        await asyncio.sleep(TONE_MS / 1000)
        values = self.timeline.measured(started + SETTLE_S, started + TONE_MS / 1000)
        await asyncio.sleep(GAP_S)
        self.status["done"] += 1
        return statistics.median(values) if values else None

    async def _run(self, coarse: list[int]) -> None:
        was_measuring = self.meter.running
        self.meter.start()
        readings: dict[int, list[float]] = {}
        try:
            await asyncio.sleep(WARMUP_S)
            for freq in coarse:
                readings.setdefault(freq, []).append(await self._measure(freq))
            measured = {f: v[0] for f, v in readings.items() if v[0] is not None}
            if not measured:
                raise RuntimeError("The motion sensor gave no readings")
            for _ in range(FINE_REPEATS):
                for freq in fine_frequencies(max(measured, key=measured.__getitem__)):
                    readings.setdefault(freq, []).append(await self._measure(freq))
            curve = {f: statistics.median(good) for f, values in readings.items()
                     if (good := [v for v in values if v is not None])}
            best = best_frequency(curve)
            results = sorted([f, round(v, 1)] for f, v in curve.items())
            self.status.update(state="done", best=best, results=results)
            self.log.info("Find best frequency: %d Hz", best)
        except asyncio.CancelledError:
            self.status["state"] = "cancelled"
            self.controller.stop()
            raise
        except Exception as error:
            self.log.exception("Find best frequency failed")
            self.status.update(state="error", error=f"{type(error).__name__}: {error}")
        finally:
            if not was_measuring:
                self.meter.stop()
