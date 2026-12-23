"""The research worker: takes runs from the queue and works on them.

It runs inside the API process by default (HS_WORKER=inline), which needs nothing but
PostgreSQL. To run workers on their own, set HS_WORKER=off for the API and start as many of
these as wanted:

    python -m huntscout.modules.research.worker
"""

import logging
import os
import signal
import threading
from collections.abc import Callable
from uuid import uuid4

from huntscout.core.config import Settings, get_settings
from huntscout.core.db import assert_rls_enforced, get_engine
from huntscout.modules.research import engine

log = logging.getLogger(__name__)

IDLE_SECONDS = 1.0


class Worker:
    def __init__(self, settings: Settings, name: str | None = None) -> None:
        self.settings = settings
        # A name for the lease only. It says nothing about the machine.
        self.name = name or f"worker-{os.getpid()}-{uuid4().hex[:8]}"

    def run_once(self) -> bool:
        """Works on one run until it has to wait. False when the queue had nothing."""
        return engine.work_once(self.name, self.settings)

    def run_forever(self, stop: threading.Event) -> None:
        while not stop.is_set():
            try:
                busy = self.run_once()
            except Exception:
                # The run keeps its state in the database; the lease runs out and it is
                # picked up again.
                log.exception("research worker: a run could not be worked on")
                busy = False
            if not busy:
                stop.wait(IDLE_SECONDS)


def start_inline(settings: Settings) -> Callable[[], None]:
    """Starts a worker in a thread of this process. Returns the function that stops it."""
    stop = threading.Event()
    thread = threading.Thread(
        target=Worker(settings).run_forever, args=(stop,), name="research-worker", daemon=True
    )
    thread.start()

    def shutdown() -> None:
        stop.set()
        thread.join(timeout=10)

    return shutdown


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    assert_rls_enforced(get_engine())
    stop = threading.Event()
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    worker = Worker(get_settings())
    log.info("research worker %s started", worker.name)
    worker.run_forever(stop)


if __name__ == "__main__":
    main()
