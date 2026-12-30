import json
import logging
from pathlib import Path

DEFAULTS = {
    "enhance": False,
    "stock_freq": True,
    "freq": 125,
    "gain_db": 12,
    "lfo_freq": 0,
    "lfo_depth": 0,
}


class Settings:
    """The panel saves its whole settings object; the backend reads the keys it needs, defaults filled in."""

    def __init__(self, path: Path, log: logging.Logger, defaults: dict | None = None) -> None:
        self.path = path
        self.log = log
        self.defaults = {**DEFAULTS, **(defaults or {})}
        self.values = self._read()

    def _read(self) -> dict:
        try:
            return {**self.defaults, **json.loads(self.path.read_text())}
        except FileNotFoundError:
            return dict(self.defaults)
        except (OSError, ValueError) as error:
            self.log.warning("Could not read settings: %s", error)
            return dict(self.defaults)

    def save(self, values: dict) -> None:
        if values.get("enhance") != self.values.get("enhance"):
            self.log.info("Enhance vibration signal: %s", "on" if values.get("enhance") else "off")
        self.values = {**self.defaults, **values}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(values, indent=2))
