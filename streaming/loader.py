"""Run a slow lookup in the background, so the window does not freeze."""

from threading import Thread

from PyQt5 import QtCore


class BackgroundLoader(QtCore.QObject):
    """Only the latest request reports back.

    Subclasses define _fetch (background thread) and _report (this object's thread).
    """

    _done = QtCore.pyqtSignal(int, str, object)

    def __init__(self, parent: QtCore.QObject | None = None) -> None:
        super().__init__(parent)
        self.pending: str | None = None
        self._request = 0
        self._done.connect(self._deliver)

    def load(self, source: str) -> Thread:
        self._request += 1
        self.pending = source
        # daemon: an unfinished lookup does not keep the app open
        thread = Thread(target=self._work, args=(self._request, source), daemon=True)
        thread.start()
        return thread

    def cancel(self) -> None:
        """Ignore the result of any lookup still running."""
        self._request += 1
        self.pending = None

    def _fetch(self, source: str) -> object:
        raise NotImplementedError

    def _report(self, source: str, result: object) -> None:
        raise NotImplementedError

    def _work(self, request: int, source: str) -> None:
        self._done.emit(request, source, self._fetch(source))

    def _deliver(self, request: int, source: str, result: object) -> None:
        if request != self._request:
            return
        self.pending = None
        self._report(source, result)
