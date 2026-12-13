import collections
import math
import os
import select
import struct
import threading
import time

from haptics import Controller, find_control_interface
from storage import RotatingFile

SERIES_INPUT = 0
SERIES_OUTPUT = 1
SERIES_MEASURED = 2
TIMELINE_MAX_POINTS = 20000
TIMELINE_FILE_MAX_BYTES = 12 * 1024 * 1024
SERIES_NAMES = {SERIES_INPUT: "game_input_db", SERIES_OUTPUT: "plugin_output_db", SERIES_MEASURED: "measured_db"}
SIDE_NAMES = {-1: "", 0: "right", 1: "left"}

REPORT_TYPE_DECK_STATE = 0x09
ACCEL_OFFSET = 24
ONE_G = 16384
BASELINE_ALPHA = 0.02
SAMPLES_PER_POINT = 5
MEASURE_FLOOR_DB = -80
FROZEN_REPORTS = 125
WAKE_RETRY_S = 3
ID_SET_SETTINGS = 0x87
SETTING_IMU_MODE = 48
IMU_SEND_RAW_ACCEL_AND_GYRO = 0x08 | 0x10


def strength_db(strength):
    return round(20 * math.log10(strength / 0xFFFF), 1) if strength else None


class Timeline:
    def __init__(self, path):
        self.points = collections.deque(maxlen=TIMELINE_MAX_POINTS)
        self.pending = []
        self.lock = threading.Lock()
        self.file = RotatingFile(path, TIMELINE_FILE_MAX_BYTES, "time,series,side,value\n")

    def add(self, series, side, value, t=None):
        point = (time.monotonic() if t is None else t, series, side, value)
        with self.lock:
            self.points.append(point)
            self.pending.append(point)

    def since(self, t):
        with self.lock:
            out = []
            for point in reversed(self.points):
                if point[0] <= t:
                    break
                out.append(point)
        out.reverse()
        return out

    def flush(self):
        with self.lock:
            batch, self.pending = self.pending, []
        if not batch:
            return
        to_wall = time.time() - time.monotonic()
        self.file.write("".join(
            f"{t + to_wall:.3f},{SERIES_NAMES[s]},{SIDE_NAMES[side]},{'' if v is None else v}\n" for t, s, side, v in batch))

class MotionMeter:
    def __init__(self, timeline, log):
        self.timeline = timeline
        self.log = log
        self.thread = None
        self.stopping = threading.Event()
        self.error = None
        self.last_wake = 0.0

    def _wake_sensor(self):
        if time.monotonic() - self.last_wake < WAKE_RETRY_S:
            return
        self.last_wake = time.monotonic()
        try:
            Controller()._send(ID_SET_SETTINGS, struct.pack("<BH", SETTING_IMU_MODE, IMU_SEND_RAW_ACCEL_AND_GYRO))
            self.log.info("Motion sensor data was off; switched it on")
        except Exception:
            self.log.exception("Could not switch the motion sensor on")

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
        last_accel = None
        same_reports = 0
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
                same_reports = same_reports + 1 if accel == last_accel else 0
                last_accel = accel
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
                    frozen = same_reports >= FROZEN_REPORTS
                    if same_reports >= SAMPLES_PER_POINT or rms == 0:
                        self.timeline.add(SERIES_MEASURED, -1, None)
                    else:
                        self.timeline.add(SERIES_MEASURED, -1, round(max(20 * math.log10(rms / ONE_G), MEASURE_FLOOR_DB), 1))
                    if frozen:
                        self._wake_sensor()
                    sum_sq, count = 0.0, 0
        except Exception as e:
            self.error = f"{type(e).__name__}: {e}"
            self.log.exception("Motion meter failed")
        finally:
            os.close(fd)
            self.log.info("Motion meter stopped")
