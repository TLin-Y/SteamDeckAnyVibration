import fcntl
import logging
import struct
from dataclasses import replace
from pathlib import Path

DECK_CONTROLLER_ID = "28DE:00001205"
CONTROL_INTERFACE = "/input2"
# InputPlumber's virtual Deck controller, which Steam sees on ArmadaOS handhelds.
VIRTUAL_DECK_ID = "28DE:000012F0"
DMI_PRODUCT = Path("/sys/class/dmi/id/product_name")
STEAM_DECK_PRODUCTS = ("Jupiter", "Galileo")
REPORT_SIZE = 64

ID_SET_SETTINGS = 0x87
ID_TRIGGER_HAPTIC_PULSE = 0x8F
ID_TRIGGER_HAPTIC_CMD = 0xEA
ID_TRIGGER_RUMBLE_CMD = 0xEB

HAPTIC_OFF = 0
HAPTIC_TONE = 3
HAPTIC_SWEEP = 7

RUMBLE_PLAIN = 0
RUMBLE_STEAM_GAME = 1

RIGHT = 0
LEFT = 1
SIDES = (RIGHT, LEFT)

SETTING_IMU_MODE = 48
IMU_RAW_ACCEL_AND_GYRO = 0x08 | 0x10


class ControllerNotFound(Exception):
    pass


def find_hidraw(*markers: str) -> Path | None:
    for node in sorted(Path("/sys/class/hidraw").glob("hidraw*")):
        try:
            uevent = (node / "device" / "uevent").read_text()
        except OSError:  # Disconnected meanwhile.
            continue
        if all(marker in uevent for marker in markers):
            return Path("/dev") / node.name
    return None


def is_steam_deck() -> bool:
    try:
        return DMI_PRODUCT.read_text().strip() in STEAM_DECK_PRODUCTS
    except OSError:
        return False


def find_control_interface() -> Path:
    path = find_hidraw(DECK_CONTROLLER_ID, CONTROL_INTERFACE)
    if path is None:
        raise ControllerNotFound("Steam Deck controller not found")
    return path


def _set_feature_request(length: int) -> int:
    return (3 << 30) | (length << 16) | (ord("H") << 8) | 0x06


def _clamp(value: float, low: int, high: int) -> int:
    return max(low, min(high, int(value)))


class Controller:
    tone_support = True
    motion_sensor = True

    def __init__(self, path: Path) -> None:
        self.path = path

    def send(self, report_id: int, payload: bytes) -> None:
        report = b"\x00" + (bytes([report_id, len(payload)]) + payload).ljust(REPORT_SIZE, b"\x00")
        with open(self.path, "rb+", buffering=0) as device:
            fcntl.ioctl(device, _set_feature_request(len(report)), report)

    def haptic(self, side: int, kind: int, freq: int = 0, duration_ms: int = 0, gain_db: int = 0,
               lfo_freq: int = 0, lfo_depth: int = 0, sweep_start: int = 0, sweep_end: int = 0) -> None:
        payload = struct.pack(
            "<BBBbHhHHBBBHH",
            side, kind, 0, _clamp(gain_db, -127, 127),
            _clamp(freq, 0, 0xFFFF), _clamp(duration_ms, 0, 0x7FFF), 0,
            _clamp(lfo_freq, 0, 0xFFFF), _clamp(lfo_depth, 0, 0xFF), 0, 0,
            _clamp(sweep_start, 0, 0xFFFF), _clamp(sweep_end, 0, 0xFFFF),
        )
        self.send(ID_TRIGGER_HAPTIC_CMD, payload)

    def tone(self, side: int, freq: int, duration_ms: int, gain_db: int,
             lfo_freq: int = 0, lfo_depth: int = 0) -> None:
        self.haptic(side, HAPTIC_TONE, freq=freq, duration_ms=duration_ms, gain_db=gain_db,
                    lfo_freq=lfo_freq, lfo_depth=lfo_depth)

    def rumble(self, left: int, right: int, left_gain_db: int = 0, right_gain_db: int = 0,
               kind: int = RUMBLE_PLAIN, intensity: int = 0xFFFF) -> None:
        payload = struct.pack(
            "<BHHHbb", kind, _clamp(intensity, 0, 0xFFFF), _clamp(left, 0, 0xFFFF), _clamp(right, 0, 0xFFFF),
            _clamp(left_gain_db, -127, 127), _clamp(right_gain_db, -127, 127),
        )
        self.send(ID_TRIGGER_RUMBLE_CMD, payload)

    def adjusted(self, event, gain_db: int):
        return replace(event, left_gain=_clamp(event.left_gain + gain_db, -127, 127),
                       right_gain=_clamp(event.right_gain + gain_db, -127, 127))

    def pulse(self, side: int, on_us: int, off_us: int, repeat: int) -> None:
        payload = struct.pack("<BHHH", side, _clamp(on_us, 0, 0xFFFF), _clamp(off_us, 0, 0xFFFF),
                              _clamp(repeat, 0, 0xFFFF))
        self.send(ID_TRIGGER_HAPTIC_PULSE, payload)

    def enable_motion_sensor(self) -> None:
        self.send(ID_SET_SETTINGS, struct.pack("<BH", SETTING_IMU_MODE, IMU_RAW_ACCEL_AND_GYRO))

    def stop(self) -> None:
        self.rumble(0, 0)
        for side in SIDES:
            self.haptic(side, HAPTIC_OFF)
            self.pulse(side, 0, 0, 0)


class VirtualDeckController(Controller):
    """InputPlumber passes only the two rumble strengths on to the real motor, so gain scales those."""

    tone_support = False
    motion_sensor = False

    def adjusted(self, event, gain_db: int):
        return replace(event, left=scaled(event.left, gain_db), right=scaled(event.right, gain_db),
                       left_gain=0, right_gain=0)

    def stop(self) -> None:
        self.rumble(0, 0)


def scaled(strength: int, gain_db: int) -> int:
    return _clamp(round(strength * 10 ** (gain_db / 20)), 1, 0xFFFF) if strength else 0


def open_controller() -> Controller:
    if path := find_hidraw(DECK_CONTROLLER_ID, CONTROL_INTERFACE):
        return Controller(path)
    if path := find_hidraw(VIRTUAL_DECK_ID):
        return VirtualDeckController(path)
    raise ControllerNotFound("No supported controller found")


class ControllerHandle:
    """Opens the controller on first use and again after any I/O error (it can move after suspend)."""

    def __init__(self, log: logging.Logger) -> None:
        self.log = log
        self._controller: Controller | None = None

    def get(self) -> Controller:
        if self._controller is None:
            self._controller = open_controller()
            self.log.info("%s found at %s", type(self._controller).__name__, self._controller.path)
        return self._controller

    def reset(self) -> None:
        self._controller = None

    def stop(self) -> None:
        if self._controller is None:
            return
        try:
            self._controller.stop()
        except OSError:
            self.log.exception("Stop failed")
            self.reset()
