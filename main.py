import asyncio
import collections
import glob
import json
import logging
import math
import os
import subprocess
import sys
import threading
import time
from logging.handlers import RotatingFileHandler

import decky

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from capture import RumbleCapture
from haptics import HAPTIC_OFF, HAPTIC_SWEEP, HAPTIC_TONE, Controller, ControllerNotFound
from games import running_game
from storage import previous_path
from timeline import SERIES_INPUT, SERIES_MEASURED, SERIES_OUTPUT, MotionMeter, Timeline, strength_db

SETTINGS_FILE = os.path.join(decky.DECKY_PLUGIN_SETTINGS_DIR, "settings.json")
LOG_FILE = os.path.join(decky.DECKY_PLUGIN_LOG_DIR, "plugin.log")
CAPTURE_FILE = os.path.join(decky.DECKY_PLUGIN_LOG_DIR, "rumble-capture.log")
TIMELINE_FILE = os.path.join(decky.DECKY_PLUGIN_LOG_DIR, "vibration-timeline.csv")
TIMELINE_FLUSH_S = 1
DISK_BUDGET_BYTES = 40 * 1024 * 1024
CLIPS_FILE = os.path.join(decky.DECKY_PLUGIN_SETTINGS_DIR, "replay-clips.json")
OLD_CLIP_FILE = os.path.join(decky.DECKY_PLUGIN_SETTINGS_DIR, "replay-clip.json")
CLIPS_KEPT = 3
GAME_LOOKUP_GAP_S = 30
STEAM_ROOT = os.path.join(decky.DECKY_USER_HOME, ".local", "share", "Steam")
CLIP_S = 10
RECENT_RUMBLES_MAX = 4000
REPLAY_LEAD_S = 0.3
REPLAY_TAIL_S = 0.4
LOG_FILE_MAX_BYTES = 256 * 1024
DECKY_LOGS_KEPT = 3
SIDE_IDS = {"right": (0,), "left": (1,), "both": (0, 1)}
RUMBLE_REFRESH_S = 0.05
STEAM_GAME_RUMBLE = 1
BOTH_SIDES = 2
ENHANCE_TONE_MAX_MS = 1000
MIN_GAIN_DB = -60

log = logging.getLogger("AnyVibration")


def prune_decky_logs():
    dated = sorted(glob.glob(os.path.join(glob.escape(decky.DECKY_PLUGIN_LOG_DIR), "????-??-?? ??.??.??.log")))
    for old in dated[:-DECKY_LOGS_KEPT]:
        try:
            os.remove(old)
        except OSError:
            pass


def enforce_disk_budget():
    directory = decky.DECKY_PLUGIN_LOG_DIR
    for old_export in (os.path.join(directory, "timeline.csv"),):
        if os.path.exists(old_export):
            os.remove(old_export)
    files = [os.path.join(directory, n) for n in os.listdir(directory)]
    files = [p for p in files if os.path.isfile(p)]
    total = sum(os.path.getsize(p) for p in files)
    for path in sorted(files, key=os.path.getmtime):
        if total <= DISK_BUDGET_BYTES:
            break
        total -= os.path.getsize(path)
        os.remove(path)


