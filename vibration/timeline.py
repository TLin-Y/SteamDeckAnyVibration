import collections
import math
import threading
import time
from pathlib import Path

from device.controller import LEFT, RIGHT
from utils.rotating_file import RotatingFile

INPUT = 0
OUTPUT = 1
MEASURED = 2
NO_SIDE = -1

MAX_POINTS = 20000
FILE_MAX_BYTES = 12 * 1024 * 1024
SERIES_NAMES = {INPUT: "game_input_db", OUTPUT: "plugin_output_db", MEASURED: "measured_db"}
SIDE_NAMES = {NO_SIDE: "", RIGHT: "right", LEFT: "left"}

Point = tuple[float, int, int, float | None]


def strength_db(strength: int) -> float | None:
    return round(20 * math.log10(strength / 0xFFFF), 1) if strength else None


class Timeline:
    """Points kept in memory for the chart and appended to a CSV file by `flush` (monotonic time in memory,
    wall-clock time in the file)."""

    def __init__(self, path: Path) -> None:
        self.points: collections.deque[Point] = collections.deque(maxlen=MAX_POINTS)
        self.pending: list[Point] = []
        self.file = RotatingFile(path, FILE_MAX_BYTES, "time,series,side,value\n")
        self._lock = threading.Lock()

    def add(self, series: int, side: int, value: float | None) -> None:
        point = (time.monotonic(), series, side, value)
        with self._lock:
            self.points.append(point)
            self.pending.append(point)

    def since(self, t: float, series: int | None = None, until: float | None = None) -> list[Point]:
        with self._lock:
            out = []
            for point in reversed(self.points):
                if point[0] <= t:
                    break
                out.append(point)
        out.reverse()
        return [p for p in out if (series is None or p[1] == series) and (until is None or p[0] <= until)]

    def measured(self, start: float, end: float) -> list[float]:
        return [p[3] for p in self.since(start, MEASURED, end) if p[3] is not None]

    def flush(self) -> None:
        with self._lock:
            batch, self.pending = self.pending, []
        if not batch:
            return
        to_wall = time.time() - time.monotonic()
        self.file.write("".join(
            f"{t + to_wall:.3f},{SERIES_NAMES[s]},{SIDE_NAMES[side]},{'' if v is None else v}\n"
            for t, s, side, v in batch))
