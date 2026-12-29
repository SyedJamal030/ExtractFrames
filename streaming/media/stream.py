"""Turn a YouTube URL into a URL that VLC can play."""

import logging
from typing import Any

import yt_dlp
from PyQt5 import QtCore

from .. import config
from ..loader import BackgroundLoader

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


class StreamLoader(BackgroundLoader):
    """Resolve page URLs to stream URLs."""

    loaded = QtCore.pyqtSignal(str, str)
    failed = QtCore.pyqtSignal(str)

    def _fetch(self, source: str) -> str:
        try:
            return resolve_stream_url(source)
        except Exception:
            log.exception("Stream extraction error")
            return ""

    def _report(self, source: str, result: object) -> None:
        if result:
            self.loaded.emit(source, result)
        else:
            self.failed.emit(source)
