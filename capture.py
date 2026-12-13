import logging
import os
import re
import select
import struct
import threading
import time

from storage import RotatingFile

TRACING = "/sys/kernel/tracing"
GROUP = "anyvibration"
EVENT = "hidreq"
INSTANCE = f"{TRACING}/instances/{GROUP}"
PROBE = f"p:{GROUP}/{EVENT} __hid_hw_raw_request rtype=%r8:u32 cmd=+1(%dx):u8 d=+1(%dx):x8[11]"
HID_FEATURE_REPORT = 2
FILTER = f"(cmd == 0xeb || cmd == 0xea || cmd == 0x8f) && rtype == {HID_FEATURE_REPORT}"
POLL_MS = 500
RESTART_DELAYS_S = (1, 2, 5, 10, 30)
CAPTURE_LOG_MAX_BYTES = 4 * 1024 * 1024
TRACE_BUFFER_KB_PER_CPU = 32

COMMANDS = {0x8F: "pulse", 0xEA: "haptic", 0xEB: "rumble"}
HAPTIC_KINDS = {0: "off", 1: "tick", 2: "click", 3: "tone", 4: "rumble", 5: "noise", 6: "script", 7: "sweep"}
DATA = re.compile(rb"d=\{([0-9a-fx,]+)\}")
TIMESTAMP = re.compile(rb" (\d+\.\d+): ")

log = logging.getLogger("AnyVibration")


def _clock():
    now = time.time()
    return time.strftime("%H:%M:%S", time.localtime(now)) + f".{int(now % 1 * 1000):03d}"


def decode(data):
    cmd, length = data[0], data[1]
    p = data[2:2 + length]
    name = COMMANDS[cmd]
    if cmd == 0xEB and len(p) >= 9:
        kind, intensity, left, right, lg, rg = struct.unpack("<BHHHbb", p[:9])
        return f"{name} left={left} right={right} intensity={intensity} gain={lg}/{rg} type={kind}"
    if cmd == 0xEA and len(p) >= 8:
        side, kind, ui, gain, freq, dur = struct.unpack("<BBBbHh", p[:8])
        return f"{name} side={side} {HAPTIC_KINDS.get(kind, kind)} freq={freq} dur={dur}ms gain={gain} ui={ui}"
    if cmd == 0x8F and len(p) >= 7:
        side, on, off, rep = struct.unpack("<BHHH", p[:7])
        return f"{name} side={side} on={on}us off={off}us repeat={rep}"
    return f"{name} raw={p.hex()}"


def _write(path, text, append=False):
    fd = os.open(path, os.O_WRONLY | (os.O_APPEND if append else os.O_TRUNC))
    try:
        os.write(fd, text.encode())
    finally:
        os.close(fd)


def _remove_probe():
    enable = f"{INSTANCE}/events/{GROUP}/{EVENT}/enable"
    if os.path.exists(enable):
        _write(enable, "0")
    if os.path.isdir(INSTANCE):
        os.rmdir(INSTANCE)
    with open(f"{TRACING}/kprobe_events") as f:
        if f"{GROUP}/{EVENT}" in f.read():
            _write(f"{TRACING}/kprobe_events", f"-:{GROUP}/{EVENT}\n", append=True)


def _install_probe():
    _remove_probe()
    _write(f"{TRACING}/kprobe_events", PROBE + "\n", append=True)
    os.mkdir(INSTANCE)
    _write(f"{INSTANCE}/trace_clock", "mono")
    _write(f"{INSTANCE}/buffer_size_kb", str(TRACE_BUFFER_KB_PER_CPU))
    _write(f"{INSTANCE}/events/{GROUP}/{EVENT}/filter", FILTER)
    _write(f"{INSTANCE}/events/{GROUP}/{EVENT}/enable", "1")


