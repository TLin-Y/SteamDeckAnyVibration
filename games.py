import glob
import os
import re

APP_ID = re.compile(rb"SteamLaunch\x00AppId=(\d+)")
LIBRARY_PATH = re.compile(r'"path"\s+"([^"]+)"')
APP_NAME = re.compile(r'"name"\s+"([^"]+)"')


def running_app_id():
    for cmdline in glob.glob("/proc/[0-9]*/cmdline"):
        try:
            with open(cmdline, "rb") as f:
                match = APP_ID.search(f.read())
        except OSError:
            continue
        if match:
            return match.group(1).decode()
    return None


def app_name(app_id, steam_root):
    libraries = [steam_root]
    try:
        with open(os.path.join(steam_root, "steamapps", "libraryfolders.vdf"), encoding="utf-8") as f:
            libraries += LIBRARY_PATH.findall(f.read())
    except OSError:
        pass
    for library in libraries:
        try:
            with open(os.path.join(library, "steamapps", f"appmanifest_{app_id}.acf"), encoding="utf-8") as f:
                match = APP_NAME.search(f.read())
        except OSError:
            continue
        if match:
            return match.group(1)
    return f"App {app_id}"


def running_game(steam_root):
    app_id = running_app_id()
    return app_name(app_id, steam_root) if app_id else None
