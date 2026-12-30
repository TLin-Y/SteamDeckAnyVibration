import logging
import platform
import re
from collections.abc import Callable

from capture.kprobe import pad_reports
from capture.pad_probe import is_own_thread
from capture.trace_worker import TraceWorker

LINE = re.compile(rb"-(\d+)\s+\[\d+\].*?: report: .*? length=(\d+) id=\d+ d=\{([0-9a-fx,]+)\}")


def parse_report_line(line: bytes) -> tuple[int, bytes] | None:
    """The sending thread and the report, filled up to its real length."""
    match = LINE.search(line)
    if not match:
        return None
    return int(match[1]), bytes(int(b, 16) for b in match[3].split(b",")).ljust(int(match[2]), b"\x00")


class ReportProbe(TraceWorker):
    def __init__(self, on_report: Callable[[bytes], None], log: logging.Logger) -> None:
        super().__init__("report capture", pad_reports(platform.machine()), log)
        self.on_report = on_report

    def handle_line(self, line: bytes) -> None:
        parsed = parse_report_line(line)
        if parsed is not None and not is_own_thread(parsed[0]):
            self.on_report(parsed[1])
