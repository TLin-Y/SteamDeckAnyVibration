import glob
import os
import struct
import subprocess
import threading
import time

SET_REPORT = ("21", "09")
COMMANDS = {0x8F: "pulse", 0xEA: "haptic", 0xEB: "rumble"}
HAPTIC_KINDS = {0: "off", 1: "tick", 2: "click", 3: "tone", 4: "rumble", 5: "noise", 6: "script", 7: "sweep"}


def find_controller_usb():
    for d in glob.glob("/sys/bus/usb/devices/*"):
        try:
            with open(d + "/idVendor") as v, open(d + "/idProduct") as p:
                if v.read().strip() != "28de" or p.read().strip() != "1205":
                    continue
            with open(d + "/busnum") as b, open(d + "/devnum") as n:
                return int(b.read()), int(n.read())
        except OSError:
            pass
    raise RuntimeError("Steam Deck controller not found on USB")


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


class RumbleCapture:
    def __init__(self, log_file):
        self.log_file = log_file
        self.thread = None
        self.stopping = threading.Event()
        self.show_all = False
        self.error = None

    @property
    def running(self):
        return self.thread is not None and self.thread.is_alive()

    def start(self, show_all=False):
        if self.running:
            return
        subprocess.run(["modprobe", "usbmon"], check=True, capture_output=True)
        bus, dev = find_controller_usb()
        path = f"/sys/kernel/debug/usb/usbmon/{bus}u"
        if not os.path.exists(path):
            raise RuntimeError(f"{path} is missing")
        self.show_all = show_all
        self.error = None
        self.stopping.clear()
        self.thread = threading.Thread(target=self._run, args=(path, f":{bus}:{dev:03d}:"), daemon=True)
        self.thread.start()

    def stop(self):
        self.stopping.set()
        if self.thread:
            self.thread.join(timeout=2)
        self.thread = None

    def _run(self, path, device):
        start = time.monotonic()
        try:
            with open(path) as mon, open(self.log_file, "w", buffering=1) as log:
                os.chmod(self.log_file, 0o644)
                log.write(f"Capture started, device {device.strip(':')}\n")
                for line in mon:
                    if self.stopping.is_set():
                        break
                    out = self._format(line.split(), device)
                    if out:
                        log.write(f"{time.monotonic() - start:9.3f} {out}\n")
                log.write("Capture stopped\n")
        except Exception as e:
            self.error = f"{type(e).__name__}: {e}"

    def _format(self, f, device):
        if len(f) < 4 or f[2] != "S" or device not in f[3] or f[3].startswith("Ii"):
            return None
        try:
            data = bytes.fromhex("".join(f[f.index("=") + 1:])) if "=" in f else b""
        except ValueError:
            data = b""
        if f[3].startswith("Co") and tuple(f[5:7]) == SET_REPORT and len(data) >= 2 and data[0] in COMMANDS:
            return decode(data)
        if self.show_all:
            return "other " + " ".join(f[3:])
        return None
