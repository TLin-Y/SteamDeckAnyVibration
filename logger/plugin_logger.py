import logging
import threading
from logging.handlers import RotatingFileHandler
from pathlib import Path

from helper import PLUGIN_NAME

LOG_FILE = "plugin.log"
LOG_MAX_BYTES = 256 * 1024
DISK_BUDGET_BYTES = 40 * 1024 * 1024
DECKY_LOGS_KEPT = 3
# Decky writes one of these per plugin start and never removes them.
DECKY_LOG_PATTERN = "????-??-?? ??.??.??.log"

log = logging.getLogger(PLUGIN_NAME)


def prune_decky_logs(directory: Path) -> None:
    for old in sorted(directory.glob(DECKY_LOG_PATTERN))[:-DECKY_LOGS_KEPT]:
        old.unlink(missing_ok=True)


def enforce_disk_budget(directory: Path, budget: int = DISK_BUDGET_BYTES) -> None:
    files = [p for p in directory.iterdir() if p.is_file()]
    total = sum(p.stat().st_size for p in files)
    for path in sorted(files, key=lambda p: p.stat().st_mtime):
        if total <= budget:
            return
        total -= path.stat().st_size
        path.unlink()


def _log_thread_error(args: threading.ExceptHookArgs) -> None:
    name = args.thread.name if args.thread else "?"
    exc_info = (args.exc_type, args.exc_value, args.exc_traceback)
    log.error("Uncaught error in thread %s", name, exc_info=exc_info)


def setup(directory: Path) -> Path:
    path = directory / LOG_FILE
    if log.handlers:
        return path
    directory.mkdir(parents=True, exist_ok=True)
    enforce_disk_budget(directory)
    prune_decky_logs(directory)
    handler = RotatingFileHandler(path, maxBytes=LOG_MAX_BYTES, backupCount=1, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log.addHandler(handler)
    log.setLevel(logging.INFO)
    log.propagate = False
    threading.excepthook = _log_thread_error
    return path
