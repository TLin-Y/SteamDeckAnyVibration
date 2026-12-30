import logging
import os
import time
import unittest

from support import TempDirTest

from capture.commands import Rumble
from helper.settings import DEFAULTS, Settings
from logger.plugin_logger import enforce_disk_budget, prune_decky_logs
from utils.rotating_file import RotatingFile, previous_path, tail
from utils.steam_games import running_game
from vibration.replay import CLIP_S, CLIPS_KEPT, ClipStore, RumbleRecorder, clip_summary
from vibration.timeline import INPUT, MEASURED, NO_SIDE, Timeline


class SettingsTests(TempDirTest):
    def test_device_defaults_apply_until_the_user_saves(self) -> None:
        path, log = self.root / "settings.json", logging.getLogger("test")
        self.assertEqual(Settings(path, log).values, DEFAULTS)
        settings = Settings(path, log, {"gain_db": 0})
        self.assertEqual(settings.values["gain_db"], 0)
        settings.save({**settings.values, "gain_db": -6})
        self.assertEqual(Settings(path, log, {"gain_db": 0}).values["gain_db"], -6)


class RotatingFileTests(TempDirTest):
    def test_rotates_into_one_older_file(self) -> None:
        f = RotatingFile(self.root / "cap.log", 100, "header\n")
        for i in range(30):
            f.write(f"line {i:02d} xxxxxxxx\n")
        f.write("last\n")
        self.assertEqual([p.name for p in f.files()], ["cap.1.log", "cap.log"])
        self.assertTrue((self.root / "cap.log").read_text().startswith("header\n"))
        self.assertEqual(tail(f.files(), 1), ["last"])
        self.assertEqual(previous_path(self.root / "a.csv").name, "a.1.csv")


class SteamGameTests(TempDirTest):
    def test_running_game_name_comes_from_its_library(self) -> None:
        proc, steam, card = self.root / "proc", self.root / "steam", self.root / "card"
        (proc / "4242").mkdir(parents=True)
        cmdline = b"reaper\x00SteamLaunch\x00AppId=1580790\x00--\x00game.exe\x00"
        (proc / "4242" / "cmdline").write_bytes(cmdline)
        (steam / "steamapps").mkdir(parents=True)
        (steam / "steamapps" / "libraryfolders.vdf").write_text(f'"path"\t\t"{card.as_posix()}"')
        (card / "steamapps").mkdir(parents=True)
        manifest = card / "steamapps" / "appmanifest_1580790.acf"
        manifest.write_text('"name"\t\t"NINJA GAIDEN Σ2"', encoding="utf-8")
        self.assertEqual(running_game(steam, proc), "NINJA GAIDEN Σ2")
        (proc / "4242" / "cmdline").write_bytes(b"bash\x00")
        self.assertIsNone(running_game(steam, proc))


class ReplayStorageTests(TempDirTest):
    def test_last_clip_ends_at_the_last_rumble(self) -> None:
        recorder = RumbleRecorder(self.root)
        for t in (0.0, 5.0, 12.0, 20.0):
            recorder.events.append((t, 8000, 100, 200, 5, 5))
        clip = recorder.last_clip()
        self.assertEqual([row[0] for row in clip], [0.0, 8.0])
        self.assertLessEqual(clip[-1][0], CLIP_S)

    def test_recording_without_a_game_still_works(self) -> None:
        recorder = RumbleRecorder(self.root)
        recorder.record(Rumble(1, 8000, 1, 2, 5, 5))
        self.assertEqual(len(recorder.events), 1)

    def test_store_keeps_the_newest_clips(self) -> None:
        store = ClipStore(self.root / "clips.json")
        for i in range(CLIPS_KEPT + 1):
            clip = {"saved": f"2026-12-12 20:0{i}", "game": f"Game {i}", "events": [[0.0, 8000, 1, 1, 5, 5]]}
            store.add(clip)
        clips = store.load()
        self.assertEqual([c["game"] for c in clips], ["Game 3", "Game 2", "Game 1"])
        self.assertEqual(clip_summary(clips[0])["commands"], 1)


class TimelineTests(TempDirTest):
    def test_points_are_queried_and_written(self) -> None:
        timeline = Timeline(self.root / "timeline.csv")
        start = time.monotonic() - 1
        timeline.add(INPUT, 1, -3.1)
        timeline.add(MEASURED, NO_SIDE, -21.5)
        timeline.add(MEASURED, NO_SIDE, None)
        self.assertEqual(timeline.measured(start, time.monotonic() + 1), [-21.5])
        self.assertEqual(len(timeline.since(start, INPUT)), 1)
        timeline.flush()
        lines = (self.root / "timeline.csv").read_text().splitlines()
        self.assertEqual(lines[0], "time,series,side,value")
        self.assertTrue(lines[1].endswith(",game_input_db,left,-3.1"))
        self.assertTrue(lines[3].endswith(",measured_db,,"))


class LogFolderTests(TempDirTest):
    def test_disk_budget_removes_oldest_files_first(self) -> None:
        for i, name in enumerate(("old.log", "mid.log", "new.log")):
            path = self.root / name
            path.write_bytes(b"x" * 100)
            os.utime(path, (1000 + i, 1000 + i))
        enforce_disk_budget(self.root, budget=250)
        self.assertEqual(sorted(p.name for p in self.root.iterdir()), ["mid.log", "new.log"])

    def test_only_newest_decky_logs_are_kept(self) -> None:
        for name in ("2026-12-12 18.00.00.log", "2026-12-12 19.00.00.log", "2026-12-12 20.00.00.log",
                     "2026-12-12 21.00.00.log", "plugin.log"):
            (self.root / name).write_text("")
        prune_decky_logs(self.root)
        self.assertEqual(sorted(p.name for p in self.root.iterdir()),
                         ["2026-12-12 19.00.00.log", "2026-12-12 20.00.00.log", "2026-12-12 21.00.00.log",
                          "plugin.log"])


if __name__ == "__main__":
    unittest.main()
