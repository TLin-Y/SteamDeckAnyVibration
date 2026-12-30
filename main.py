import asyncio
import os
import subprocess
import sys
import time
from pathlib import Path

import decky

sys.path.insert(0, str(Path(__file__).resolve().parent))

from capture.pad_probe import PadProbe
from capture.report_probe import ReportProbe
from capture.rumble_probe import RumbleProbe, clock
from device.controller import ControllerHandle, ControllerNotFound, is_steam_deck
from device.motion_meter import MotionMeter
from helper.settings import Settings
from logger import plugin_logger
from logger.plugin_logger import log
from utils.rotating_file import tail
from vibration.enhancer import Enhancer
from vibration.finder import FrequencyFinder
from vibration.pads import BUILT_IN, PadEnhancer
from vibration.replay import ClipStore, Replayer, RumbleRecorder, clip_summary
from vibration.test_signal import TestSignal
from vibration.timeline import Timeline

LOG_DIR = Path(decky.DECKY_PLUGIN_LOG_DIR)
SETTINGS_DIR = Path(decky.DECKY_PLUGIN_SETTINGS_DIR)
STEAM_ROOT = Path(decky.DECKY_USER_HOME) / ".local" / "share" / "Steam"
CAPTURE_FILE = LOG_DIR / "rumble-capture.log"
TIMELINE_FILE = LOG_DIR / "vibration-timeline.csv"
TIMELINE_FLUSH_S = 1
PAD_GONE = {"ok": False, "error": "This controller is not connected any more."}
REPLAY_BUSY = {"ok": False, "error": "A replay is already playing."}
SYSTEM_LOGS = (
    ("Decky Loader service (AnyVibration lines)", ["-u", "plugin_loader", "-g", "AnyVibration"]),
    ("Kernel: Steam Deck controller", ["-k", "-g", "hid-steam|28DE:1205|usb 3-3"]),
)


def _error(error: BaseException) -> dict:
    return {"ok": False, "error": f"{type(error).__name__}: {error}"}


