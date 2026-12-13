import re
import struct
from dataclasses import dataclass

from device.controller import (
    ID_SET_SETTINGS,
    ID_TRIGGER_HAPTIC_CMD,
    ID_TRIGGER_HAPTIC_PULSE,
    ID_TRIGGER_RUMBLE_CMD,
)

NAMES = {ID_SET_SETTINGS: "settings", ID_TRIGGER_HAPTIC_PULSE: "pulse", ID_TRIGGER_HAPTIC_CMD: "haptic",
         ID_TRIGGER_RUMBLE_CMD: "rumble"}
HAPTIC_KINDS = {0: "off", 1: "tick", 2: "click", 3: "tone", 4: "rumble", 5: "noise", 6: "script", 7: "sweep"}

TRACE_DATA = re.compile(rb"d=\{([0-9a-fx,]+)\}")
TRACE_TIME = re.compile(rb" (\d+\.\d+): ")


@dataclass(frozen=True)
class Rumble:
    kind: int
    intensity: int
    left: int
    right: int
    left_gain: int
    right_gain: int


def parse_trace_line(line: bytes) -> tuple[float | None, bytes] | None:
    """A kernel trace line of the probe: (its monotonic timestamp, the command bytes after the report id)."""
    data = TRACE_DATA.search(line)
    if not data:
        return None
    stamp = TRACE_TIME.search(line)
    command = bytes(int(b, 16) for b in data.group(1).split(b","))
    return (float(stamp.group(1)) if stamp else None), command


def rumble(command: bytes) -> Rumble | None:
    if len(command) < 11 or command[0] != ID_TRIGGER_RUMBLE_CMD:
        return None
    return Rumble(*struct.unpack("<BHHHbb", command[2:11]))


def describe(command: bytes) -> str | None:
    if len(command) < 2 or command[0] not in NAMES:
        return None
    cmd, payload = command[0], command[2:2 + command[1]]
    name = NAMES[cmd]
    if cmd == ID_TRIGGER_RUMBLE_CMD and len(payload) >= 9:
        r = Rumble(*struct.unpack("<BHHHbb", payload[:9]))
        return (f"{name} left={r.left} right={r.right} intensity={r.intensity} "
                f"gain={r.left_gain}/{r.right_gain} type={r.kind}")
    if cmd == ID_TRIGGER_HAPTIC_CMD and len(payload) >= 8:
        side, kind, ui, gain, freq, duration = struct.unpack("<BBBbHh", payload[:8])
        kind_name = HAPTIC_KINDS.get(kind, kind)
        return f"{name} side={side} {kind_name} freq={freq} dur={duration}ms gain={gain} ui={ui}"
    if cmd == ID_TRIGGER_HAPTIC_PULSE and len(payload) >= 7:
        side, on, off, repeat = struct.unpack("<BHHH", payload[:7])
        return f"{name} side={side} on={on}us off={off}us repeat={repeat}"
    if cmd == ID_SET_SETTINGS:
        pairs = [struct.unpack_from("<BH", payload, i) for i in range(0, len(payload) - 2, 3)]
        return f"{name} " + " ".join(f"{setting}={value}" for setting, value in pairs)
    return f"{name} raw={payload.hex()}"
