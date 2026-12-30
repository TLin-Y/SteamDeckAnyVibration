import logging
import math
from collections import deque
from collections.abc import Callable

from capture.commands import Rumble
from device.controller import (
    HAPTIC_OFF,
    LEFT,
    RIGHT,
    RUMBLE_STEAM_GAME,
    ControllerHandle,
    ControllerNotFound,
)
from vibration.timeline import INPUT, OUTPUT, Timeline, strength_db

TONE_MAX_MS = 1000
MIN_GAIN_DB = -60
LOG_EVERY_FAILURES = 100
SENT_MEMORY = 8

STOCK = "stock"
ENHANCED = "enhanced"


def tone_gain_db(user_gain_db: float, strength: int) -> int | None:
    """The game's strength becomes a gain offset: full strength plays at the user's gain, half at 6 dB
    less."""
    if strength == 0:
        return None
    return max(round(user_gain_db + 20 * math.log10(strength / 0xFFFF)), MIN_GAIN_DB)


class Enhancer:
    def __init__(self, controller: ControllerHandle, timeline: Timeline, settings: Callable[[], dict],
                 log: logging.Logger) -> None:
        self.controller = controller
        self.timeline = timeline
        self.settings = settings
        self.log = log
        self.replay_mode: str | None = None
        self.on_game_rumble: Callable[[Rumble], None] | None = None
        self.failures = 0
        self.sent: deque[Rumble] = deque(maxlen=SENT_MEMORY)

    @property
    def enabled(self) -> bool:
        return self.settings().get("enhance") is True

    def handle(self, event: Rumble) -> bool:
        if event.kind != RUMBLE_STEAM_GAME:
            return False
        if event in self.sent:
            self.sent.remove(event)
            return False
        self.timeline.add(INPUT, LEFT, strength_db(event.left))
        self.timeline.add(INPUT, RIGHT, strength_db(event.right))
        if self.replay_mode is None and self.on_game_rumble:
            self.on_game_rumble(event)
        if self.replay_mode == ENHANCED or (self.replay_mode is None and self.enabled):
            self._play(event)
        return True

    def _play(self, event: Rumble) -> None:
        settings = self.settings()
        try:
            if settings.get("stock_freq") or not self.controller.get().tone_support:
                self._boost(event, int(settings["gain_db"]))
            else:
                self._tone(event, settings)
        except (OSError, ControllerNotFound):
            self.controller.reset()
            self.failures += 1
            if self.failures == 1 or self.failures % LOG_EVERY_FAILURES == 0:
                self.log.exception("Enhance failed (%d times so far)", self.failures)

    def _tone(self, event: Rumble, settings: dict) -> None:
        controller = self.controller.get()
        for side, strength in ((LEFT, event.left), (RIGHT, event.right)):
            gain = tone_gain_db(settings["gain_db"], strength)
            if gain is None:
                controller.haptic(side, HAPTIC_OFF)
            else:
                controller.tone(side, settings["freq"], TONE_MAX_MS, gain,
                                settings.get("lfo_freq", 0), settings.get("lfo_depth", 0))
            self.timeline.add(OUTPUT, side, gain)

    def _boost(self, event: Rumble, gain_db: int) -> None:
        """Sends the game's own rumble again with the user's gain; the probe sees that copy too, so it is
        skipped."""
        controller = self.controller.get()
        boosted = controller.adjusted(event, gain_db)
        if gain_db != 0 and (event.left or event.right):
            self.sent.append(boosted)
            controller.rumble(boosted.left, boosted.right, boosted.left_gain, boosted.right_gain,
                              boosted.kind, boosted.intensity)
        self.timeline.add(OUTPUT, LEFT, tone_gain_db(boosted.left_gain, boosted.left))
        self.timeline.add(OUTPUT, RIGHT, tone_gain_db(boosted.right_gain, boosted.right))
