"""Custom channel icons: read a file or link, keep a small PNG copy."""

import logging
import os
import uuid
from threading import Thread
from urllib.request import Request, urlopen

from PyQt5 import QtCore, QtGui

from . import config

log = logging.getLogger(__name__)

FOLDER = "assets/channel_icons"
MAX_DOWNLOAD = 2 * 1024 * 1024
SIZE = 64


class IconError(ValueError):
    """An image that cannot be used; the message is shown to the user."""


def shown_path(icon: str) -> str:
    """The icon to draw: the app icon when the file has gone."""
    return icon if os.path.isfile(icon) else config.APP_ICON


def is_built_in(path: str) -> bool:
    name = os.path.basename(path)
    return any(os.path.basename(c.icon) == name for c in config.DEFAULT_CHANNELS)


def default_icon(channel_id: int | None = None) -> str:
    return next(
        (c.icon for c in config.DEFAULT_CHANNELS if c.id == channel_id), config.APP_ICON
    )


def is_link(source: str) -> bool:
    return source.lower().startswith(("http://", "https://"))


def read(source: str) -> bytes:
    try:
        if not is_link(source):
            with open(source, "rb") as file:
                return file.read()
        request = Request(source, headers={"User-Agent": "Mozilla/5.0"})
        with urlopen(request, timeout=15) as response:
            data = response.read(MAX_DOWNLOAD + 1)
    except Exception as ex:
        log.warning("Cannot read icon %s: %s", source, ex)
        raise IconError("Couldn't get that image. Check the file or link.") from ex
    if len(data) > MAX_DOWNLOAD:
        raise IconError("The linked image is over 2 MB.")
    return data


def to_png(data: bytes) -> bytes:
    """A small PNG made from PNG or JPG data."""
    image = QtGui.QImage()
    if data.startswith((b"\x89PNG", b"\xff\xd8\xff")):
        image.loadFromData(data)
    if image.isNull():
        raise IconError("Use a PNG or JPG image (a direct link, not a web page).")
    image = image.scaled(
        SIZE, SIZE, QtCore.Qt.KeepAspectRatio, QtCore.Qt.SmoothTransformation
    )
    output = QtCore.QBuffer()
    output.open(QtCore.QIODevice.WriteOnly)
    image.save(output, "PNG")
    return bytes(output.data())


def save(root: str, name: str, png: bytes) -> str:
    """Write a new copy; returns the path to keep in the database."""
    os.makedirs(os.path.join(root, FOLDER), exist_ok=True)
    relative = f"{FOLDER}/{name}_Logo-{uuid.uuid4().hex[:8]}.png"
    with open(os.path.join(root, relative), "wb") as file:
        file.write(png)
    return relative


def discard(root: str, path: str) -> None:
    """Remove a copy made by save(); built-in logos and other folders are left alone."""
    folder = os.path.abspath(os.path.join(root, FOLDER))
    full = os.path.abspath(path)
    if os.path.dirname(full) != folder or is_built_in(full):
        return
    try:
        os.remove(path)
    except OSError as ex:
        log.warning("Cannot remove %s: %s", path, ex)


class IconLoader(QtCore.QObject):
    """read() and to_png() in the background, so a slow link cannot freeze the window."""

    loaded = QtCore.pyqtSignal(bytes)
    failed = QtCore.pyqtSignal(str)
    _done = QtCore.pyqtSignal(int, object)  # request number, PNG bytes or IconError

    def __init__(self, parent: QtCore.QObject | None = None) -> None:
        super().__init__(parent)
        self.pending = False
        self._request = 0
        self._done.connect(self._deliver)

    def load(self, source: str) -> None:
        self._request += 1
        self.pending = True
        Thread(target=self._work, args=(self._request, source), daemon=True).start()

    def cancel(self) -> None:
        self._request += 1
        self.pending = False

    def _work(self, request: int, source: str) -> None:
        try:
            result: object = to_png(read(source))
        except IconError as ex:
            result = ex
        self._done.emit(request, result)

    def _deliver(self, request: int, result: object) -> None:
        if request != self._request:
            return
        self.pending = False
        if isinstance(result, bytes):
            self.loaded.emit(result)
        else:
            self.failed.emit(str(result))
