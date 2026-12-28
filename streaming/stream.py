"""Turn a YouTube URL into a URL that VLC can play."""

import logging
from threading import Lock, Thread
from typing import Any

import yt_dlp
from PyQt5 import QtCore

from . import config

log = logging.getLogger(__name__)


class StreamError(Exception):
    """No playable stream could be found."""


def pick_url(info: dict[str, Any]) -> str | None:
    playable = info.get("url")
    if not playable and info.get("requested_formats"):
        playable = info["requested_formats"][0].get("url")
    return playable


def resolve_stream_url(url: str) -> str:
    opts = dict(config.YDL_OPTS)
    opts.setdefault("socket_timeout", 15)
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=False)
    except Exception as ex:
        raise StreamError(f"Could not read {url}: {ex}") from ex
    playable = pick_url(info or {})
    if not playable:
        raise StreamError(f"No playable stream URL found for {url}")
    return playable


class StreamLoader(QtCore.QObject):
    """Resolve URLs in the background. Only the latest request reports back."""

    loaded = QtCore.pyqtSignal(str, str)  # page URL, stream URL
    failed = QtCore.pyqtSignal(str)  # page URL
    _done = QtCore.pyqtSignal(
        int, str, str
    )  # request number, page URL, stream URL or ""

    def __init__(self, parent: QtCore.QObject | None = None) -> None:
        super().__init__(parent)
        self._lock = Lock()
        self.pending: str | None = None  # URL being loaded
        self._request = 0
        self._done.connect(self._deliver)  # runs on this object's thread

    def load(self, url: str) -> Thread:
        with self._lock:
            self._request += 1
            request_id = self._request
            self.pending = url
        # daemon: an unfinished lookup does not keep the app open
        thread = Thread(target=self._resolve, args=(request_id, url), daemon=True)
        thread.start()
        return thread

    def cancel(self) -> None:
        """Ignore the result of any lookup still running."""
        with self._lock:
            self._request += 1
            self.pending = None

    def _resolve(self, request: int, url: str) -> None:
        try:
            stream_url = resolve_stream_url(url)
        except Exception:
            log.exception("Stream extraction error")
            stream_url = ""
        self._done.emit(request, url, stream_url)

    def _deliver(self, request: int, url: str, stream_url: str) -> None:
        with self._lock:
            if request != self._request:
                return
            self.pending = None
        if stream_url:
            self.loaded.emit(url, stream_url)
        else:
            self.failed.emit(url)
