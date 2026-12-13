import logging
import math
import os
import select
import struct
import time

from device.controller import ControllerHandle, find_control_interface
from utils.worker import Worker
from vibration.timeline import MEASURED, NO_SIDE, Timeline

REPORT_TYPE_DECK_STATE = 0x09
ACCEL_OFFSET = 24
ONE_G = 16384
BASELINE_ALPHA = 0.02
SAMPLES_PER_POINT = 5
FLOOR_DB = -80
# A real sensor never repeats an identical reading: 125 reports (0.5 s) means Steam switched it off.
FROZEN_REPORTS = 125
WAKE_RETRY_S = 3
POLL_S = 0.5


class VibrationLevel:
    """Accelerometer samples in, vibration level (dB re 1 g) out: `add` returns True when a new `value` is
    ready, every SAMPLES_PER_POINT samples. The value is None while the sensor is frozen."""

    def __init__(self) -> None:
        self.baseline: list[float] | None = None
        self.last: tuple[int, int, int] | None = None
        self.repeats = 0
        self.sum_sq = 0.0
        self.count = 0
        self.value: float | None = None

    @property
    def frozen(self) -> bool:
        return self.repeats >= FROZEN_REPORTS

    def add(self, accel: tuple[int, int, int]) -> bool:
        self.repeats = self.repeats + 1 if accel == self.last else 0
        self.last = accel
        if self.baseline is None:
            self.baseline = list(accel)
            return False
        for axis in range(3):
            deviation = accel[axis] - self.baseline[axis]
            self.baseline[axis] += BASELINE_ALPHA * deviation
            self.sum_sq += deviation * deviation
        self.count += 1
        if self.count < SAMPLES_PER_POINT:
            return False
        rms = math.sqrt(self.sum_sq / self.count)
        self.sum_sq, self.count = 0.0, 0
        frozen = self.repeats >= SAMPLES_PER_POINT or rms == 0
        self.value = None if frozen else round(max(20 * math.log10(rms / ONE_G), FLOOR_DB), 1)
        return True


class MotionMeter(Worker):
    def __init__(self, timeline: Timeline, controller: ControllerHandle, log: logging.Logger) -> None:
        super().__init__("motion meter", log)
        self.timeline = timeline
        self.controller = controller
        self.last_wake = 0.0

    def run(self) -> None:
        fd = os.open(find_control_interface(), os.O_RDONLY | os.O_NONBLOCK)
        self.log.info("Motion meter running")
        level = VibrationLevel()
        try:
            while not self.stopping.is_set():
                if not select.select([fd], [], [], POLL_S)[0]:
                    continue
                try:
                    report = os.read(fd, 64)
                except BlockingIOError:
                    continue
                if len(report) < ACCEL_OFFSET + 6 or report[2] != REPORT_TYPE_DECK_STATE:
                    continue
                if level.add(struct.unpack_from("<hhh", report, ACCEL_OFFSET)):
                    self.timeline.add(MEASURED, NO_SIDE, level.value)
                if level.frozen:
                    self._wake_sensor()
        finally:
            os.close(fd)
            self.log.info("Motion meter stopped")

    def _wake_sensor(self) -> None:
        if time.monotonic() - self.last_wake < WAKE_RETRY_S:
            return
        self.last_wake = time.monotonic()
        try:
            self.controller.get().enable_motion_sensor()
            self.log.info("Motion sensor data was off; switched it on")
        except OSError:
            self.controller.reset()
            self.log.exception("Could not switch the motion sensor on")
