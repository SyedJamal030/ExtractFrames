"""Rules for channel names, links and folder names."""

import re
from urllib.parse import parse_qs, urlsplit, urlunsplit

from .. import config
from .model import Channel

NAME_LENGTH = 30
_YOUTUBE_HOSTS = {
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "music.youtube.com",
    "youtube-nocookie.com",
    "www.youtube-nocookie.com",
}
_VIDEO_ID = re.compile(r"[A-Za-z0-9_-]{11}")
# Names Windows will not accept for a folder, and the folder for pasted links
_RESERVED = {config.OTHERS_FOLDER, "con", "prn", "aux", "nul"} | {
    f"{device}{n}" for device in ("com", "lpt") for n in range(1, 10)
}


class ChannelError(ValueError):
    """A name or link that cannot be saved; the message is shown to the user."""


def _youtube_id(host: str, path: str, query: str) -> str | None:
    parts = [part for part in path.split("/") if part]
    video = None
    if host == "youtu.be":
        video = parts[0] if parts else None
    elif host in _YOUTUBE_HOSTS:
        if parts == ["watch"]:
            video = parse_qs(query).get("v", [None])[0]
        elif len(parts) == 2 and parts[0] in ("live", "embed", "shorts", "v"):
            video = parts[1]
    return video if video and _VIDEO_ID.fullmatch(video) else None


def normalize_url(url: str) -> str:
    """One spelling per link, so the same link cannot be saved twice."""
    url = url.strip()
    try:
        parts = urlsplit(url)
        host = parts.hostname
    except ValueError:
        host = None
    if (
        not host
        or parts.scheme not in ("http", "https")
        or any(c.isspace() for c in url)
    ):
        raise ChannelError("Enter a link that starts with http:// or https://.")
    video = _youtube_id(host, parts.path, parts.query)
    if video:
        return f"https://youtu.be/{video}"
    user, at, address = parts.netloc.rpartition("@")
    address = address.lower()
    if host in _YOUTUBE_HOSTS:
        address = "www.youtube.com"
    return urlunsplit(
        (parts.scheme, user + at + address, parts.path or "/", parts.query, "")
    )


def check(
    name: str, url: str, channels: tuple[Channel, ...], channel_id: int | None = None
) -> tuple[str, str]:
    """Cleaned (name, url), or ChannelError. `channel_id` is the channel being edited."""
    name = " ".join(name.split())
    if not name:
        raise ChannelError("Enter a name.")
    if len(name) > NAME_LENGTH:
        raise ChannelError(f"Use a name of {NAME_LENGTH} characters or fewer.")
    others = [c for c in channels if c.id != channel_id]
    if any(c.name.casefold() == name.casefold() for c in others):
        raise ChannelError("A channel with this name already exists.")
    url = normalize_url(url)
    same = next((c for c in others if c.url == url), None)
    if same:
        raise ChannelError(f"{same.name} already uses this link.")
    return name, url


def folder_name(name: str, taken: set[str]) -> str:
    base = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_") or "channel"
    folder, number = base, 1
    while folder in taken or folder in _RESERVED:
        number += 1
        folder = f"{base}_{number}"
    return folder
