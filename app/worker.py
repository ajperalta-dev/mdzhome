import logging
import signal
from threading import Event
from typing import Callable

from .sync import run_sync

log = logging.getLogger('mdz.worker')


def serve_worker(poll_seconds: int, stop: Event | None = None, runner: Callable = run_sync) -> None:
    stop = stop if stop is not None else Event()
    previous = {}

    def shutdown(signum, frame):
        log.info('worker_shutdown_requested: se detiene la recolección y se conserva la cola')
        stop.set()

    try:
        for sig in (signal.SIGTERM, signal.SIGINT):
            previous[sig] = signal.signal(sig, shutdown)
        log.info('worker_ready: esperando solicitudes persistidas')
        while not stop.is_set():
            try:
                runner(requested_only=True, stop_event=stop)
            except Exception:
                log.error('Falla de worker o base de datos; se reintentará, sin exponer credenciales')
            stop.wait(poll_seconds)
    finally:
        for sig, handler in previous.items():
            signal.signal(sig, handler)
        log.info('worker_stopped')
