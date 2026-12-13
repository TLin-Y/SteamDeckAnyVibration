import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FILES = ["main.py", "haptics.py", "capture.py", "timeline.py", "storage.py", "games.py", "plugin.json", "package.json", "README.md", "LICENSE", "dist/index.js"]


def main():
    plugin = json.loads((ROOT / "plugin.json").read_text())
    name, version = plugin["name"], plugin["version"]
    missing = [f for f in FILES if not (ROOT / f).is_file()]
    if missing:
        sys.exit(f"Missing files (run the rollup build first?): {', '.join(missing)}")
    out = ROOT / "out" / f"{name}-{version}.zip"
    out.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for f in FILES:
            z.write(ROOT / f, f"{name}/{f}")
    print(out)


if __name__ == "__main__":
    main()
