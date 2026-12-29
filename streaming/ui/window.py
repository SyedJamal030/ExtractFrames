"""Main window: what the controls do."""

import logging
import os
import sqlite3
from os.path import expanduser

from PyQt5 import QtCore, QtGui, QtWidgets
from PyQt5.QtWidgets import QFileDialog

from .. import config
from ..channels.model import Channel, ChannelList
from ..channels.store import ChannelStore
from ..media import capture
from ..media.player import VlcPlayer, Worker
from ..media.stream import StreamLoader
from .dialog import ChannelDialog
from .layout import MainLayout

log = logging.getLogger(__name__)

LINK_HINT = "Check the link and your connection, then try again. It may have expired."
RETRY_HINT = "Retrying..."


def window_size(width: int, extra_w: int, extra_h: int, max_h: int) -> tuple[int, int]:
    """Window size with a 16:9 video area; `extra` is what surrounds the video."""
    height = extra_h + round((width - extra_w) * 9 / 16)
    if height > max_h:  # too tall for the screen: shrink both sides
        height = max_h
        width = extra_w + round((height - extra_h) * 16 / 9)
    return width, height


class LiveStreamGui(MainLayout):
    def __init__(
        self,
        player: VlcPlayer,
        store: ChannelStore | None = None,
        channels: ChannelList | None = None,
    ) -> None:
        super().__init__()

        self.player = player
        self.store = store or ChannelStore(config.DB_FILE)
        self.channels = channels or ChannelList()
        self.loader = StreamLoader(self)
        self.worker = Worker(self)
        self._url: str | None = None
        self._panel_url: str | None = None  # link the message panel is about
        self._starting: str | None = None
        self._generation = 0  # raised on stop, so late VLC results are ignored
        self._reconnecting = False
        self._capturing = False
        self._closing = False
        self._closed = False
        self._sized = False
        self._reset_health()
        self.user_dir: str | None = None
        self.save_dir: str = config.BASE_DIR
        self.prefix: str | None = None
        self.count = 0
        self.seconds = 0
        self._capture_thread: capture.CaptureThread | None = None
        self._threads: list[QtCore.QThread] = []  # all started, so Exit can stop them

        self.build_ui()
        self._show_channels()
        self.duration_timer = QtCore.QTimer(self)
        self.duration_timer.setInterval(1000)
        self.health_timer = QtCore.QTimer(self)
        self._connect()
        self.health_timer.start(config.HEALTH_MS)

    def _connect(self) -> None:
        self.loader.loaded.connect(self._on_stream_loaded)
        self.loader.failed.connect(self._on_stream_failed)
        self.duration_timer.timeout.connect(self._tick)
        self.health_timer.timeout.connect(self._check_stream)
        self.txt_link.returnPressed.connect(lambda: self.play(self.txt_link.text()))
        self.btn_start.clicked.connect(self.start_capture)
        self.btn_stop.clicked.connect(self.stop_capture)
        self.channel_bar.picked.connect(self.play)
        self.btn_manage.clicked.connect(self.manage_channels)
        self.btn_location.clicked.connect(self.choose_directory)
        self.btn_exit.clicked.connect(self.close)
        self.statusbar.messageChanged.connect(self._on_message_changed)

    def _show_channels(self) -> None:
        self.channel_bar.set_channels(self.channels.items)
        previous: QtWidgets.QWidget = self.txt_link
        for button in [*self.channel_bar.buttons, self.channel_bar.more]:
            QtWidgets.QWidget.setTabOrder(previous, button)
            previous = button

    def manage_channels(self) -> None:
        dialog = ChannelDialog(self.store, self.channels, self)
        dialog.changed.connect(self.reload_channels)
        dialog.exec_()
        dialog.deleteLater()

    def reload_channels(self) -> None:
        """Use the saved list, and bring the playing or loading video in line."""
        old = self.channels.items
        playing = self._starting or self._url
        loading = self.loader.pending
        try:
            self.channels.items = self.store.load()
        except (OSError, sqlite3.Error):
            log.exception("Cannot read %s", self.store.path)
            self.show_message("Couldn't read your channel list.")
            return
        self._show_channels()
        root = self.user_dir or config.BASE_DIR
        try:
            capture.ensure_folders(root, self.channels)
        except OSError:
            log.exception("Cannot create folders in %s", root)
            self.show_message(f"Couldn't create channel folders in {root}.")

        def affected(
            url: str | None,
        ) -> tuple[Channel | None, Channel | None]:
            """(before, after) when `url` was a channel's link and no longer is."""
            before = next((c for c in old if c.url == url), None)
            if before is None or self.channels.channel_for(url):
                return None, None
            return before, next((c for c in self.channels.items if c.id == before.id), None)

        if affected(self._panel_url)[0]:
            self._show_video()

        was_loading, now_loading = affected(loading)
        if was_loading:
            self.loader.cancel()
        was_playing, now_playing = affected(playing)
        if was_playing:
            self._stop_playback()
            what = "link changed" if now_playing else "was deleted"
            name = was_playing.name
            self.show_message(f"Stopped: {name} {what}.", temporary=True)

        # The newest choice wins: what was loading, otherwise what was playing
        if loading:
            if was_loading and now_loading:
                self.play(now_loading.url)
            elif was_loading and not was_playing:  # keep the "Stopped" message
                self.btn_start.setEnabled(
                    self._url is not None and self._starting is None
                )
                self.show_message(self._activity_message())
            elif was_playing and not was_loading:  # stopping uncovered the video
                self._show_panel(loading, f"Loading {self.channels.name_for(loading)}...")
        elif was_playing and now_playing:
            self.play(now_playing.url)

        if self._url:  # a pasted link may have gained or lost its channel
            self.save_dir = capture.channel_dir(root, self.channels, self._url)
            self.prefix = self.channels.prefix_for(self._url)

    def _stop_playback(self) -> None:
        """Back to how the app opens: nothing playing."""
        self._generation += 1
        self._url = None
        self._starting = None
        self._reconnecting = False
        self._show_video()
        self._reset_health()
        self.prefix = None
        self.save_dir = self.user_dir or config.BASE_DIR
        self.btn_start.setEnabled(False)
        self.worker.run(self.player.stop, lambda _result: self.vidFrame.update())

    def show_message(self, message: str, temporary: bool = False) -> None:
        """Show a message; a temporary one gives way to the current activity."""
        self.statusbar.showMessage(message, config.MESSAGE_MS if temporary else 0)

    def _show_panel(self, url: str, title: str, hint: str = "") -> None:
        self._panel_url = url
        self.message_panel.set_text(title, hint)
        self.video_stack.setCurrentWidget(self.message_panel)

    def _show_video(self) -> None:
        self._panel_url = None
        self.video_stack.setCurrentWidget(self.vidFrame)

    def _activity_message(self) -> str:
        """What is happening right now, or "" when nothing is."""
        if self._reconnecting:
            capturing = " Capture is still on." if self._capturing else ""
            return f"Reconnecting to {self.channels.name_for(self._url)}...{capturing}"
        queued = self.loader.pending or self._starting
        if queued:
            return f"Loading {self.channels.name_for(queued)}..."
        if self._capturing:
            return f"Capturing {self.channels.name_for(self._url)}..."
        return ""

    def _on_message_changed(self, message: str) -> None:
        if not message:  # a temporary message has expired
            self.statusbar.showMessage(self._activity_message())

    def choose_directory(self) -> None:
        input_dir = QFileDialog.getExistingDirectory(
            None, "Select a folder:", expanduser("~")
        )
        if input_dir == "":
            return
        user_dir = os.path.join(input_dir, config.FOLDER_NAME)
        try:
            capture.ensure_folders(user_dir, self.channels)
        except OSError:
            log.exception("Cannot create folders in %s", user_dir)
            self.show_message("Unable to use this folder. Choose another one.")
            return
        self.user_dir = user_dir
        self.save_dir = (
            user_dir if self._url is None else capture.channel_dir(user_dir, self.channels, self._url)
        )
        log.info("Save location: %s", self.save_dir)
        self.show_message(f"Saving to {self.save_dir}", temporary=True)

    def play(self, url: str) -> None:
        if not url:
            self.show_message("Enter a YouTube URL first.", temporary=True)
            return
        name = self.channels.name_for(url)
        if url == (self.loader.pending or self._starting):
            self.show_message(f"Still loading {name}...", temporary=True)
            return
        if url == (
            self._starting or self._url
        ):  # back to the video VLC has: drop the switch
            if self.loader.pending:
                self.loader.cancel()
                self._show_video()
                self._clear_other_link(url)
                self.btn_start.setEnabled(self._starting is None)
            self.show_message(f"{name} is already playing.", temporary=True)
            return

        message = f"Loading {name}..."
        if self._capturing:
            self.stop_capture()
            message = f"Capture stopped. {message}"
        self._reconnecting = False
        self._show_panel(url, f"Loading {name}...")
        self.btn_start.setEnabled(False)
        self._clear_other_link(url)
        self.show_message(message)
        self.loader.load(url)

    def _clear_other_link(self, url: str) -> None:
        """Empty the text box unless it holds the link being used."""
        if self.txt_link.text() != url:
            self.txt_link.clear()

    def _on_stream_failed(self, url: str) -> None:
        name = self.channels.name_for(url)
        if self._reconnecting:  # the health check tries again
            self.show_message(f"Couldn't reconnect to {name}. Retrying...")
            self._show_panel(url, f"Couldn't reconnect to {name}", RETRY_HINT)
            return
        current = self._starting or self._url
        if current is None:
            self._show_panel(url, f"Couldn't load {name}", LINK_HINT)
            self.show_message(
                f"Couldn't load {name}. Try again; the URL may have expired."
            )
            return
        self._show_video()
        self.btn_start.setEnabled(self._starting is None)
        self.show_message(
            f"Couldn't load {name}. {self.channels.name_for(current)} is still playing."
        )

    def _on_stream_loaded(self, url: str, stream_url: str) -> None:
        self._starting = url
        self._show_video()
        window_id = int(self.vidFrame.winId())
        generation = self._generation
        self.worker.run(
            lambda: self.player.play_url(stream_url, window_id),
            lambda started: self._on_playing(url, started, generation),
        )

    def _on_playing(self, url: str, started: object, generation: int) -> None:
        if generation != self._generation:
            return
        if not self.worker.busy:
            self._starting = None
        if self._closing:
            return
        name = self.channels.name_for(url)
        if not started:
            if self._reconnecting:
                self.show_message(f"Couldn't reconnect to {name}. Retrying...")
                title, hint = f"Couldn't reconnect to {name}", RETRY_HINT
            else:
                self._url = None  # so picking it again retries
                self.show_message(f"Unable to play {name}.")
                title, hint = f"Unable to play {name}", LINK_HINT
            if not (self.loader.pending or self._starting):
                self._show_panel(url, title, hint)
            return

        self._url = url
        self.save_dir = capture.channel_dir(
            self.user_dir or config.BASE_DIR, self.channels, url
        )
        self.prefix = self.channels.prefix_for(url)
        self._reset_health()
        log.info("Playing %s", url)
        if self.loader.pending or self._starting:  # another video was picked meanwhile
            self.show_message(self._activity_message())
            return

        if self._capturing:
            self.show_message(self._activity_message())
        else:
            self.show_message(
                f"Playing {name}. Press Start to capture.", temporary=True
            )
        if self.txt_link.text() == url:  # keep anything typed while loading
            self.txt_link.clear()
        self.btn_start.setEnabled(not self._capturing)

    def _reset_health(self) -> None:
        self._position: int | None = None
        self._progressed = False
        self._bad_checks = 0

    def _check_stream(self) -> None:
        """Reload a stream that has ended, failed or stopped moving."""
        if self._url is None or self.loader.pending or self._starting:
            return
        status = self.player.status()
        if status is None:
            return
        state, position = status
        moved = position != self._position
        self._position = position
        if state != "ended" and moved and position > 0:
            self._progressed = True
            self._bad_checks = 0
            if self._reconnecting:
                self._reconnecting = False
                self._show_video()
                self.show_message(self._activity_message())
            return
        if state == "playing" and not self._progressed:
            return
        self._bad_checks += 1
        if self._bad_checks >= config.STALL_CHECKS:
            self._reconnect()

    def _reconnect(self) -> None:
        log.warning("Stream stopped (%s), reloading", self._url)
        self._bad_checks = 0
        self._reconnecting = True
        self.loader.load(self._url)
        name = self.channels.name_for(self._url)
        self._show_panel(self._url, f"Reconnecting to {name}...")
        self.show_message(self._activity_message())

    def start_capture(self) -> None:
        self._threads = [t for t in self._threads if t.isRunning()]
        self._capture_thread = capture.CaptureThread(
            self.player.snapshot,
            float(self.spin_secs.value()),
            self.count,
            self.save_dir,
            self.prefix,
        )
        self._capture_thread.captured.connect(self._on_captured)
        self._threads.append(self._capture_thread)
        self._capture_thread.start()
        self.duration_timer.start()
        self._capturing = True
        self._set_capturing(True)
        self.show_message(self._activity_message())
        log.info("Capture started: %s", self.save_dir)

    def stop_capture(self) -> None:
        if self._capture_thread is not None:
            self._capture_thread.stop()
        self.duration_timer.stop()
        self._capturing = False
        self._set_capturing(False)
        self.show_message("Capture stopped.", temporary=True)
        log.info("Capture stopped at %d images", self.count)

    def _set_capturing(self, capturing: bool) -> None:
        self.spin_secs.setEnabled(not capturing)
        self.btn_manage.setEnabled(not capturing)
        self.btn_location.setEnabled(not capturing)
        self.btn_start.setEnabled(not capturing)
        self.btn_stop.setEnabled(capturing)

    def _on_captured(self, count: int) -> None:
        self.count = count
        self.val_img_count.setText(f"Since begin: {count}")

    def _tick(self) -> None:
        self.seconds += 1
        self.val_duration.setText(capture.format_duration(self.seconds))

    def showEvent(self, event: QtGui.QShowEvent) -> None:
        super().showEvent(event)
        if not self._sized:  # once, so a size set by hand is kept
            self._sized = True
            self._fit_video_area()
            # Again once the layout has settled: rows can change height after showing
            QtCore.QTimer.singleShot(0, self._fit_video_area)

    def _fit_video_area(self) -> None:
        """Size the window from the laid out widgets, so font scaling is allowed for."""
        width, height = window_size(
            config.WINDOW_WIDTH,
            self.width() - self.vidFrame.width(),
            self.height() - self.vidFrame.height(),
            self._max_height(),
        )
        width = max(width, self.minimumSizeHint().width())
        self.setMinimumSize(
            min(self.minimumWidth(), width), min(self.minimumHeight(), height)
        )
        self.resize(width, height)

    def _max_height(self) -> int:
        title_bar = self.style().pixelMetric(QtWidgets.QStyle.PM_TitleBarHeight)
        return self.screen().availableGeometry().height() - title_bar

    def closeEvent(self, event: QtGui.QCloseEvent) -> None:
        if self._closed:
            super().closeEvent(event)
            return
        event.ignore()  # the video frame must outlive VLC
        if self._closing:
            return
        self._closing = True
        self.hide()
        self.health_timer.stop()
        self.duration_timer.stop()
        self.loader.cancel()
        for thread in self._threads:
            thread.stop()
        for thread in self._threads:
            thread.wait(2000)
        self._threads = [t for t in self._threads if t.isRunning()]
        QtCore.QTimer.singleShot(config.EXIT_TIMEOUT_MS, self._quit)
        self.worker.run(self.player.stop, lambda _result: self._quit())

    def _quit(self) -> None:
        if self._closed:
            return
        self._closed = True
        QtWidgets.QApplication.quit()
