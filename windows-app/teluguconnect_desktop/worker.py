"""Runs blocking API calls off the UI thread and reports back via Qt signals."""

from __future__ import annotations

from typing import Any, Callable

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal

from .api import ApiError, Failure


class _Signals(QObject):
    done = Signal(int, object)     # request id, result
    failed = Signal(int, object)   # request id, Failure


class _Job(QRunnable):
    def __init__(self, request_id: int, fn: Callable[[], Any], signals: _Signals):
        super().__init__()
        self.request_id, self.fn, self.signals = request_id, fn, signals

    def run(self) -> None:
        try:
            result = self.fn()
        except ApiError as exc:
            self.signals.failed.emit(self.request_id, exc.failure)
        except Exception:  # never crash the app; never log message text
            self.signals.failed.emit(self.request_id, Failure("server", "Something went wrong.", True))
        else:
            self.signals.done.emit(self.request_id, result)


class Worker(QObject):
    """Each call gets an id; callers ignore results of superseded requests."""

    done = Signal(int, object)
    failed = Signal(int, object)

    def __init__(self, pool: QThreadPool | None = None):
        super().__init__()
        self._pool = pool or QThreadPool.globalInstance()
        self._signals = _Signals()
        self._signals.done.connect(self.done)
        self._signals.failed.connect(self.failed)
        self._next = 0

    def submit(self, fn: Callable[[], Any]) -> int:
        self._next += 1
        self._pool.start(_Job(self._next, fn, self._signals))
        return self._next

    def wait(self, msecs: int = 30000) -> bool:
        return self._pool.waitForDone(msecs)
