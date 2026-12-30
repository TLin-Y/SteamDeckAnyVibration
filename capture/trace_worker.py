import logging
import os
import select
import time

from capture.kprobe import Tracer
from utils.worker import Worker

POLL_MS = 500
RESTART_DELAYS_S = (1, 2, 5, 10, 30)
HEALTHY_RUN_S = 60


class TraceWorker(Worker):
    def __init__(self, name: str, tracer: Tracer, log: logging.Logger) -> None:
        super().__init__(name, log)
        self.tracer = tracer

    def handle_line(self, line: bytes) -> None:
        raise NotImplementedError

    def run(self) -> None:
        failures = 0
        while not self.stopping.is_set():
            started = time.monotonic()
            try:
                self._watch()
                self.error = None
            except Exception as error:
                self.error = f"{type(error).__name__}: {error}"
                self.log.exception("%s failed", self.name.capitalize())
            if self.stopping.is_set():
                return
            failures = 0 if time.monotonic() - started > HEALTHY_RUN_S else failures + 1
            delay = RESTART_DELAYS_S[min(failures, len(RESTART_DELAYS_S) - 1)]
            self.log.warning("%s restarting in %d s", self.name.capitalize(), delay)
            self.stopping.wait(delay)

    def _watch(self) -> None:
        fd = os.open(self.tracer.install(), os.O_RDONLY | os.O_NONBLOCK)
        try:
            self.log.info("%s running (kernel probe on %s)", self.name.capitalize(), self.tracer.functions)
            poller = select.poll()
            poller.register(fd, select.POLLIN)
            pending = b""
            while not self.stopping.is_set():
                if not poller.poll(POLL_MS):
                    continue
                try:
                    pending += os.read(fd, 65536)
                except BlockingIOError:
                    continue
                *lines, pending = pending.split(b"\n")
                for line in lines:
                    self.handle_line(line)
        finally:
            os.close(fd)
            self.tracer.remove()
