import math
import os
import threading
import zlib
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from device.controller import ControllerNotFound, find_hidraw

CAPTURED_BYTES = 12
# Switch Pro Controller: report id and packet counter, then four bytes per side.
SWITCH_SIDES = (2, 6)
SWITCH_LOW_ZERO = 0x40
STRENGTH_MAX = 100
# The strength scale is logarithmic with three slopes: (first step, steps per doubling).
SLOPES = ((32, 32), (16, 16), (0, 4))


def _step_to_log2(step: float) -> float:
    log2, top = 0.0, STRENGTH_MAX
    for first, per_doubling in SLOPES:
        if step >= first:
            return log2 - (top - step) / per_doubling
        log2 -= (top - first) / per_doubling
        top = first
    return log2


def _log2_to_step(log2: float) -> int:
    top = STRENGTH_MAX
    for first, per_doubling in SLOPES:
        step = top + log2 * per_doubling
        if step >= first:
            return min(round(step), STRENGTH_MAX)
        log2 += (top - first) / per_doubling
        top = first
    return 0


def scaled_step(step: int, gain_db: int) -> int:
    return max(1, _log2_to_step(_step_to_log2(step) + gain_db / (20 * math.log10(2)))) if step else 0


def scaled_switch_report(report: bytes, gain_db: int) -> bytes:
    """Changes both strengths of each side and keeps the frequencies."""
    out = bytearray(report)
    for at in SWITCH_SIDES:
        if report[at + 3] < SWITCH_LOW_ZERO:
            continue
        high = scaled_step(report[at + 1] >> 1, gain_db)
        low = scaled_step((report[at + 3] - SWITCH_LOW_ZERO) * 2 + (report[at + 2] >> 7), gain_db)
        out[at + 1] = high << 1 | report[at + 1] & 1
        out[at + 2] = (low & 1) << 7 | report[at + 2] & 0x7F
        out[at + 3] = SWITCH_LOW_ZERO + (low >> 1)
    return bytes(out)


# DualShock 4: a byte that says which parts of the report count, and after it the weak and strong motor.
# Bluetooth starts it two bytes later and ends with a checksum.
DUALSHOCK_USB_FLAGS = 1
DUALSHOCK_BLUETOOTH_FLAGS = 3
DUALSHOCK_RUMBLE_FLAG = 0x01
BLUETOOTH_OUTPUT = b"\xa2"


def scaled_dualshock_usb_report(report: bytes, gain_db: int, flags: int = DUALSHOCK_USB_FLAGS) -> bytes:
    """Changes both motors and leaves the light as it is."""
    if not report[flags] & DUALSHOCK_RUMBLE_FLAG:
        return report
    out = bytearray(report)
    for at in (flags + 3, flags + 4):
        if out[at]:
            out[at] = max(1, min(0xFF, round(out[at] * 10 ** (gain_db / 20))))
    if out == report:
        return report
    out[flags] = DUALSHOCK_RUMBLE_FLAG
    return bytes(out)


def scaled_dualshock_report(report: bytes, gain_db: int) -> bytes:
    out = scaled_dualshock_usb_report(report, gain_db, DUALSHOCK_BLUETOOTH_FLAGS)
    if out is report:
        return report
    return out[:-4] + zlib.crc32(BLUETOOTH_OUTPUT + out[:-4]).to_bytes(4, "little")


@dataclass(frozen=True)
class PadFormat:
    keys: tuple[str, ...]
    hidraw_ids: tuple[str, ...]
    report_id: int
    lengths: tuple[int, ...]
    scaled: Callable[[bytes, int], bytes]


DUALSHOCK_KEYS = ("054c:05c4", "054c:09cc")
FORMATS = (
    PadFormat(("057e:2009",), ("0000057E:00002009",), 0x10, (49, 64), scaled_switch_report),
    PadFormat(DUALSHOCK_KEYS, ("0003:0000054C:000005C4", "0003:0000054C:000009CC"), 0x05, (32,),
              scaled_dualshock_usb_report),
    PadFormat(DUALSHOCK_KEYS, ("0005:0000054C:000005C4", "0005:0000054C:000009CC"), 0x11, (78,),
              scaled_dualshock_report),
)


def formats_for(key: str) -> tuple[PadFormat, ...]:
    """One for each kind of connection."""
    return tuple(f for f in FORMATS if key in f.keys)


class DirectPad:
    def __init__(self, pad_format: PadFormat) -> None:
        self.format = pad_format
        self._fd: int | None = None
        self._closed = False
        self._lock = threading.Lock()

    def _path(self) -> Path | None:
        return next((path for hid in self.format.hidraw_ids if (path := find_hidraw(hid))), None)

    @property
    def available(self) -> bool:
        return self._path() is not None

    def write(self, report: bytes) -> None:
        with self._lock:
            if self._closed:
                return
            reopened = self._fd is None
            try:
                self._write(report)
            except OSError:
                if reopened:
                    raise
                self._write(report)

    def _write(self, report: bytes) -> None:
        if self._fd is None:
            path = self._path()
            if path is None:
                raise ControllerNotFound("The controller is not connected")
            self._fd = os.open(path, os.O_RDWR)
        try:
            os.write(self._fd, report)
        except OSError:
            self._close()
            raise

    def close(self) -> None:
        with self._lock:
            self._closed = True
            self._close()

    def _close(self) -> None:
        if self._fd is not None:
            os.close(self._fd)
        self._fd = None
