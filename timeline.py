import collections
import math
import os
import select
import struct
import threading
import time

from haptics import find_control_interface

SERIES_INPUT = 0
SERIES_OUTPUT = 1
SERIES_MEASURED = 2
TIMELINE_MAX_POINTS = 20000

REPORT_TYPE_DECK_STATE = 0x09
ACCEL_OFFSET = 24
ONE_G = 16384
BASELINE_ALPHA = 0.02
SAMPLES_PER_POINT = 5
MEASURE_FLOOR_DB = -80


def strength_db(strength):
    return round(20 * math.log10(strength / 0xFFFF), 1) if strength else None


class Timeline:
    def __init__(self):
        self.points = collections.deque(maxlen=TIMELINE_MAX_POINTS)
        self.lock = threading.Lock()

    def add(self, series, side, value, t=None):
        with self.lock:
            self.points.append((time.monotonic() if t is None else t, series, side, value))

    def since(self, t):
        with self.lock:
            out = []
            for point in reversed(self.points):
                if point[0] <= t:
                    break
                out.append(point)
        out.reverse()
        return out

    def snapshot(self):
        with self.lock:
            return list(self.points)


class MotionMeter:
    def __init__(self, timeline, log):
        self.timeline = timeline
        self.log = log
        self.thread = None
        self.stopping = threading.Event()
        self.error = None

    @property
    def running(self):
        return self.thread is not None and self.thread.is_alive()

    def start(self):
        if self.running:
            return
        self.error = None
        self.stopping.clear()
        self.thread = threading.Thread(target=self._run, name="AnyVibration motion meter", daemon=True)
        self.thread.start()

    def stop(self):
        self.stopping.set()
        if self.thread:
            self.thread.join(timeout=2)
        self.thread = None

    def _run(self):
        try:
            fd = os.open(find_control_interface(), os.O_RDONLY | os.O_NONBLOCK)
        except Exception as e:
            self.error = f"{type(e).__name__}: {e}"
            self.log.exception("Motion meter could not open the controller")
            return
        self.log.info("Motion meter running")
        baseline = None
        sum_sq, count = 0.0, 0
        try:
            while not self.stopping.is_set():
                ready, _, _ = select.select([fd], [], [], 0.5)
                if not ready:
                    continue
                try:
                    report = os.read(fd, 64)
                except BlockingIOError:
                    continue
                if len(report) < ACCEL_OFFSET + 6 or report[2] != REPORT_TYPE_DECK_STATE:
                    continue
                accel = struct.unpack_from("<hhh", report, ACCEL_OFFSET)
                if baseline is None:
                    baseline = list(accel)
                    continue
                for i in range(3):
                    deviation = accel[i] - baseline[i]
                    baseline[i] += BASELINE_ALPHA * deviation
                    sum_sq += deviation * deviation
                count += 1
                if count == SAMPLES_PER_POINT:
                    rms = math.sqrt(sum_sq / count)
                    db = 20 * math.log10(rms / ONE_G) if rms > 0 else MEASURE_FLOOR_DB
                    self.timeline.add(SERIES_MEASURED, -1, round(max(db, MEASURE_FLOOR_DB), 1))
                    sum_sq, count = 0.0, 0
        except Exception as e:
            self.error = f"{type(e).__name__}: {e}"
            self.log.exception("Motion meter failed")
        finally:
            os.close(fd)
            self.log.info("Motion meter stopped")
