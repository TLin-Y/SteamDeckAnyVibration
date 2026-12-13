import logging
import threading

STOP_TIMEOUT_S = 2


class Worker:
    def __init__(self, name: str, log: logging.Logger) -> None:
        self.name = name
        self.log = log
        self.stopping = threading.Event()
        self.error: str | None = None
        self._thread: threading.Thread | None = None

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> None:
        if self.running:
            return
        self.error = None
        self.stopping.clear()
        self._thread = threading.Thread(target=self._guarded_run, name=self.name, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self.stopping.set()
        if self._thread:
            self._thread.join(timeout=STOP_TIMEOUT_S)
        self._thread = None

    def _guarded_run(self) -> None:
        try:
            self.run()
        except Exception as error:
            self.error = f"{type(error).__name__}: {error}"
            self.log.exception("%s failed", self.name.capitalize())

    def run(self) -> None:
        raise NotImplementedError
