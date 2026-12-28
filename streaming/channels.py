"""Saved channels: a small SQLite database, plus the rules for names and links."""

import logging
import os
import re
import sqlite3
import time
from collections.abc import Generator
from contextlib import contextmanager
from urllib.parse import parse_qs, urlsplit, urlunsplit

from . import config
from .config import Channel

log = logging.getLogger(__name__)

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
_TABLE = """
CREATE TABLE IF NOT EXISTS channels (
    id     INTEGER PRIMARY KEY AUTOINCREMENT,
    name   TEXT NOT NULL UNIQUE COLLATE NOCASE,
    url    TEXT NOT NULL UNIQUE,
    folder TEXT NOT NULL UNIQUE,
    prefix TEXT NOT NULL,
    icon   TEXT NOT NULL
)
"""
_INSERT = (
    "INSERT INTO channels (id, name, url, folder, prefix, icon) VALUES (?,?,?,?,?,?)"
)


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


class ChannelStore:
    """Every method opens the database, does one job and closes it."""

    def __init__(self, path: str) -> None:
        self.path = path
        self.backup: str | None = None  # set when a damaged file was put aside

    @contextmanager
    def _open(self) -> Generator[sqlite3.Connection]:
        db = sqlite3.connect(self.path)
        try:
            with db:
                db.execute(_TABLE)
                yield db
        finally:
            db.close()

    def _read(self) -> tuple[Channel, ...]:
        with self._open() as db:
            query = (
                "SELECT name, url, folder, prefix, icon, id FROM channels ORDER BY id"
            )
            rows = db.execute(query).fetchall()
            if not rows:
                self._add_defaults(db)
                rows = db.execute(query).fetchall()
        return tuple(Channel(*row) for row in rows)

    @staticmethod
    def _add_defaults(db: sqlite3.Connection) -> None:
        db.executemany(
            _INSERT,
            [
                (c.id, c.name, c.url, c.folder, c.prefix, c.icon)
                for c in config.DEFAULT_CHANNELS
            ],
        )

    def load(self) -> tuple[Channel, ...]:
        """The saved channels. A damaged file is renamed and the defaults start again."""
        try:
            return self._read()
        except sqlite3.DatabaseError as ex:
            # Locked, read-only and the like are not damage: leave the file alone
            if isinstance(ex, sqlite3.OperationalError) and "no such column" not in str(
                ex
            ):
                raise
            self.backup = f"{self.path}.bak-{time.strftime('%Y%m%d-%H%M%S')}"
            log.error("Damaged channel list (%s), kept as %s", ex, self.backup)
            os.replace(self.path, self.backup)
            return self._read()

    def add(self, name: str, url: str) -> None:
        channels = self.load()
        name, url = check(name, url, channels)
        folder = folder_name(name, {c.folder for c in channels})
        self._write(_INSERT, (None, name, url, folder, folder.upper(), config.APP_ICON))

    def update(self, channel_id: int, name: str, url: str) -> None:
        """Folder, prefix and icon stay, so a channel's images stay together."""
        name, url = check(name, url, self.load(), channel_id)
        self._write(
            "UPDATE channels SET name = ?, url = ? WHERE id = ?",
            (name, url, channel_id),
        )

    def delete(self, channel_id: int) -> None:
        """Removes the channel only; its images are never touched."""
        self.load()  # so there is a list to delete from
        self._write("DELETE FROM channels WHERE id = ?", (channel_id,))

    def reset(self) -> None:
        with self._open() as db:
            db.execute("DELETE FROM channels")
            self._add_defaults(db)

    def _write(self, statement: str, values: tuple) -> None:
        try:
            with self._open() as db:
                db.execute(statement, values)
        except sqlite3.IntegrityError as ex:  # the database's own duplicate guard
            raise ChannelError("That name or link is already saved.") from ex
