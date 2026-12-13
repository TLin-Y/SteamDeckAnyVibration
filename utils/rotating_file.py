import threading
from pathlib import Path


def previous_path(path: Path) -> Path:
    return path.with_name(f"{path.stem}.1{path.suffix}")


class RotatingFile:
    """Appends text. Once the file reaches max_bytes it becomes <name>.1<ext>, replacing the older one, so the
    pair never holds more than 2 * max_bytes."""

    def __init__(self, path: Path, max_bytes: int, header: str = "") -> None:
        self.path = path
        self.max_bytes = max_bytes
        self.header = header
        self._lock = threading.Lock()

    def write(self, text: str) -> None:
        with self._lock:
            new = not self.path.exists()
            with self.path.open("a", encoding="utf-8") as f:
                if new:
                    self.path.chmod(0o644)
                    f.write(self.header)
                f.write(text)
                size = f.tell()
            if size >= self.max_bytes:
                self.path.replace(previous_path(self.path))

    def files(self) -> list[Path]:
        return [p for p in (previous_path(self.path), self.path) if p.exists()]


def tail(paths: list[Path], max_lines: int) -> list[str]:
    lines: list[str] = []
    for path in paths:
        if path.exists():
            lines += path.read_text(encoding="utf-8").splitlines()
    return lines[-max_lines:]
