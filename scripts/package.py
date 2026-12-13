import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FILES = [
    "main.py",
    "plugin.json",
    "package.json",
    "README.md",
    "LICENSE",
    "LICENSE-Decky-Plugin-Template.txt",
    "dist/index.js",
]
PACKAGES = ["capture", "device", "helper", "logger", "utils", "vibration"]


def plugin_files() -> list[Path]:
    files = [ROOT / f for f in FILES]
    for package in PACKAGES:
        files += sorted((ROOT / package).glob("*.py"))
    return files


def main() -> None:
    plugin = json.loads((ROOT / "plugin.json").read_text())
    name, version = plugin["name"], plugin["version"]
    files = plugin_files()
    missing = [str(f.relative_to(ROOT)) for f in files if not f.is_file()]
    if missing:
        sys.exit(f"Missing files (run the rollup build first?): {', '.join(missing)}")
    out = ROOT / "out" / f"{name}-{version}.zip"
    out.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for f in files:
            z.write(f, f"{name}/{f.relative_to(ROOT).as_posix()}")
    print(out)


if __name__ == "__main__":
    main()
