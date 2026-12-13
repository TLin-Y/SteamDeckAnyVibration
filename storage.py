import os
import threading


def previous_path(path):
    root, ext = os.path.splitext(path)
    return f"{root}.1{ext}"


class RotatingFile:
    """Appends text; when the file passes max_bytes it becomes <name>.1<ext> (replacing the older one)."""

    def __init__(self, path, max_bytes, header=""):
        self.path = path
        self.max_bytes = max_bytes
        self.header = header
        self.lock = threading.Lock()

    def write(self, text):
        with self.lock:
            new = not os.path.exists(self.path)
            with open(self.path, "a", encoding="utf-8") as f:
                if new:
                    os.chmod(self.path, 0o644)
                    f.write(self.header)
                f.write(text)
                size = f.tell()
            if size >= self.max_bytes:
                os.replace(self.path, previous_path(self.path))

    def files(self):
        return [p for p in (previous_path(self.path), self.path) if os.path.exists(p)]
