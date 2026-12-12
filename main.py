import asyncio
import json
import logging
import math
import os
import sys
from logging.handlers import RotatingFileHandler

import decky

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from capture import RumbleCapture
from haptics import HAPTIC_OFF, HAPTIC_SWEEP, HAPTIC_TONE, Controller

SETTINGS_FILE = os.path.join(decky.DECKY_PLUGIN_SETTINGS_DIR, "settings.json")
LOG_FILE = os.path.join(decky.DECKY_PLUGIN_LOG_DIR, "plugin.log")
CAPTURE_FILE = os.path.join(decky.DECKY_PLUGIN_LOG_DIR, "rumble-capture.log")
LOG_FILE_MAX_BYTES = 256 * 1024
SIDE_IDS = {"right": (0,), "left": (1,), "both": (0, 1)}
RUMBLE_REFRESH_S = 0.05
STEAM_GAME_RUMBLE = 1
ENHANCE_TONE_MAX_MS = 1000
MIN_GAIN_DB = -60

log = logging.getLogger("VibrationTuner")


def setup_log():
    if log.handlers:
        return
    os.makedirs(decky.DECKY_PLUGIN_LOG_DIR, exist_ok=True)
    handler = RotatingFileHandler(LOG_FILE, maxBytes=LOG_FILE_MAX_BYTES, backupCount=1, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log.addHandler(handler)
    log.setLevel(logging.INFO)


class Plugin:
    async def _main(self):
        setup_log()
        self.rumble_task = None
        self.controller = None
        self.settings = await self.load_settings()
        self.capture = RumbleCapture(CAPTURE_FILE)
        self.capture.on_rumble = self._enhance
        log.info("Started as uid %d", os.getuid())
        self._apply_capture()

    async def _unload(self):
        self.capture.stop()
        await self.stop()
        log.info("Unloaded")

    def _get_controller(self):
        if self.controller is None:
            self.controller = Controller()
            log.info("Controller found at %s", self.controller.path)
        return self.controller

    async def load_settings(self):
        try:
            with open(SETTINGS_FILE) as f:
                return json.load(f)
        except FileNotFoundError:
            return {}
        except (OSError, ValueError) as e:
            log.warning("Could not read settings: %s", e)
            return {}

    async def save_settings(self, settings):
        os.makedirs(decky.DECKY_PLUGIN_SETTINGS_DIR, exist_ok=True)
        with open(SETTINGS_FILE, "w") as f:
            json.dump(settings, f, indent=2)
        if settings.get("enhance") != self.settings.get("enhance"):
            log.info("Enhance game rumble: %s", settings.get("enhance", "off"))
        self.settings = settings
        return self._apply_capture()

    def _apply_capture(self):
        wanted = self.capture.logging or self.settings.get("enhance", "off") != "off"
        try:
            if wanted:
                self.capture.start()
            else:
                self.capture.stop()
        except Exception as e:
            log.exception("Capture start failed")
            return {"ok": False, "error": f"{type(e).__name__}: {e}"}
        return {"ok": True}

    def _enhance(self, kind, intensity, left, right, left_gain, right_gain):
        if kind != STEAM_GAME_RUMBLE:
            return
        mode = self.settings.get("enhance", "off")
        if mode == "boost":
            self._get_controller().rumble(left, right, left_gain, right_gain)
        elif mode == "tone":
            controller = self._get_controller()
            for side, strength in ((1, left), (0, right)):
                if strength == 0:
                    controller.haptic(side, HAPTIC_OFF)
                    continue
                gain = int(self.settings.get("gain_db", 0)) + 20 * math.log10(strength / 0xFFFF)
                controller.haptic(side, HAPTIC_TONE, freq=self.settings.get("freq", 130),
                                  duration_ms=ENHANCE_TONE_MAX_MS, gain_db=max(round(gain), MIN_GAIN_DB),
                                  lfo_freq=self.settings.get("lfo_freq", 0), lfo_depth=self.settings.get("lfo_depth", 0))

    async def read_log(self, max_lines, which="plugin"):
        path = CAPTURE_FILE if which == "capture" else LOG_FILE
        try:
            with open(path, encoding="utf-8") as f:
                lines = f.read().splitlines()
        except FileNotFoundError:
            lines = []
        return {"path": path, "content": "\n".join(lines[-int(max_lines):])}

    async def start_capture(self, show_all=False):
        self.capture.logging = True
        self.capture.show_all = bool(show_all)
        log.info("Capture logging on -> %s", CAPTURE_FILE)
        return self._apply_capture()

    async def stop_capture(self):
        self.capture.logging = False
        log.info("Capture logging off")
        self._apply_capture()

    async def capture_status(self):
        return {"running": self.capture.logging and self.capture.running, "error": self.capture.error, "path": CAPTURE_FILE}

    async def play(self, s):
        await self.stop()
        log.info("Play %s", json.dumps(s, sort_keys=True))
        try:
            controller = self._get_controller()
            mode = s["mode"]
            duration_ms = int(s["duration_ms"])
            if mode == "rumble":
                self.rumble_task = asyncio.create_task(self._hold_rumble(controller, s, duration_ms))
                return {"ok": True}
            for side in SIDE_IDS[s["side"]]:
                if mode == "pulse":
                    period = max(int(s["on_us"]) + int(s["off_us"]), 1)
                    controller.pulse(side, s["on_us"], s["off_us"], duration_ms * 1000 // period)
                else:
                    kind = {"tone": HAPTIC_TONE, "sweep": HAPTIC_SWEEP}[mode]
                    controller.haptic(
                        side, kind, freq=s["freq"], duration_ms=duration_ms, gain_db=s["gain_db"],
                        lfo_freq=s["lfo_freq"], lfo_depth=s["lfo_depth"],
                        sweep_start=s["sweep_start"], sweep_end=s["sweep_end"],
                    )
        except Exception as e:
            self.controller = None
            log.exception("Play failed")
            return {"ok": False, "error": f"{type(e).__name__}: {e}"}
        return {"ok": True}

    async def _hold_rumble(self, controller, s, duration_ms):
        low = int(s["rumble_low"]) * 0xFFFF // 100
        high = int(s["rumble_high"]) * 0xFFFF // 100
        gain = int(s["gain_db"])
        loop = asyncio.get_running_loop()
        end = loop.time() + duration_ms / 1000
        try:
            while loop.time() < end:
                controller.rumble(low, high, gain, gain)
                await asyncio.sleep(RUMBLE_REFRESH_S)
        except OSError:
            log.exception("Rumble failed")
        finally:
            try:
                controller.rumble(0, 0)
            except OSError:
                pass

    async def stop(self):
        if self.rumble_task and not self.rumble_task.done():
            self.rumble_task.cancel()
            try:
                await self.rumble_task
            except asyncio.CancelledError:
                pass
        self.rumble_task = None
        if self.controller is not None:
            try:
                self.controller.stop()
            except OSError:
                log.exception("Stop failed")
                self.controller = None
