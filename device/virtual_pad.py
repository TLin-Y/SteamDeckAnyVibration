import fcntl
import os
import struct
import threading
from pathlib import Path

from device.controller import ControllerNotFound

# Steam gives games one of these per controller and passes its rumble on to the real one.
NAME_PREFIX = "Microsoft X-Box 360 pad "
EVIOCSFF = 0x40304580
EV_FF = 0x15
FF_RUMBLE = 0x50


def find_virtual_pad(index: int) -> Path:
    for node in Path("/sys/class/input").glob("event*"):
        try:
            if (node / "device" / "name").read_text().strip() == f"{NAME_PREFIX}{index}":
                return Path("/dev/input") / node.name
        except OSError:
            continue
    raise ControllerNotFound(f"Steam's virtual pad {index} not found")


class VirtualPad:
    """One rumble effect on a virtual pad. Steam plays the effect started last until any effect is stopped, and
    ignores the length."""

    def __init__(self, index: int) -> None:
        self.index = index
        self._fd: int | None = None
        self._effect = -1
        self._closed = False
        self._lock = threading.Lock()

    def play(self, strong: int, weak: int) -> None:
        with self._lock:
            if self._closed:
                return
            reopened = self._fd is None
            try:
                self._play(strong, weak)
            except OSError:
                # Steam often replaces its virtual pads, so an open one may be gone.
                if reopened:
                    raise
                self._play(strong, weak)

    def _play(self, strong: int, weak: int) -> None:
        if self._fd is None:
            self._fd = os.open(find_virtual_pad(self.index), os.O_RDWR | os.O_NONBLOCK)
        effect = bytearray(struct.pack("<Hh12xHH28x", FF_RUMBLE, self._effect, strong, weak))
        try:
            fcntl.ioctl(self._fd, EVIOCSFF, effect)
            self._effect = struct.unpack_from("<h", effect, 2)[0]
            self._start(1)
        except OSError:
            self._close()
            raise

    def stop(self) -> None:
        with self._lock:
            if self._fd is None or self._effect < 0:
                return
            try:
                self._start(0)
            except OSError:
                self._close()

    def close(self) -> None:
        with self._lock:
            self._closed = True
            self._close()

    def _start(self, value: int) -> None:
        os.write(self._fd, struct.pack("<qqHHi", 0, 0, EV_FF, self._effect, value))

    def _close(self) -> None:
        if self._fd is not None:
            os.close(self._fd)
        self._fd, self._effect = None, -1
