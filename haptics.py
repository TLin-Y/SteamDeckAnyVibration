import fcntl
import glob
import os
import struct

VALVE_DECK_ID = "28DE:00001205"

ID_TRIGGER_HAPTIC_PULSE = 0x8F
ID_TRIGGER_HAPTIC_CMD = 0xEA
ID_TRIGGER_RUMBLE_CMD = 0xEB

HAPTIC_OFF = 0
HAPTIC_TONE = 3
HAPTIC_SWEEP = 7

SIDES = (0, 1)


class ControllerNotFound(Exception):
    pass


def find_control_interface():
    for node in sorted(glob.glob("/sys/class/hidraw/hidraw*")):
        with open(os.path.join(node, "device", "uevent")) as f:
            uevent = f.read()
        if VALVE_DECK_ID in uevent and "/input2" in uevent:
            return "/dev/" + os.path.basename(node)
    raise ControllerNotFound("Steam Deck controller not found")


def _hidiocsfeature(length):
    return (3 << 30) | (length << 16) | (ord("H") << 8) | 0x06


def _clamp(value, low, high):
    return max(low, min(high, int(value)))


class Controller:
    def __init__(self):
        self.path = find_control_interface()

    def _send(self, report_id, payload):
        report = b"\x00" + (bytes([report_id, len(payload)]) + payload).ljust(64, b"\x00")
        fd = os.open(self.path, os.O_RDWR)
        try:
            fcntl.ioctl(fd, _hidiocsfeature(len(report)), report)
        finally:
            os.close(fd)

    def haptic(self, side, kind, freq=0, duration_ms=0, gain_db=0, lfo_freq=0, lfo_depth=0,
               noise=0, sweep_start=0, sweep_end=0):
        payload = struct.pack(
            "<BBBbHhHHBBBHH",
            side, kind, 0, _clamp(gain_db, -127, 127),
            _clamp(freq, 0, 0xFFFF), _clamp(duration_ms, 0, 0x7FFF), _clamp(noise, 0, 0xFFFF),
            _clamp(lfo_freq, 0, 0xFFFF), _clamp(lfo_depth, 0, 0xFF), 0, 0,
            _clamp(sweep_start, 0, 0xFFFF), _clamp(sweep_end, 0, 0xFFFF),
        )
        self._send(ID_TRIGGER_HAPTIC_CMD, payload)

    def rumble(self, low, high, left_gain_db=0, right_gain_db=0, kind=0, intensity=0xFFFF):
        payload = struct.pack(
            "<BHHHbb", kind, _clamp(intensity, 0, 0xFFFF), _clamp(low, 0, 0xFFFF), _clamp(high, 0, 0xFFFF),
            _clamp(left_gain_db, -127, 127), _clamp(right_gain_db, -127, 127),
        )
        self._send(ID_TRIGGER_RUMBLE_CMD, payload)

    def pulse(self, side, on_us, off_us, repeat):
        payload = struct.pack("<BHHH", side, _clamp(on_us, 0, 0xFFFF), _clamp(off_us, 0, 0xFFFF),
                              _clamp(repeat, 0, 0xFFFF))
        self._send(ID_TRIGGER_HAPTIC_PULSE, payload)

    def stop(self):
        self.rumble(0, 0)
        for side in SIDES:
            self.haptic(side, HAPTIC_OFF)
            self.pulse(side, 0, 0, 0)
