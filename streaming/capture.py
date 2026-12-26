"""Save folders, file names and the two timer threads."""
import logging
import os
import time
from collections.abc import Callable
from threading import Event

from PyQt5 import QtCore

from . import config

log = logging.getLogger(__name__)


def ensure_folders(root: str) -> None:
    """Create the save folder and its channel subfolders."""
    if not os.path.exists(root):
        os.makedirs(root)
        with open(os.path.join(root, config.README_NAME), "w", encoding="utf-8") as readme:
            readme.write(config.README_TEXT)
    for folder in [c.folder for c in config.CHANNELS] + [config.OTHERS_FOLDER]:
        os.makedirs(os.path.join(root, folder), exist_ok=True)


def channel_dir(root: str, url: str) -> str:
    return f"{root}/{config.folder_for(url)}/"


def image_path(folder: str, prefix: str | None, when: time.struct_time) -> str:
    stamp = time.strftime("%Y-%m-%d at %H.%M.%S", when)
    return os.path.join(folder, f"IMG_{prefix}_{stamp}.jpg")


def format_duration(seconds: int) -> str:
    minutes, secs = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


class CaptureThread(QtCore.QThread):
    """Take a snapshot every `interval` seconds."""

    captured = QtCore.pyqtSignal(int)

    def __init__(self, snapshot: Callable[[str], bool], interval: float,
                 count: int, folder: str, prefix: str | None) -> None:
        super().__init__()
        self._snapshot = snapshot
        self._interval = interval
        self._count = count
        self._folder = folder
        self._prefix = prefix
        self._stop_flag = Event()

    def run(self) -> None:
        while not self._stop_flag.wait(self._interval):
            self._count += 1
            path = image_path(self._folder, self._prefix, time.localtime())
            try:
                if not self._snapshot(path):
                    log.warning("Snapshot failed: %s", path)
            except Exception:
                log.exception("Snapshot error: %s", path)
            self.captured.emit(self._count)

    def stop(self) -> None:
        self._stop_flag.set()


class DurationThread(QtCore.QThread):
    """Call `on_tick` once a second.

    on_tick runs on this thread, as in the original (known bug, Phase 9).
    """

    def __init__(self, on_tick: Callable[[], None], tick: float = 1.0) -> None:
        super().__init__()
        self._on_tick = on_tick
        self._tick = tick
        self._stop_flag = Event()

    def run(self) -> None:
        while not self._stop_flag.wait(self._tick):
            try:
                self._on_tick()
            except Exception:
                log.exception("Duration update failed")

    def stop(self) -> None:
        self._stop_flag.set()
