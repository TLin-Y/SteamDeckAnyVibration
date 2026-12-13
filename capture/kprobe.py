import os
from pathlib import Path

from device.controller import (
    ID_TRIGGER_HAPTIC_CMD,
    ID_TRIGGER_HAPTIC_PULSE,
    ID_TRIGGER_RUMBLE_CMD,
)

TRACING = Path("/sys/kernel/tracing")
GROUP = "anyvibration"
EVENT = "hidreq"
INSTANCE = TRACING / "instances" / GROUP
EVENT_DIR = INSTANCE / "events" / GROUP / EVENT
FUNCTION = "__hid_hw_raw_request"
# x86-64 arguments: %dx = report buffer (report id first), %r8 = report type.
PROBE = f"p:{GROUP}/{EVENT} {FUNCTION} rtype=%r8:u32 cmd=+1(%dx):u8 d=+1(%dx):x8[11]"
HID_FEATURE_REPORT = 2
COMMANDS = (ID_TRIGGER_RUMBLE_CMD, ID_TRIGGER_HAPTIC_CMD, ID_TRIGGER_HAPTIC_PULSE)
FILTER = "(" + " || ".join(f"cmd == {c}" for c in COMMANDS) + f") && rtype == {HID_FEATURE_REPORT}"
BUFFER_KB_PER_CPU = 32


def _write(path: Path, text: str, append: bool = False) -> None:
    # Tracefs files reject the seek Python's append mode does on open, so write through a plain descriptor.
    fd = os.open(path, os.O_WRONLY | (os.O_APPEND if append else os.O_TRUNC))
    try:
        os.write(fd, text.encode())
    finally:
        os.close(fd)


def remove() -> None:
    if (EVENT_DIR / "enable").exists():
        _write(EVENT_DIR / "enable", "0")
    if INSTANCE.is_dir():
        INSTANCE.rmdir()
    if f"{GROUP}/{EVENT}" in (TRACING / "kprobe_events").read_text():
        _write(TRACING / "kprobe_events", f"-:{GROUP}/{EVENT}\n", append=True)


def install() -> Path:
    remove()
    _write(TRACING / "kprobe_events", PROBE + "\n", append=True)
    INSTANCE.mkdir()
    _write(INSTANCE / "trace_clock", "mono")
    _write(INSTANCE / "buffer_size_kb", str(BUFFER_KB_PER_CPU))
    _write(EVENT_DIR / "filter", FILTER)
    _write(EVENT_DIR / "enable", "1")
    return INSTANCE / "trace_pipe"