def setup_log():
    if log.handlers:
        return
    os.makedirs(decky.DECKY_PLUGIN_LOG_DIR, exist_ok=True)
    enforce_disk_budget()
    handler = RotatingFileHandler(LOG_FILE, maxBytes=LOG_FILE_MAX_BYTES, backupCount=1, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log.addHandler(handler)
    log.setLevel(logging.INFO)
    log.propagate = False
    prune_decky_logs()
    threading.excepthook = lambda a: log.error("Uncaught error in thread %s", a.thread.name if a.thread else "?", exc_info=(a.exc_type, a.exc_value, a.exc_traceback))


class Plugin:
    async def _main(self):
        setup_log()
        self.rumble_task = None
        self.controller = None
        self.settings = await self.load_settings()
        self.capture = RumbleCapture(CAPTURE_FILE)
        self.capture.on_rumble = self._enhance
        self.enhance_failures = 0
        self.replay_mode = None
        self.recent_rumbles = collections.deque(maxlen=RECENT_RUMBLES_MAX)
        self.rumble_game = None
        self.last_game_rumble = 0.0
        self.timeline = Timeline(TIMELINE_FILE)
        self.meter = MotionMeter(self.timeline, log)
        self.flush_task = asyncio.create_task(self._flush_timeline_forever())
        log.info("Started as uid %d", os.getuid())
        self._apply_capture()

    async def _unload(self):
        self.meter.stop()
        self.capture.stop()
        self.flush_task.cancel()
        self.timeline.flush()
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
        settings = self.settings
        if kind != STEAM_GAME_RUMBLE:
            return False
        self.timeline.add(SERIES_INPUT, 1, strength_db(left))
        self.timeline.add(SERIES_INPUT, 0, strength_db(right))
        if self.replay_mode is None:
            now = time.monotonic()
            if now - self.last_game_rumble > GAME_LOOKUP_GAP_S:
                self.rumble_game = running_game(STEAM_ROOT)
            self.last_game_rumble = now
            self.recent_rumbles.append((now, intensity, left, right, left_gain, right_gain))
        if self.replay_mode == "stock":
            return True
        if settings.get("enhance") != "tone" and self.replay_mode != "enhanced":
            return True
        try:
            controller = self._get_controller()
            sides = ((BOTH_SIDES, left),) if left == right else ((1, left), (0, right))
            for side, strength in sides:
                gain_db = None
                if strength == 0:
                    controller.haptic(side, HAPTIC_OFF)
                else:
                    gain = int(settings.get("gain_db", 0)) + 20 * math.log10(strength / 0xFFFF)
                    gain_db = max(round(gain), MIN_GAIN_DB)
                    controller.haptic(side, HAPTIC_TONE, freq=settings.get("freq", 130),
                                      duration_ms=ENHANCE_TONE_MAX_MS, gain_db=gain_db,
                                      lfo_freq=settings.get("lfo_freq", 0), lfo_depth=settings.get("lfo_depth", 0))
                for timeline_side in ((0, 1) if side == BOTH_SIDES else (side,)):
                    self.timeline.add(SERIES_OUTPUT, timeline_side, gain_db)
        except (OSError, ControllerNotFound):
            self.controller = None
            self.enhance_failures += 1
            if self.enhance_failures == 1 or self.enhance_failures % 100 == 0:
                log.exception("Enhance failed (%d times so far)", self.enhance_failures)
        return True

    async def set_measure(self, enabled):
        if enabled:
            self.meter.start()
        else:
            self.meter.stop()
        return {"running": self.meter.running, "error": self.meter.error}

    async def get_timeline(self, since):
        return {
            "now": time.monotonic(),
            "points": self.timeline.since(float(since)),
            "measuring": self.meter.running,
            "error": self.meter.error,
        }

    async def export_timeline(self):
        self.timeline.flush()
        return {"path": ", ".join(self.timeline.file.files()) or TIMELINE_FILE}

    async def _flush_timeline_forever(self):
        while True:
            await asyncio.sleep(TIMELINE_FLUSH_S)
            try:
                self.timeline.flush()
            except OSError:
                log.exception("Timeline write failed")

    async def save_clip(self):
        events = list(self.recent_rumbles)
        if not events:
            return {"ok": False, "error": "No game rumble recorded yet. Play a game that rumbles first."}
        end = events[-1][0]
        clip = [e for e in events if e[0] >= end - CLIP_S]
        start = clip[0][0]
        new = {"saved": time.strftime("%Y-%m-%d %H:%M"), "game": self.rumble_game or "Unknown game",
               "events": [[round(t - start, 4), *rest] for t, *rest in clip]}
        clips = ([new] + self._load_clips())[:CLIPS_KEPT]
        os.makedirs(decky.DECKY_PLUGIN_SETTINGS_DIR, exist_ok=True)
        with open(CLIPS_FILE, "w") as f:
            json.dump({"clips": clips}, f)
        log.info("Saved replay clip from %s: %d rumble commands over %.1f s", new["game"], len(clip), end - start)
        return {"ok": True, "clips": [self._clip_summary(c) for c in clips]}

    def _load_clips(self):
        try:
            with open(CLIPS_FILE) as f:
                return json.load(f)["clips"]
        except (OSError, ValueError, KeyError):
            pass
        try:
            with open(OLD_CLIP_FILE) as f:
                old = json.load(f)
            return [{"saved": old["saved"][:16], "game": "NINJA GAIDEN Σ2", "events": old["events"]}]
        except (OSError, ValueError, KeyError):
            return []

    @staticmethod
    def _clip_summary(clip):
        events = clip["events"]
        return {"saved": clip["saved"], "game": clip["game"], "commands": len(events),
                "duration_s": round(events[-1][0], 1)}

    async def clip_list(self):
        return [self._clip_summary(c) for c in self._load_clips()]

    async def replay_clip(self, mode, index=0):
        clips = self._load_clips()
        data = clips[int(index)] if 0 <= int(index) < len(clips) else None
        if not data:
            return {"ok": False, "error": "No clip saved yet."}
        if self.replay_mode is not None:
            return {"ok": False, "error": "A replay is already playing."}
        await self.stop()
        self.replay_mode = mode
        loop = asyncio.get_running_loop()
        try:
            self.capture.start()
            controller = self._get_controller()
            started = time.monotonic()
            t0 = loop.time() + REPLAY_LEAD_S
            for offset, intensity, left, right, left_gain, right_gain in data["events"]:
                await asyncio.sleep(max(0.0, t0 + offset - loop.time()))
                controller.rumble(left, right, left_gain, right_gain, kind=STEAM_GAME_RUMBLE, intensity=intensity)
            await asyncio.sleep(REPLAY_TAIL_S)
            controller.rumble(0, 0, kind=STEAM_GAME_RUMBLE, intensity=data["events"][-1][1])
            await asyncio.sleep(REPLAY_TAIL_S)
            finished = time.monotonic()
        except Exception as e:
            self.controller = None
            log.exception("Replay failed")
            return {"ok": False, "error": f"{type(e).__name__}: {e}"}
        finally:
            self.replay_mode = None
            self._apply_capture()
        measured = [p[3] for p in self.timeline.since(started) if p[1] == SERIES_MEASURED and p[0] <= finished]
        measured = [v for v in measured if v is not None]
        result = {"ok": True, "mode": mode, "duration_s": round(finished - started, 1), "measured": None}
        if measured:
            energy = sum(10 ** (v / 10) for v in measured) / len(measured)
            result["measured"] = {"average_db": round(10 * math.log10(energy), 1), "peak_db": max(measured),
                                  "points": len(measured)}
        log.info("Replay %s finished: %s", mode, result["measured"])
        return result

    async def read_system_log(self, max_lines):
        sections = [
            ("Decky Loader service (AnyVibration lines)",
             ["journalctl", "-b", "-u", "plugin_loader", "--no-pager", "-o", "short-iso", "-g", "AnyVibration"]),
            ("Kernel: Steam Deck controller",
             ["journalctl", "-b", "-k", "--no-pager", "-o", "short-iso", "-g", "hid-steam|28DE:1205|usb 3-3"]),
        ]
        out = []
        for title, command in sections:
            try:
                result = subprocess.run(command, capture_output=True, text=True, timeout=10)
                lines = [l for l in result.stdout.splitlines() if "inotify" not in l]
                body = "\n".join(lines[-int(max_lines):]) or (result.stderr.strip() or "(no lines)")
            except (OSError, subprocess.TimeoutExpired) as e:
                body = f"{type(e).__name__}: {e}"
            out.append(f"== {title} ==\n{body}")
        return {"path": "journalctl -b", "content": "\n\n".join(out)}

    async def read_log(self, max_lines, which="plugin"):
        path = CAPTURE_FILE if which == "capture" else LOG_FILE
        lines = []
        for part in (previous_path(path), path):
            try:
                with open(part, encoding="utf-8") as f:
                    lines += f.read().splitlines()
            except FileNotFoundError:
                pass
        return {"path": path, "content": "\n".join(lines[-int(max_lines):])}

    async def start_capture(self, show_all=False):
        self.capture.logging = True
        self.capture.capture_log.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} capture logging on\n")
        log.info("Capture logging on -> %s", CAPTURE_FILE)
        return self._apply_capture()

    async def stop_capture(self):
        self.capture.logging = False
        log.info("Capture logging off")
        self._apply_capture()

    async def capture_status(self):
        return {"running": self.capture.logging and self.capture.running, "error": self.capture.error,
                "path": CAPTURE_FILE, "stats": self.capture.stats.snapshot() if self.capture.running else None}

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
                    if mode == "tone":
                        self.timeline.add(SERIES_OUTPUT, side, int(s["gain_db"]))
                        asyncio.get_running_loop().call_later(
                            duration_ms / 1000, self.timeline.add, SERIES_OUTPUT, side, None)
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