class RumbleCapture:
    def __init__(self, log_file):
        self.capture_log = RotatingFile(log_file, CAPTURE_LOG_MAX_BYTES)
        self.thread = None
        self.stopping = threading.Event()
        self.logging = False
        self.on_rumble = None
        self.error = None
        self.stats = Stats()

    @property
    def running(self):
        return self.thread is not None and self.thread.is_alive()

    def start(self):
        if self.running:
            return
        self.error = None
        self.stopping.clear()
        self.stats = Stats()
        self.thread = threading.Thread(target=self._supervise, name="AnyVibration capture", daemon=True)
        self.thread.start()

    def stop(self):
        self.stopping.set()
        if self.thread:
            self.thread.join(timeout=2)
        self.thread = None

    def _supervise(self):
        failures = 0
        while not self.stopping.is_set():
            started = time.monotonic()
            try:
                self._run()
                self.error = None
            except Exception as e:
                self.error = f"{type(e).__name__}: {e}"
                log.exception("Capture failed")
            if self.stopping.is_set():
                break
            failures = 0 if time.monotonic() - started > 60 else failures + 1
            delay = RESTART_DELAYS_S[min(failures, len(RESTART_DELAYS_S) - 1)]
            log.warning("Capture restarting in %d s", delay)
            self.stopping.wait(delay)

    def _run(self):
        _install_probe()
        fd = os.open(f"{INSTANCE}/trace_pipe", os.O_RDONLY | os.O_NONBLOCK)
        try:
            log.info("Capture running (kernel probe on %s)", PROBE.split()[1])
            poller = select.poll()
            poller.register(fd, select.POLLIN)
            if self.logging:
                self.capture_log.write(f"{_clock()} capture started\n")
            pending = b""
            while not self.stopping.is_set():
                if not poller.poll(POLL_MS):
                    continue
                try:
                    pending += os.read(fd, 65536)
                except BlockingIOError:
                    continue
                *lines, pending = pending.split(b"\n")
                for line in lines:
                    out = self._handle(line)
                    if out and self.logging:
                        self.capture_log.write(f"{_clock()} {out}\n")
        finally:
            os.close(fd)
            _remove_probe()

    def _handle(self, line):
        match = DATA.search(line)
        if not match:
            return None
        data = bytes(int(b, 16) for b in match.group(1).split(b","))
        if len(data) < 2 or data[0] not in COMMANDS:
            return None
        if data[0] == 0xEB and data[1] >= 9 and self.on_rumble:
            game_rumble = self.on_rumble(*struct.unpack("<BHHHbb", data[2:11]))
            if game_rumble:
                self._count_rumble(line)
        return decode(data)

    def _count_rumble(self, line):
        match = TIMESTAMP.search(line)
        lag_ms = (time.monotonic() - float(match.group(1))) * 1000 if match else None
        self.stats.add_rumble(lag_ms)


def _rss_mb():
    with open("/proc/self/status") as f:
        for line in f:
            if line.startswith("VmRSS:"):
                return int(line.split()[1]) / 1024
    return 0.0


class Stats:
    def __init__(self):
        self.started = time.monotonic()
        self.cpu_started = time.process_time()
        self.rumbles = 0
        self.lag_last_ms = self.lag_max_ms = self.lag_sum_ms = 0.0
        self.lag_count = 0

    def add_rumble(self, lag_ms):
        self.rumbles += 1
        if lag_ms is not None:
            self.lag_last_ms = lag_ms
            self.lag_max_ms = max(self.lag_max_ms, lag_ms)
            self.lag_sum_ms += lag_ms
            self.lag_count += 1

    def snapshot(self):
        wall = time.monotonic() - self.started
        cpu = time.process_time() - self.cpu_started
        return {
            "wall_s": round(wall, 1),
            "cpu_s": round(cpu, 3),
            "cpu_percent": round(100 * cpu / wall, 3) if wall > 0 else 0.0,
            "rss_mb": round(_rss_mb(), 1),
            "game_rumbles": self.rumbles,
            "lag_last_ms": round(self.lag_last_ms, 3),
            "lag_avg_ms": round(self.lag_sum_ms / self.lag_count, 3) if self.lag_count else 0.0,
            "lag_max_ms": round(self.lag_max_ms, 3),
        }
