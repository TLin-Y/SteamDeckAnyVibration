import re
from pathlib import Path

APP_ID = re.compile(rb"SteamLaunch\x00AppId=(\d+)")
LIBRARY_PATH = re.compile(r'"path"\s+"([^"]+)"')
APP_NAME = re.compile(r'"name"\s+"([^"]+)"')


def running_app_id(proc: Path = Path("/proc")) -> str | None:
    for cmdline in proc.glob("[0-9]*/cmdline"):
        try:
            match = APP_ID.search(cmdline.read_bytes())
        except OSError:
            continue
        if match:
            return match.group(1).decode()
    return None


def app_name(app_id: str, steam_root: Path) -> str:
    libraries = [steam_root]
    try:
        libraries += [Path(p) for p in LIBRARY_PATH.findall(
            (steam_root / "steamapps" / "libraryfolders.vdf").read_text(encoding="utf-8"))]
    except OSError:
        pass
    for library in libraries:
        try:
            manifest = library / "steamapps" / f"appmanifest_{app_id}.acf"
            match = APP_NAME.search(manifest.read_text(encoding="utf-8"))
        except OSError:
            continue
        if match:
            return match.group(1)
    return f"App {app_id}"


def running_game(steam_root: Path, proc: Path = Path("/proc")) -> str | None:
    app_id = running_app_id(proc)
    return app_name(app_id, steam_root) if app_id else None
