import asyncio
import collections
import json
import logging
import math
import time
from collections.abc import Callable
from pathlib import Path

from capture.commands import Rumble
from device.controller import RUMBLE_STEAM_GAME, ControllerHandle, ControllerNotFound, scaled
from device.virtual_pad import VirtualPad
from utils.steam_games import running_game
from vibration.enhancer import ENHANCED, Enhancer
from vibration.pads import Pad, PadEnhancer
from vibration.timeline import Timeline

CLIP_S = 10
CLIPS_KEPT = 3
RECENT_MAX = 4000
# A gap this long between rumbles starts a new session, which looks the game up again.
SESSION_GAP_S = 30
LEAD_S = 0.3
TAIL_S = 0.4
CAPTURE_START_S = 0.7

Event = tuple[float, int, int, int, int, int]


class RumbleRecorder:
    def __init__(self, steam_root: Path) -> None:
        self.steam_root = steam_root
        self.events: collections.deque[Event] = collections.deque(maxlen=RECENT_MAX)
        self.game: str | None = None
        self._last = 0.0

    def record(self, event: Rumble) -> None:
        now = time.monotonic()
        if now - self._last > SESSION_GAP_S:
            self.game = running_game(self.steam_root)
        self._last = now
        self.events.append((now, event.intensity, event.left, event.right, event.left_gain, event.right_gain))

    def last_clip(self) -> list[list[float]] | None:
        """The last CLIP_S seconds of rumble, ending at the last rumble, as [offset, intensity, left, right,
        left gain, right gain] rows."""
        if not self.events:
            return None
        end = self.events[-1][0]
        # A copy, as the capture threads keep adding.
        clip = [e for e in self.events.copy() if e[0] >= end - CLIP_S]
        start = clip[0][0]
        return [[round(t - start, 4), *rest] for t, *rest in clip]


def clip_summary(clip: dict) -> dict:
    events = clip["events"]
    return {"saved": clip["saved"], "game": clip["game"], "commands": len(events),
            "duration_s": round(events[-1][0], 1)}


class ClipStore:
    def __init__(self, path: Path) -> None:
        self.path = path

    def load(self) -> list[dict]:
        try:
            return json.loads(self.path.read_text())["clips"]
        except (OSError, ValueError, KeyError):
            return []

    def add(self, clip: dict) -> list[dict]:
        clips = ([clip] + self.load())[:CLIPS_KEPT]
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps({"clips": clips}))
        return clips


def energy_average_db(values: list[float]) -> float:
    return round(10 * math.log10(sum(10 ** (v / 10) for v in values) / len(values)), 1)


class Replayer:
    """Sends a saved clip's rumble commands with their original timing. In stock mode the enhancer ignores
    them, in enhanced mode it answers them as in game: the game without and with AnyVibration."""

    def __init__(self, controller: ControllerHandle, timeline: Timeline, enhancer: Enhancer,
                 ensure_capture: Callable[[bool], None], log: logging.Logger) -> None:
        self.controller = controller
        self.timeline = timeline
        self.enhancer = enhancer
        self.ensure_capture = ensure_capture
        self.log = log
        self.playing_on_pad = False

    @property
    def busy(self) -> bool:
        return self.playing_on_pad or self.enhancer.replay_mode is not None

    async def play_on_pad(self, clip: dict, mode: str, pads: PadEnhancer, pad: Pad) -> dict:
        """A pad with direct output gets the enhanced rumble from the capture, as in a game."""
        self.playing_on_pad = True
        game, answer = VirtualPad(pad.index), VirtualPad(pad.index)
        gain_db = int(pads.pad_settings(pad)["gain_db"])

        def send(left: int, right: int) -> None:
            game.play(left, right)
            if mode == ENHANCED and not pad.direct and gain_db and (left or right):
                answer.play(scaled(left, gain_db), scaled(right, gain_db))

        loop = asyncio.get_running_loop()
        try:
            pad.forced = mode == ENHANCED
            self.ensure_capture(False)
            if pad.direct and pad.forced:
                await asyncio.sleep(CAPTURE_START_S)
            t0 = loop.time() + LEAD_S
            for offset, _, left, right, *_ in clip["events"]:
                await asyncio.sleep(max(0.0, t0 + offset - loop.time()))
                await asyncio.to_thread(send, left, right)
            await asyncio.sleep(TAIL_S)
        except (OSError, ControllerNotFound) as error:
            self.log.exception("Replay failed")
            return {"ok": False, "error": "The controller did not answer. Is it still connected?"
                    if isinstance(error, OSError) else str(error)}
        finally:
            answer.close()
            game.close()
            pad.forced = None
            self.ensure_capture(False)
            self.playing_on_pad = False
        self.log.info("Replay %s finished on pad %d", mode, pad.index)
        return {"ok": True, "mode": mode, "measured": None}

    async def play(self, clip: dict, mode: str) -> dict:
        self.enhancer.replay_mode = mode
        loop = asyncio.get_running_loop()
        try:
            self.ensure_capture(True)
            controller = self.controller.get()
            started = time.monotonic()
            t0 = loop.time() + LEAD_S
            for offset, intensity, left, right, left_gain, right_gain in clip["events"]:
                await asyncio.sleep(max(0.0, t0 + offset - loop.time()))
                controller.rumble(left, right, left_gain, right_gain, RUMBLE_STEAM_GAME, intensity)
            await asyncio.sleep(TAIL_S)
            controller.rumble(0, 0, kind=RUMBLE_STEAM_GAME, intensity=clip["events"][-1][1])
            await asyncio.sleep(TAIL_S)
            finished = time.monotonic()
        except (OSError, ControllerNotFound) as error:
            self.controller.reset()
            self.log.exception("Replay failed")
            return {"ok": False, "error": f"{type(error).__name__}: {error}"}
        finally:
            self.enhancer.replay_mode = None
            self.ensure_capture(False)
        measured = self.timeline.measured(started, finished)
        score = {"average_db": energy_average_db(measured), "peak_db": max(measured)} if measured else None
        self.log.info("Replay %s finished: %s", mode, score)
        return {"ok": True, "mode": mode, "measured": score}
