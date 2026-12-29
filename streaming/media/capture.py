"""Save folders, file names and the capture thread."""

import logging
import os
import time
from collections.abc import Callable
from threading import Event

from PyQt5 import QtCore

from .. import config
from ..channels.model import ChannelList

log = logging.getLogger(__name__)


def ensure_folders(root: str, channels: ChannelList) -> None:
    """Create the save folder and its channel subfolders."""
    if not os.path.exists(root):
        os.makedirs(root)
        with open(
            os.path.join(root, config.README_NAME), "w", encoding="utf-8"
        ) as readme:
            readme.write(config.README_TEXT)
    for folder in [c.folder for c in channels.items] + [config.OTHERS_FOLDER]:
        os.makedirs(os.path.join(root, folder), exist_ok=True)


def channel_dir(root: str, channels: ChannelList, url: str) -> str:
    return os.path.join(root, channels.folder_for(url))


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

    def __init__(
        self,
        snapshot: Callable[[str], bool],
        interval: float,
        count: int,
        folder: str,
        prefix: str | None,
    ) -> None:
        super().__init__()
        self._snapshot = snapshot
        self._interval = interval
        self._count = count
        self._folder = folder
        self._prefix = prefix
        self._stop_flag = Event()

    def run(self) -> None:
        consecutive_failures = 0
        while not self._stop_flag.wait(self._interval):
            path = image_path(self._folder, self._prefix, time.localtime())
            try:
                saved = self._snapshot(path)
            except Exception:
                consecutive_failures += 1
                if consecutive_failures == 1 or consecutive_failures % 10 == 0:
                    log.exception(
                        "Snapshot error (count=%d): %s", consecutive_failures, path
                    )
                continue
            if not saved:
                consecutive_failures += 1
                if consecutive_failures == 1 or consecutive_failures % 10 == 0:
                    log.warning(
                        "Snapshot failed (count=%d): %s", consecutive_failures, path
                    )
                continue
            consecutive_failures = 0
            self._count += 1
            self.captured.emit(self._count)

    def stop(self) -> None:
        self._stop_flag.set()
