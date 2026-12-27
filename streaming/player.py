"""Thin wrapper around the VLC media player, and the thread that drives it."""

import logging
import os
import platform
from collections.abc import Callable
from queue import Queue
from threading import Lock, Thread

from PyQt5 import QtCore

log = logging.getLogger(__name__)


class PlayerError(Exception):
    """VLC could not be loaded or started."""


class VlcPlayer:
    def __init__(self) -> None:
        self._lock = Lock()  # held while VLC is busy with a video
        try:
            import vlc  # imported here so a missing VLC can be reported

            self._vlc = vlc
            self._instance = vlc.Instance()
            if self._instance is None:
                raise PlayerError("VLC did not start")
            self._instance.log_unset()
            self._player = self._instance.media_player_new()
        except PlayerError:
            raise
        except Exception as ex:
            raise PlayerError(f"VLC could not be loaded: {ex}") from ex

    def play_url(self, url: str, window_id: int) -> bool:
        """Play a stream inside the given window. Blocks, so use a Worker."""
        if not window_id:
            log.warning("Skipping play_url: invalid window_id %s", window_id)
            return False
        with self._lock:
            media = None
            try:
                media = self._instance.media_new(url)
                self._player.set_media(media)
                if self._player.is_playing():
                    self._player.stop()
                if platform.system() == "Windows":
                    self._player.set_hwnd(window_id)
                else:
                    self._player.set_xwindow(window_id)
                return self._player.play() != -1
            finally:
                if media is not None:
                    media.release()  # the player keeps its own reference

    def stop(self) -> None:
        """Blocks, so use a Worker."""
        with self._lock:
            self._player.stop()

    def snapshot(self, path: str) -> bool:
        """Save the current frame. False, without waiting, while VLC is busy."""
        if not self._lock.acquire(blocking=False):
            return False
        try:
            result = self._player.video_take_snapshot(0, path, 0, 0)
            # VLC can report success without writing anything
            return result == 0 and os.path.isfile(path)
        finally:
            self._lock.release()

    def status(self) -> tuple[str, int] | None:
        """("playing", "ended" or "other", position in ms), or None while VLC is busy."""
        if not self._lock.acquire(blocking=False):
            return None
        try:
            state = self._player.get_state()
            if state in (self._vlc.State.Ended, self._vlc.State.Error):
                name = "ended"
            elif state == self._vlc.State.Playing:
                name = "playing"
            else:
                name = "other"
            position = max(0, self._player.get_time())
            return name, position
        finally:
            self._lock.release()


class Worker(QtCore.QObject):
    """Run jobs one at a time on a background thread; report back on this object's thread."""

    _done = QtCore.pyqtSignal(object, object)  # callback, result

    def __init__(self, parent: QtCore.QObject | None = None) -> None:
        super().__init__(parent)
        self._jobs: Queue = Queue()
        self._state_lock = Lock()
        self._unfinished = 0
        self._done.connect(self._deliver)
        # daemon: a job stuck inside VLC does not keep the app open
        Thread(target=self._loop, daemon=True).start()

    @property
    def busy(self) -> bool:
        with self._state_lock:
            return self._unfinished > 0

    def run(self, job: Callable[[], object], done: Callable[[object], None]) -> None:
        with self._state_lock:
            self._unfinished += 1
        self._jobs.put((job, done))

    def _loop(self) -> None:
        while True:
            job, done = self._jobs.get()
            try:
                result = job()
            except Exception:
                log.exception("Player job failed")
                result = False
            self._done.emit(done, result)

    def _deliver(self, done: Callable[[object], None], result: object) -> None:
        with self._state_lock:
            self._unfinished = max(0, self._unfinished - 1)
        done(result)
