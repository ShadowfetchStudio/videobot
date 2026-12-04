"""Desktop worker supervises a process group, allowing bounded stop and cleanup."""

import os
import threading
import time
import uuid

from PySide6.QtCore import QThread, Signal

from .runtime import redact, run_task_subprocess, terminate_process_tree
from .storage import Store


class TaskWorker(QThread):
    event = Signal(dict)

    def __init__(self, request, parent=None):
        super().__init__(parent)
        self.request = dict(request)
        self.owner = uuid.uuid4().hex
        self.request["owner"] = self.owner
        self._stop = threading.Event()

    def stop(self):
        self._stop.set()

    def run(self):
        seen_result = False
        stopped_at = None

        def handle_event(event):
            nonlocal seen_result
            seen_result |= event["type"] in ("result", "error")
            self.event.emit(event)

        def on_tick(process, cancel_path):
            nonlocal stopped_at
            if self._stop.is_set():
                cancel_path.touch(exist_ok=True)
                stopped_at = stopped_at or time.monotonic()
                if process.poll() is None and time.monotonic() - stopped_at > 2:
                    self._kill_tree(process)

        def before_spawn():
            if self._stop.is_set():
                self.event.emit({"type": "result", "status": "cancelled"})
                return True
            return False

        try:
            returncode = run_task_subprocess(
                self.request,
                handle_event,
                on_tick=on_tick,
                env={**os.environ, "PYTHONUNBUFFERED": "1"},
                before_spawn=before_spawn,
            )
            if returncode is not None and not seen_result:
                self.event.emit(
                    {
                        "type": "result",
                        "status": "cancelled" if self._stop.is_set() else "failed",
                        "message": "Stopped." if self._stop.is_set() else f"Worker exited with status {returncode}.",
                    }
                )
        except Exception as exc:
            self.event.emit({"type": "error", "message": redact(exc)})
        finally:
            if self.request.get("action") == "run":
                store = Store(self.request.get("db"))
                try:
                    store.interrupt_owner(self.owner)
                finally:
                    store.close()

    _kill_tree = staticmethod(terminate_process_tree)
