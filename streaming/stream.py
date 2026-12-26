"""Turn a YouTube URL into a URL that VLC can play."""
from typing import Any

import yt_dlp

from . import config


class StreamError(Exception):
    """No playable stream could be found."""


def pick_url(info: dict[str, Any]) -> str | None:
    playable = info.get("url")
    if not playable and info.get("requested_formats"):
        playable = info["requested_formats"][0].get("url")
    return playable


def resolve_stream_url(url: str) -> str:
    try:
        with yt_dlp.YoutubeDL(config.YDL_OPTS) as ydl:
            info = ydl.extract_info(url, download=False)
    except Exception as ex:
        raise StreamError(f"Could not read {url}: {ex}") from ex
    playable = pick_url(info or {})
    if not playable:
        raise StreamError(f"No playable stream URL found for {url}")
    return playable
