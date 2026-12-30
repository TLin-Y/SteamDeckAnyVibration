import logging
import os
import platform
import re
import threading
from collections.abc import Callable
from dataclasses import dataclass

from capture.kprobe import virtual_pad_rumble
from capture.trace_worker import TraceWorker
from device.virtual_pad import NAME_PREFIX

LINE = re.compile(rb"-(\d+)\s+\[\d+\].*?: (upload|play|erase): \([^)]*\) pad=\"" + NAME_PREFIX.encode()
                  + rb"(\d+)\" (.*)")


@dataclass(frozen=True)
class PadEvent:
    thread: int
    kind: str
    pad: int
    effect: int
    strong: int = 0
    weak: int = 0
    value: int = 0


def parse_pad_line(line: bytes) -> PadEvent | None:
    match = LINE.search(line)
    if not match:
        return None
    fields = {key: int(value) for key, value in (pair.split(b"=") for pair in match[4].split())}
    return PadEvent(int(match[1]), match[2].decode(), int(match[3]), fields[b"id"],
                    fields.get(b"strong", 0), fields.get(b"weak", 0), fields.get(b"value", 0))


def is_own_thread(thread: int) -> bool:
    return thread == threading.get_native_id() or os.path.exists(f"/proc/self/task/{thread}")


class PadProbe(TraceWorker):
    def __init__(self, on_event: Callable[[PadEvent], None], log: logging.Logger) -> None:
        super().__init__("pad capture", virtual_pad_rumble(platform.machine()), log)
        self.on_event = on_event

    def handle_line(self, line: bytes) -> None:
        event = parse_pad_line(line)
        if event is not None and not is_own_thread(event.thread):
            self.on_event(event)
