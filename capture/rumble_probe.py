import logging
import platform
import time
from collections.abc import Callable
from pathlib import Path

from capture.commands import Rumble, describe, parse_trace_line, rumble
from capture.kprobe import controller_commands
from capture.trace_worker import TraceWorker
from utils.rotating_file import RotatingFile

LOG_MAX_BYTES = 4 * 1024 * 1024


def clock() -> str:
    now = time.time()
    return time.strftime("%H:%M:%S", time.localtime(now)) + f".{int(now % 1 * 1000):03d}"


def _rss_mb() -> float:
    with open("/proc/self/status") as f:
        for line in f:
            if line.startswith("VmRSS:"):
                return int(line.split()[1]) / 1024
    return 0.0


class Stats:
    def __init__(self) -> None:
        self.started = time.monotonic()
        self.cpu_started = time.process_time()
        self.rumbles = 0
        self.lags_ms: list[float] = []

    def add_rumble(self, lag_ms: float | None) -> None:
        self.rumbles += 1
        if lag_ms is not None:
            self.lags_ms.append(lag_ms)
            del self.lags_ms[:-1000]

    def snapshot(self) -> dict:
        wall = time.monotonic() - self.started
        cpu = time.process_time() - self.cpu_started
        lags = self.lags_ms
        return {
            "wall_s": round(wall, 1),
            "cpu_s": round(cpu, 3),
            "cpu_percent": round(100 * cpu / wall, 3) if wall > 0 else 0.0,
            "rss_mb": round(_rss_mb(), 1),
            "game_rumbles": self.rumbles,
            "lag_last_ms": round(lags[-1], 3) if lags else 0.0,
            "lag_avg_ms": round(sum(lags) / len(lags), 3) if lags else 0.0,
            "lag_max_ms": round(max(lags), 3) if lags else 0.0,
        }


class RumbleProbe(TraceWorker):
    """Watches the commands Steam sends to the controller through a kernel probe, calls `on_rumble` for each
    rumble command and, while `logging` is on, writes every command to the capture log."""

    def __init__(self, log_path: Path, on_rumble: Callable[[Rumble], bool], log: logging.Logger) -> None:
        super().__init__("capture", controller_commands(platform.machine()), log)
        self.capture_log = RotatingFile(log_path, LOG_MAX_BYTES)
        self.on_rumble = on_rumble
        self.logging = False
        self.stats = Stats()

    def start(self) -> None:
        if not self.running:
            self.stats = Stats()
        super().start()

    def handle_line(self, line: bytes) -> None:
        parsed = parse_trace_line(line)
        if parsed is None:
            return
        stamp, command = parsed
        event = rumble(command)
        if event is not None and self.on_rumble(event):
            self.stats.add_rumble((time.monotonic() - stamp) * 1000 if stamp is not None else None)
        if self.logging:
            text = describe(command)
            if text:
                self.capture_log.write(f"{clock()} {text}\n")
