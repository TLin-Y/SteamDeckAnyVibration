import logging
from collections.abc import Callable
from dataclasses import dataclass, field

from capture.commands import Rumble
from capture.pad_probe import PadEvent
from device.controller import LEFT, RIGHT, RUMBLE_STEAM_GAME, ControllerNotFound, scaled
from device.direct_pad import DirectPad, PadFormat, formats_for
from device.virtual_pad import VirtualPad
from vibration.timeline import INPUT, OUTPUT, Timeline, strength_db

BUILT_IN = -1
# The Deck's own controller and InputPlumber's virtual one, which the built-in path handles.
BUILT_IN_IDS = {(0x28DE, 0x1205), (0x28DE, 0x12F0)}
STEAM_INTENSITY = 8000
DEFAULTS = {"enhance": False, "gain_db": 0}
LOG_EVERY_FAILURES = 100


@dataclass
class Pad:
    index: int
    key: str
    output: VirtualPad
    # The strong and weak strength of each effect the game uploaded.
    effects: dict[int, tuple[int, int]] = field(default_factory=dict)
    answering: bool = False
    # Set when the pad's own reports can be corrected, which is much faster than going through Steam.
    direct: DirectPad | None = None
    # A replay or test overrides the user's switch.
    forced: bool | None = None


class PadEnhancer:
    def __init__(self, timeline: Timeline, settings: Callable[[], dict], log: logging.Logger,
                 open_pad: Callable[[int], VirtualPad] = VirtualPad,
                 open_direct: Callable[[PadFormat], DirectPad] = DirectPad) -> None:
        self.timeline = timeline
        self.settings = settings
        self.log = log
        self.open_pad = open_pad
        self.open_direct = open_direct
        self.on_game_rumble: Callable[[Rumble], None] | None = None
        self.pads: dict[int, Pad] = {}
        self.failures = 0

    def connect(self, controllers: list[dict]) -> None:
        found = {int(c["index"]): f"{int(c['vendor']):04x}:{int(c['product']):04x}" for c in controllers
                 if int(c["index"]) >= 0 and (int(c["vendor"]), int(c["product"])) not in BUILT_IN_IDS}
        kept = {i: pad for i, pad in self.pads.items() if found.get(i) == pad.key}
        gone = [pad for i, pad in self.pads.items() if i not in kept]
        self.pads = {i: kept.get(i) or Pad(i, key, self.open_pad(i)) for i, key in found.items()}
        for pad in gone:
            self._close(pad)
        self._choose_direct()
        self.log.info("External controllers: %s", {i: pad.key + (" direct" if pad.direct else "")
                                                  for i, pad in self.pads.items()} or "none")

    def _choose_direct(self) -> None:
        known = [formats_for(pad.key) for pad in self.pads.values()]
        for pad, formats in zip(self.pads.values(), known, strict=True):
            # A report does not say which of two equal controllers it is for.
            usable = formats if known.count(formats) == 1 else ()
            if pad.direct and (not usable or not pad.direct.available):
                pad.direct.close()
                pad.direct = None
            if pad.direct is None:
                pad.direct = next((d for f in usable if (d := self.open_direct(f)).available), None)

    def pad_settings(self, pad: Pad) -> dict:
        return {**DEFAULTS, **(self.settings().get("pads") or {}).get(pad.key, {})}

    @property
    def enabled(self) -> bool:
        return any(self.pad_settings(pad)["enhance"] for pad in list(self.pads.values()))

    @property
    def direct_enabled(self) -> bool:
        return any(pad.direct and (self.pad_settings(pad)["enhance"] or pad.forced)
                   for pad in list(self.pads.values()))

    def gain_db(self, pad: Pad) -> int:
        settings = self.pad_settings(pad)
        active = settings["enhance"] if pad.forced is None else pad.forced
        return int(settings["gain_db"]) if active else 0

    def handle_report(self, report: bytes) -> None:
        outputs = [(pad, pad.direct) for pad in list(self.pads.values())]
        pad, direct = next((o for o in outputs if o[1] and o[1].format.report_id == report[0]), (None, None))
        gain_db = self.gain_db(pad) if pad else 0
        if not gain_db:
            return
        corrected = direct.format.scaled(report, gain_db)
        if corrected == report:
            return
        try:
            direct.write(corrected)
        except (OSError, ControllerNotFound):
            self._failed()

    def handle(self, event: PadEvent) -> None:
        pad = self.pads.get(event.pad)
        if pad is None:
            return
        if event.kind == "upload":
            pad.effects[event.effect] = (event.strong, event.weak)
        elif event.kind == "erase":
            pad.effects.pop(event.effect, None)
            self._answer(pad, 0, 0)
        else:
            self._answer(pad, *(pad.effects.get(event.effect, (0, 0)) if event.value else (0, 0)))

    def _answer(self, pad: Pad, strong: int, weak: int) -> None:
        self._mark(INPUT, strong, weak)
        if self.on_game_rumble:
            self.on_game_rumble(Rumble(RUMBLE_STEAM_GAME, STEAM_INTENSITY, strong, weak, 0, 0))
        gain_db = self.gain_db(pad)
        try:
            if gain_db and (strong or weak):
                strong, weak = scaled(strong, gain_db), scaled(weak, gain_db)
                if not pad.direct:
                    pad.output.play(strong, weak)
                pad.answering = True
                self._mark(OUTPUT, strong, weak)
            elif pad.answering:
                if not pad.direct:
                    pad.output.stop()
                pad.answering = False
                self._mark(OUTPUT, 0, 0)
        except (OSError, ControllerNotFound):
            self._failed()

    def _failed(self) -> None:
        self.failures += 1
        if self.failures == 1 or self.failures % LOG_EVERY_FAILURES == 0:
            self.log.exception("Pad enhance failed (%d times so far)", self.failures)

    def _mark(self, series: int, strong: int, weak: int) -> None:
        self.timeline.add(series, LEFT, strength_db(strong))
        self.timeline.add(series, RIGHT, strength_db(weak))

    def close(self) -> None:
        for pad in self.pads.values():
            self._close(pad)

    @staticmethod
    def _close(pad: Pad) -> None:
        pad.output.close()
        if pad.direct:
            pad.direct.close()
