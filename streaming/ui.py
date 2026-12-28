"""Main window: widgets, layout and wiring."""

import logging
import os
import sqlite3
from os.path import expanduser

from PyQt5 import QtCore, QtGui, QtWidgets
from PyQt5.QtWidgets import QFileDialog, QMainWindow

from . import capture, config
from .channel_bar import ChannelBar
from .channels import ChannelStore
from .dialog import ChannelDialog
from .player import VlcPlayer, Worker
from .stream import StreamLoader

log = logging.getLogger(__name__)


def window_size(width: int, extra_w: int, extra_h: int, max_h: int) -> tuple[int, int]:
    """Window size with a 16:9 video area; `extra` is what surrounds the video."""
    height = extra_h + round((width - extra_w) * 9 / 16)
    if height > max_h:  # too tall for the screen: shrink both sides
        height = max_h
        width = extra_w + round((height - extra_h) * 16 / 9)
    return width, height


class LiveStreamGui(QMainWindow):
    def __init__(self, player: VlcPlayer, store: ChannelStore | None = None) -> None:
        super().__init__()

        self.player = player
        self.store = store or ChannelStore(config.DB_FILE)
        self.loader = StreamLoader(self)
        self.worker = Worker(self)  # VLC calls that can block run here
        self._url: str | None = None
        self._starting: str | None = None  # URL being handed to VLC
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

        self._create_widgets()
        self._setup_ui()
        self.duration_timer = QtCore.QTimer(self)  # ticks on the UI thread
        self.duration_timer.setInterval(1000)
        self.health_timer = QtCore.QTimer(self)
        self._connect()
        self.health_timer.start(config.HEALTH_MS)

    def _create_widgets(self) -> None:
        self.setObjectName("mainWindow")
        self.setWindowModality(QtCore.Qt.NonModal)
        self.setMinimumSize(800, 600)

        icon = QtGui.QIcon()
        icon.addPixmap(
            QtGui.QPixmap(config.APP_ICON), QtGui.QIcon.Normal, QtGui.QIcon.Off
        )
        self.setWindowIcon(icon)

        self.centralWidget = QtWidgets.QWidget(self)
        self.centralWidget.setObjectName("centralWidget")
        self.gridLayout = QtWidgets.QGridLayout(self.centralWidget)
        self.gridLayout.setObjectName("gridLayout")
        self.gridLayout.setContentsMargins(5, 5, 5, 5)
        self.gridLayout.setSpacing(5)

        self.VidLayout = QtWidgets.QVBoxLayout()
        self.vidFrame = QtWidgets.QFrame(self.centralWidget)
        self.vidFrame.setAttribute(QtCore.Qt.WA_DontCreateNativeAncestors)

        # Creation order below sets the Tab order.
        self.BtnExtLayout = QtWidgets.QHBoxLayout()
        self.BtnExtLayout.setContentsMargins(10, 10, 10, 10)
        self.BtnExtLayout.setObjectName("BtnExtLayout")
        self.BtnExtLayout.setSpacing(5)
        self.btn_manage = QtWidgets.QPushButton(self.centralWidget)
        self.btn_exit = QtWidgets.QPushButton(self.centralWidget)

        self.BtnLayout = QtWidgets.QHBoxLayout()
        self.btn_location = QtWidgets.QPushButton(self.centralWidget)
        self.btn_start = QtWidgets.QPushButton(self.centralWidget)
        self.btn_stop = QtWidgets.QPushButton(self.centralWidget)
        self.lbl_link = QtWidgets.QLabel(self.centralWidget)
        self.lbl_seconds = QtWidgets.QLabel(self.centralWidget)
        self.lbl_sec_info = QtWidgets.QLabel(self.centralWidget)
        self.lbl_duration = QtWidgets.QLabel(self.centralWidget)
        self.val_duration = QtWidgets.QLabel(self.centralWidget)
        self.spin_secs = QtWidgets.QSpinBox(self.centralWidget)
        self.txt_link = QtWidgets.QLineEdit(self.centralWidget)

        self.channel_bar = ChannelBar(self.centralWidget)

        self.OutLayout = QtWidgets.QHBoxLayout()
        self.lbl_img_count = QtWidgets.QLabel(self.centralWidget)
        self.val_img_count = QtWidgets.QLabel(self.centralWidget)

        self.statusbar = QtWidgets.QStatusBar(self)

        self.btn_start.setEnabled(False)
        self.btn_stop.setEnabled(False)

    def _connect(self) -> None:
        self.loader.loaded.connect(self._on_stream_loaded)
        self.loader.failed.connect(self._on_stream_failed)
        self.duration_timer.timeout.connect(self._tick)
        self.health_timer.timeout.connect(self._check_stream)
        # press enter after pasting url into text box
        self.txt_link.returnPressed.connect(lambda: self.play(self.txt_link.text()))
        self.btn_start.clicked.connect(self.start_capture)
        self.btn_stop.clicked.connect(self.stop_capture)
        self.channel_bar.picked.connect(self.play)
        self.btn_manage.clicked.connect(self.manage_channels)
        self.btn_location.clicked.connect(self.choose_directory)
        self.btn_exit.clicked.connect(self.close)
        self.statusbar.messageChanged.connect(self._on_message_changed)

    def _setup_ui(self) -> None:
        font = QtGui.QFont()
        font.setFamily("Century Gothic")
        font.setBold(False)
        font.setPointSize(8)

        font.setBold(True)
        self.lbl_seconds.setFont(font)
        self.lbl_seconds.setObjectName("lbl_seconds")
        self.BtnExtLayout.addWidget(self.lbl_seconds)

        font.setBold(False)
        self.spin_secs.setFont(font)
        self.spin_secs.setMinimum(1)
        self.spin_secs.setProperty("value", 1)
        self.spin_secs.setObjectName("spin_secs")
        self.BtnExtLayout.addWidget(self.spin_secs, 0, alignment=QtCore.Qt.AlignLeft)
        self.BtnExtLayout.setAlignment(QtCore.Qt.AlignVCenter)

        self.lbl_sec_info.setFont(font)
        self.lbl_sec_info.setStyleSheet("color: gray;")
        self.lbl_sec_info.setObjectName("lbl_sec_info")
        self.BtnExtLayout.addWidget(self.lbl_sec_info)

        sizePolicy = QtWidgets.QSizePolicy(
            QtWidgets.QSizePolicy.Minimum, QtWidgets.QSizePolicy.Minimum
        )
        sizePolicy.setHorizontalStretch(1)
        sizePolicy.setVerticalStretch(1)
        sizePolicy.setHeightForWidth(self.btn_exit.sizePolicy().hasHeightForWidth())

        self.btn_manage.setMinimumSize(QtCore.QSize(130, 25))
        self.btn_manage.setFont(font)
        self.btn_manage.setObjectName("btn_manage")
        self.BtnExtLayout.addWidget(self.btn_manage, 0, alignment=QtCore.Qt.AlignRight)

        self.btn_exit.setSizePolicy(sizePolicy)
        self.btn_exit.setMinimumSize(QtCore.QSize(100, 25))
        self.btn_exit.setFont(font)
        self.btn_exit.setObjectName("btn_exit")
        self.BtnExtLayout.addWidget(self.btn_exit, 0, alignment=QtCore.Qt.AlignRight)
        self.gridLayout.addLayout(self.BtnExtLayout, 10, 0, 1, 1)

        self.VidLayout.setContentsMargins(10, 10, 10, 10)
        self.VidLayout.setSpacing(5)
        self.VidLayout.setObjectName("VidLayout")

        self.vidFrame.setStyleSheet("border: 1px solid black; padding: 5px;")
        self.vidFrame.setFrameShape(QtWidgets.QFrame.Box)
        self.vidFrame.setFrameShadow(QtWidgets.QFrame.Raised)
        self.vidFrame.setObjectName("vidFrame")
        self.VidLayout.addWidget(self.vidFrame)
        self.gridLayout.addLayout(self.VidLayout, 0, 0, 1, 1)

        self.BtnLayout.setContentsMargins(10, 10, 10, 10)
        self.BtnLayout.setSpacing(5)
        self.BtnLayout.setObjectName("BtnLayout")

        font.setBold(True)
        self.lbl_link.setFont(font)
        self.lbl_link.setIndent(0)
        self.lbl_link.setObjectName("lbl_link")
        self.BtnLayout.addWidget(self.lbl_link, 0, alignment=QtCore.Qt.AlignLeft)
        self.BtnLayout.setAlignment(QtCore.Qt.AlignVCenter)

        font.setBold(False)
        self.txt_link.setFont(font)
        self.txt_link.setMinimumSize(QtCore.QSize(75, 25))
        self.txt_link.setFocus()
        self.txt_link.setObjectName("txt_link")
        self.BtnLayout.addWidget(self.txt_link)

        font.setBold(True)
        self.btn_location.setFont(font)
        self.btn_location.setMinimumSize(QtCore.QSize(150, 25))
        self.btn_location.setAutoFillBackground(False)
        self.btn_location.setObjectName("btn_location")
        self.BtnLayout.addWidget(self.btn_location)

        font.setBold(False)
        self.btn_start.setFont(font)
        self.btn_start.setMinimumSize(QtCore.QSize(100, 25))
        self.btn_start.setStyleSheet("background: lightgreen;")
        self.btn_start.setObjectName("btn_start")
        self.BtnLayout.addWidget(self.btn_start)

        self.btn_stop.setFont(font)
        self.btn_stop.setStyleSheet("background: red; color: white;")
        self.btn_stop.setObjectName("btn_stop")
        self.btn_stop.setMinimumSize(QtCore.QSize(100, 25))
        self.BtnLayout.addWidget(self.btn_stop)
        self.gridLayout.addLayout(self.BtnLayout, 2, 0, 1, 1)

        self.channel_bar.setFont(font)
        self.gridLayout.addWidget(self.channel_bar, 4, 0, 1, 1)

        self.OutLayout.setSizeConstraint(QtWidgets.QLayout.SetDefaultConstraint)
        self.OutLayout.setContentsMargins(10, 10, 10, 10)
        self.OutLayout.setSpacing(5)
        self.OutLayout.setObjectName("OutLayout")

        font.setBold(True)
        self.lbl_duration.setFont(font)
        self.lbl_duration.setMinimumSize(QtCore.QSize(0, 0))
        self.lbl_duration.setObjectName("lbl_duration")
        self.OutLayout.addWidget(self.lbl_duration, 0, QtCore.Qt.AlignLeft)

        font.setBold(False)
        self.val_duration.setFont(font)
        self.val_duration.setMinimumSize(QtCore.QSize(140, 0))
        self.val_duration.setStyleSheet("background-color: rgb(85, 255, 255);")
        self.val_duration.setAlignment(QtCore.Qt.AlignCenter)
        self.val_duration.setObjectName("val_duration")
        self.OutLayout.addWidget(self.val_duration, 0, QtCore.Qt.AlignLeft)
        self.OutLayout.setAlignment(QtCore.Qt.AlignVCenter)

        font.setBold(True)
        self.lbl_img_count.setFont(font)
        self.lbl_img_count.setMinimumSize(QtCore.QSize(0, 0))
        self.lbl_img_count.setLayoutDirection(QtCore.Qt.LeftToRight)
        self.lbl_img_count.setAlignment(QtCore.Qt.AlignRight)
        self.lbl_img_count.setObjectName("lbl_img_count")

        font.setBold(False)
        self.val_img_count.setFont(font)
        self.val_img_count.setMinimumSize(QtCore.QSize(140, 0))
        self.val_img_count.setStyleSheet("background-color: rgb(85, 255, 255);")
        self.val_img_count.setAlignment(QtCore.Qt.AlignCenter)
        self.val_img_count.setObjectName("val_img_count")
        self.OutLayout.addWidget(self.val_img_count, 0, QtCore.Qt.AlignRight)
        self.OutLayout.addWidget(self.lbl_img_count, 0, QtCore.Qt.AlignRight)

        self.OutLayout.setStretch(1, 1)
        self.gridLayout.addLayout(self.OutLayout, 5, 0, 1, 1)
        self.gridLayout.setRowStretch(0, 10)
        self.setCentralWidget(self.centralWidget)

        self.statusbar.setObjectName("statusbar")
        self.statusbar.setStyleSheet("color: red")
        self.setStatusBar(self.statusbar)

        self._init_text()

    def _init_text(self) -> None:
        self.setWindowTitle(config.APP_TITLE)
        self.lbl_seconds.setText("Capture Image Every:")
        self.lbl_sec_info.setText("sec")
        self.lbl_link.setText("Enter Link")
        self.lbl_duration.setText("Duration: ")
        self.lbl_img_count.setText("Images Captured")
        self.val_duration.setText("00:00:00")
        self.val_img_count.setText("0")
        self.txt_link.setPlaceholderText("Enter YouTube URL")
        self.btn_exit.setText("Exit")
        self.btn_location.setText("Select Save Location")
        self.btn_start.setText("Start")
        self.btn_stop.setText("Stop")
        self.btn_manage.setText("Manage Channels")
        self._show_channels()

    def _show_channels(self) -> None:
        self.channel_bar.set_channels(config.CHANNELS)
        previous: QtWidgets.QWidget = self.txt_link
        for button in [*self.channel_bar.buttons, self.channel_bar.more]:
            QtWidgets.QWidget.setTabOrder(previous, button)
            previous = button

    def manage_channels(self) -> None:
        dialog = ChannelDialog(self.store, self)
        dialog.changed.connect(self.reload_channels)
        dialog.exec_()
        dialog.deleteLater()

    def reload_channels(self) -> None:
        """Use the saved list, and bring the playing or loading video in line."""
        old = config.CHANNELS
        playing = self._starting or self._url
        loading = self.loader.pending
        try:
            config.CHANNELS = self.store.load()
        except (OSError, sqlite3.Error):
            log.exception("Cannot read %s", self.store.path)
            self.show_message("Couldn't read your channel list.")
            return
        self._show_channels()
        root = self.user_dir or config.BASE_DIR
        try:
            capture.ensure_folders(root)
        except OSError:
            log.exception("Cannot create folders in %s", root)
            self.show_message(f"Couldn't create channel folders in {root}.")

        def affected(
            url: str | None,
        ) -> tuple[config.Channel | None, config.Channel | None]:
            """(before, after) when `url` was a channel's link and no longer is."""
            before = next((c for c in old if c.url == url), None)
            if before is None or config.channel_for(url):
                return None, None
            return before, next((c for c in config.CHANNELS if c.id == before.id), None)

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
        elif was_playing and now_playing:
            self.play(now_playing.url)

        if self._url:  # a pasted link may have gained or lost its channel
            self.save_dir = capture.channel_dir(root, self._url)
            self.prefix = config.prefix_for(self._url)

    def _stop_playback(self) -> None:
        """Back to how the app opens: nothing playing."""
        self._generation += 1
        self._url = None
        self._starting = None
        self._reconnecting = False
        self._reset_health()
        self.prefix = None
        self.save_dir = self.user_dir or config.BASE_DIR
        self.btn_start.setEnabled(False)
        self.worker.run(self.player.stop, lambda _result: self.vidFrame.update())

    def show_message(self, message: str, temporary: bool = False) -> None:
        """Show a message; a temporary one gives way to the current activity."""
        self.statusbar.showMessage(message, config.MESSAGE_MS if temporary else 0)

    def _activity_message(self) -> str:
        """What is happening right now, or "" when nothing is."""
        if self._reconnecting:
            capturing = " Capture is still on." if self._capturing else ""
            return f"Reconnecting to {config.name_for(self._url)}...{capturing}"
        queued = self.loader.pending or self._starting
        if queued:
            return f"Loading {config.name_for(queued)}..."
        if self._capturing:
            return f"Capturing {config.name_for(self._url)}..."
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
            capture.ensure_folders(user_dir)
        except OSError:
            log.exception("Cannot create folders in %s", user_dir)
            self.show_message("Unable to use this folder. Choose another one.")
            return
        self.user_dir = user_dir
        self.save_dir = (
            user_dir if self._url is None else capture.channel_dir(user_dir, self._url)
        )
        log.info("Save location: %s", self.save_dir)
        self.show_message(f"Saving to {self.save_dir}", temporary=True)

    def play(self, url: str) -> None:
        if not url:
            self.show_message("Enter a YouTube URL first.", temporary=True)
            return
        name = config.name_for(url)
        if url == (self.loader.pending or self._starting):
            self.show_message(f"Still loading {name}...", temporary=True)
            return
        if url == (
            self._starting or self._url
        ):  # back to the video VLC has: drop the switch
            if self.loader.pending:
                self.loader.cancel()
                self._clear_other_link(url)
                self.btn_start.setEnabled(self._starting is None)
            self.show_message(f"{name} is already playing.", temporary=True)
            return

        message = f"Loading {name}..."
        if self._capturing:
            self.stop_capture()
            message = f"Capture stopped. {message}"
        self._reconnecting = False
        self.btn_start.setEnabled(False)
        self._clear_other_link(url)
        self.show_message(message)
        self.loader.load(url)

    def _clear_other_link(self, url: str) -> None:
        """Empty the text box unless it holds the link being used."""
        if self.txt_link.text() != url:
            self.txt_link.clear()

    def _on_stream_failed(self, url: str) -> None:
        name = config.name_for(url)
        if self._reconnecting:  # the health check tries again
            self.show_message(f"Couldn't reconnect to {name}. Retrying...")
            return
        current = self._starting or self._url
        if current is None:
            self.show_message(
                f"Couldn't load {name}. Try again; the URL may have expired."
            )
            return
        self.btn_start.setEnabled(self._starting is None)
        self.show_message(
            f"Couldn't load {name}. {config.name_for(current)} is still playing."
        )

    def _on_stream_loaded(self, url: str, stream_url: str) -> None:
        self._starting = url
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
        name = config.name_for(url)
        if not started:
            if self._reconnecting:
                self.show_message(f"Couldn't reconnect to {name}. Retrying...")
            else:
                self._url = None  # so picking it again retries
                self.show_message(f"Unable to play {name}.")
            return

        self._url = url
        self.save_dir = capture.channel_dir(self.user_dir or config.BASE_DIR, url)
        self.prefix = config.prefix_for(url)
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
        self._position: int | None = None  # at the last check
        self._progressed = False  # the video has moved since it was loaded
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