class Plugin:
    async def _main(self) -> None:
        self.log_file = plugin_logger.setup(LOG_DIR)
        self.controller = ControllerHandle(log)
        self.settings = Settings(SETTINGS_DIR / "settings.json", log,
                                 {} if is_steam_deck() else {"gain_db": 0})
        self.timeline = Timeline(TIMELINE_FILE)
        self.meter = MotionMeter(self.timeline, self.controller, log)
        self.enhancer = Enhancer(self.controller, self.timeline, lambda: self.settings.values, log)
        self.recorder = RumbleRecorder(STEAM_ROOT)
        self.enhancer.on_game_rumble = self.recorder.record
        self.pads = PadEnhancer(self.timeline, lambda: self.settings.values, log)
        self.pads.on_game_rumble = self.recorder.record
        self.pad_probe = PadProbe(self.pads.handle, log)
        self.report_probe = ReportProbe(self.pads.handle_report, log)
        self.probe = RumbleProbe(CAPTURE_FILE, self.enhancer.handle, log)
        self.clips = ClipStore(SETTINGS_DIR / "replay-clips.json")
        self.replayer = Replayer(self.controller, self.timeline, self.enhancer, self._ensure_capture, log)
        self.finder = FrequencyFinder(self.controller, self.timeline, self.meter, log)
        self.test_signal = TestSignal(self.controller, self.timeline, log)
        self.flush_task = asyncio.create_task(self._flush_timeline())
        log.info("Started as uid %d", os.getuid())
        self._ensure_capture(False)

    async def _unload(self) -> None:
        self.finder.cancel()
        self.meter.stop()
        self.probe.stop()
        self.pad_probe.stop()
        self.report_probe.stop()
        self.pads.close()
        self.flush_task.cancel()
        self.timeline.flush()
        await self.test_signal.stop()
        log.info("Unloaded")

    def _ensure_capture(self, force: bool) -> None:
        if force or self.probe.logging or self.enhancer.enabled:
            self.probe.start()
        else:
            self.probe.stop()
        if self.pads.enabled or (self.probe.logging and self.pads.pads):
            self.pad_probe.start()
        else:
            self.pad_probe.stop()
        if self.pads.direct_enabled:
            self.report_probe.start()
        else:
            self.report_probe.stop()

    async def _flush_timeline(self) -> None:
        while True:
            await asyncio.sleep(TIMELINE_FLUSH_S)
            try:
                self.timeline.flush()
            except OSError:
                log.exception("Timeline write failed")

    async def load_settings(self) -> dict:
        return self.settings.values

    async def get_features(self) -> dict:
        try:
            controller = self.controller.get()
        except (OSError, ControllerNotFound) as error:
            return {"tone": True, "motion": True, "error": str(error)}
        return {"tone": controller.tone_support, "motion": controller.motion_sensor, "error": None}

    async def set_controllers(self, controllers: list[dict]) -> None:
        self.pads.connect(controllers)
        self._ensure_capture(False)

    async def save_settings(self, values: dict) -> dict:
        self.settings.save(values)
        self._ensure_capture(False)
        return {"ok": True}

    async def play(self, values: dict, pad: int = BUILT_IN) -> dict:
        log.info("Play on %s %s", "built-in" if pad == BUILT_IN else f"pad {pad}",
                 {k: values[k] for k in ("mode", "side", "freq", "gain_db", "duration_ms")})
        if pad != BUILT_IN and pad not in self.pads.pads:
            return PAD_GONE
        if pad != BUILT_IN and self.replayer.busy:
            return REPLAY_BUSY
        try:
            if pad == BUILT_IN:
                await self.test_signal.play(values)
            else:
                await self.test_signal.play_on_pad(values, self.pads.pads[pad])
        except Exception as error:
            self.controller.reset()
            log.exception("Play failed")
            return _error(error)
        return {"ok": True}

    async def stop(self) -> None:
        await self.test_signal.stop()

    async def set_measure(self, enabled: bool) -> dict:
        if enabled:
            self.meter.start()
        else:
            self.meter.stop()
        return {"running": self.meter.running, "error": self.meter.error}

    async def get_timeline(self, since: float) -> dict:
        return {"now": time.monotonic(), "points": self.timeline.since(float(since)),
                "measuring": self.meter.running, "error": self.meter.error}

    async def export_timeline(self) -> dict:
        self.timeline.flush()
        return {"path": ", ".join(str(p) for p in self.timeline.file.files()) or str(TIMELINE_FILE)}

    async def start_capture(self) -> dict:
        self.probe.logging = True
        self.probe.capture_log.write(f"{clock()} capture logging on\n")
        log.info("Capture logging on")
        self._ensure_capture(False)
        return {"ok": True}

    async def stop_capture(self) -> None:
        self.probe.logging = False
        log.info("Capture logging off")
        self._ensure_capture(False)

    async def capture_status(self) -> dict:
        return {"running": self.probe.logging and self.probe.running, "error": self.probe.error,
                "stats": self.probe.stats.snapshot() if self.probe.running else None}

    async def read_log(self, max_lines: int, which: str) -> dict:
        if which == "capture":
            path, parts = CAPTURE_FILE, self.probe.capture_log.files()
        else:
            path, parts = self.log_file, [self.log_file.with_name(self.log_file.name + ".1"), self.log_file]
        return {"path": str(path), "content": "\n".join(tail(parts, int(max_lines)))}

    async def read_system_log(self, max_lines: int) -> dict:
        sections = []
        for title, query in SYSTEM_LOGS:
            command = ["journalctl", "-b", "--no-pager", "-o", "short-iso", *query]
            try:
                result = subprocess.run(command, capture_output=True, text=True, timeout=10)
                lines = [line for line in result.stdout.splitlines() if "inotify" not in line]
                body = "\n".join(lines[-int(max_lines):]) or result.stderr.strip() or "(no lines)"
            except (OSError, subprocess.TimeoutExpired) as error:
                body = f"{type(error).__name__}: {error}"
            sections.append(f"== {title} ==\n{body}")
        return {"path": "journalctl -b", "content": "\n\n".join(sections)}

    async def save_clip(self) -> dict:
        events = self.recorder.last_clip()
        if events is None:
            return {"ok": False, "error": "No game rumble recorded yet. Play a game that rumbles first."}
        clip = {"saved": time.strftime("%Y-%m-%d %H:%M"), "game": self.recorder.game or "Unknown game",
                "events": events}
        clips = self.clips.add(clip)
        log.info("Saved replay clip from %s: %d rumble commands", clip["game"], len(events))
        return {"ok": True, "clips": [clip_summary(c) for c in clips]}

    async def clip_list(self) -> list[dict]:
        return [clip_summary(c) for c in self.clips.load()]

    async def replay_clip(self, mode: str, index: int, pad: int = BUILT_IN) -> dict:
        clips = self.clips.load()
        if not 0 <= int(index) < len(clips):
            return {"ok": False, "error": "No clip saved yet."}
        if self.replayer.busy:
            return REPLAY_BUSY
        await self.test_signal.stop()
        if pad == BUILT_IN:
            return await self.replayer.play(clips[int(index)], mode)
        if pad not in self.pads.pads:
            return PAD_GONE
        return await self.replayer.play_on_pad(clips[int(index)], mode, self.pads, self.pads.pads[pad])

    async def start_find_frequency(self) -> dict:
        if self.finder.running:
            return {"ok": False, "error": "Already running."}
        await self.test_signal.stop()
        self.finder.start()
        return {"ok": True}

    async def find_status(self) -> dict:
        return self.finder.status

    async def cancel_find_frequency(self) -> None:
        self.finder.cancel()
