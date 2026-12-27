"""Main window: widgets, layout and wiring."""
import logging
import os
from os.path import expanduser

from PyQt5 import QtCore, QtGui, QtWidgets
from PyQt5.QtWidgets import QFileDialog, QMainWindow

from . import capture, config
from .player import VlcPlayer
from .stream import StreamLoader

log = logging.getLogger(__name__)


class LiveStreamGui(QMainWindow):

    def __init__(self, player: VlcPlayer) -> None:
        super().__init__()

        self.player = player
        self.loader = StreamLoader(self)
        self._url: str | None = None
        self.user_dir: str | None = None
        self.save_dir: str = config.BASE_DIR
        self.prefix: str | None = None
        self.count = 0
        self.seconds = 0
        self._capture_thread: capture.CaptureThread | None = None
        self._duration_thread: capture.DurationThread | None = None
        self._threads: list[QtCore.QThread] = []  # all started, so Exit can stop them

        self._create_widgets()
        self._setup_ui()
        self._connect()

    def _create_widgets(self) -> None:
        # Parent Window Initialization
        self.setObjectName("mainWindow")
        self.setWindowModality(QtCore.Qt.NonModal)
        self.setMinimumSize(800, 600)

        # Application Icon
        icon = QtGui.QIcon()
        icon.addPixmap(QtGui.QPixmap(config.APP_ICON), QtGui.QIcon.Normal, QtGui.QIcon.Off)
        self.setWindowIcon(icon)

        # Parent widget and grid layout for a responsive design
        self.centralWidget = QtWidgets.QWidget(self)
        self.centralWidget.setObjectName("centralWidget")
        self.gridLayout = QtWidgets.QGridLayout(self.centralWidget)
        self.gridLayout.setObjectName("gridLayout")
        self.gridLayout.setContentsMargins(5, 5, 5, 5)
        self.gridLayout.setSpacing(5)

        # Video frame
        self.VidLayout = QtWidgets.QVBoxLayout()
        self.vidFrame = QtWidgets.QFrame(self.centralWidget)
        self.vidFrame.setAttribute(QtCore.Qt.WA_DontCreateNativeAncestors)

        # Creation order below sets the Tab order.
        self.BtnExtLayout = QtWidgets.QHBoxLayout()
        self.BtnExtLayout.setContentsMargins(10, 10, 10, 10)
        self.BtnExtLayout.setObjectName("BtnExtLayout")
        self.BtnExtLayout.setSpacing(5)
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

        self.StandardButtonsLayout = QtWidgets.QHBoxLayout()
        self.channel_buttons = [QtWidgets.QPushButton(self.centralWidget) for _ in config.CHANNELS]

        self.OutLayout = QtWidgets.QHBoxLayout()
        self.lbl_img_count = QtWidgets.QLabel(self.centralWidget)
        self.val_img_count = QtWidgets.QLabel(self.centralWidget)

        self.statusbar = QtWidgets.QStatusBar(self)

        self.btn_start.setEnabled(False)
        self.btn_stop.setEnabled(False)

    def _connect(self) -> None:
        self.loader.loaded.connect(self._on_stream_loaded)
        self.loader.failed.connect(self._on_stream_failed)
        # press enter after pasting url into text box
        self.txt_link.returnPressed.connect(lambda: self.play(self.txt_link.text()))
        self.btn_start.clicked.connect(self.start_capture)
        self.btn_stop.clicked.connect(self.stop_capture)
        for button, channel in zip(self.channel_buttons, config.CHANNELS):
            button.clicked.connect(lambda _checked, url=channel.url: self.play(url))
        self.btn_location.clicked.connect(self.choose_directory)
        self.btn_exit.clicked.connect(self.close)
        self.statusbar.messageChanged.connect(self._on_message_changed)

    def _setup_ui(self) -> None:
        font = QtGui.QFont()
        font.setFamily("Century Gothic")
        font.setBold(False)
        font.setPointSize(8)

        # Label: Capture Image After Every ____ Seconds
        font.setBold(True)
        self.lbl_seconds.setFont(font)
        self.lbl_seconds.setObjectName("lbl_seconds")
        self.BtnExtLayout.addWidget(self.lbl_seconds)

        # Label: Seconds Selector
        font.setBold(False)
        self.spin_secs.setFont(font)
        self.spin_secs.setMinimum(1)
        self.spin_secs.setProperty("value", 1)
        self.spin_secs.setObjectName("spin_secs")
        self.BtnExtLayout.addWidget(self.spin_secs, 0, alignment=QtCore.Qt.AlignLeft)
        self.BtnExtLayout.setAlignment(QtCore.Qt.AlignVCenter)

        # Label: 'sec'
        self.lbl_sec_info.setFont(font)
        self.lbl_sec_info.setStyleSheet("color: gray;")
        self.lbl_sec_info.setObjectName("lbl_sec_info")
        self.BtnExtLayout.addWidget(self.lbl_sec_info)

        # Stretching Horizontal Layout Components for responsivness
        sizePolicy = QtWidgets.QSizePolicy(QtWidgets.QSizePolicy.Minimum, QtWidgets.QSizePolicy.Minimum)
        sizePolicy.setHorizontalStretch(1)
        sizePolicy.setVerticalStretch(1)
        sizePolicy.setHeightForWidth(self.btn_exit.sizePolicy().hasHeightForWidth())

        # Button: Exit
        self.btn_exit.setSizePolicy(sizePolicy)
        self.btn_exit.setMinimumSize(QtCore.QSize(100, 25))

        self.btn_exit.setFont(font)
        self.btn_exit.setObjectName("btn_exit")
        self.BtnExtLayout.addWidget(self.btn_exit, 0, alignment=QtCore.Qt.AlignRight)
        self.gridLayout.addLayout(self.BtnExtLayout, 10, 0, 1, 1)

        # Video Layout
        self.VidLayout.setContentsMargins(10, 10, 10, 10)
        self.VidLayout.setSpacing(5)
        self.VidLayout.setObjectName("VidLayout")

        # Video Frame [Where video will be loaded]
        self.vidFrame.setStyleSheet("border: 1px solid black; padding 5px;")
        self.vidFrame.setFrameShape(QtWidgets.QFrame.Box)
        self.vidFrame.setFrameShadow(QtWidgets.QFrame.Raised)
        self.vidFrame.setObjectName("vidFrame")

        self.VidLayout.addWidget(self.vidFrame)
        self.gridLayout.addLayout(self.VidLayout, 0, 0, 1, 1)

        # Button Layout: All Standard links [Buttons] are placed here
        self.BtnLayout.setContentsMargins(10, 10, 10, 10)
        self.BtnLayout.setSpacing(5)
        self.BtnLayout.setObjectName("BtnLayout")

        # Label: Link: Enter Link
        font.setBold(True)
        self.lbl_link.setFont(font)
        self.lbl_link.setIndent(0)
        self.lbl_link.setObjectName("lbl_link")
        self.BtnLayout.addWidget(self.lbl_link, 0, alignment=QtCore.Qt.AlignLeft)
        self.BtnLayout.setAlignment(QtCore.Qt.AlignVCenter)

        # Textbox: Place YouTube URL
        font.setBold(False)
        self.txt_link.setFont(font)
        self.txt_link.setMinimumSize(QtCore.QSize(75, 25))
        self.txt_link.setFocus()
        self.txt_link.setObjectName("txt_link")
        self.BtnLayout.addWidget(self.txt_link)

        # Button: Choose Location
        font.setBold(True)
        self.btn_location.setFont(font)
        self.btn_location.setMinimumSize(QtCore.QSize(150, 25))
        self.btn_location.setAutoFillBackground(False)
        self.btn_location.setObjectName("btn_location")
        self.BtnLayout.addWidget(self.btn_location)

        # Button: Start
        font.setBold(False)
        self.btn_start.setFont(font)
        self.btn_start.setMinimumSize(QtCore.QSize(100, 25))
        self.btn_start.setStyleSheet("background: lightgreen;")
        self.btn_start.setObjectName("btn_start")
        self.BtnLayout.addWidget(self.btn_start)

        # Button: Stop
        self.btn_stop.setFont(font)
        self.btn_stop.setStyleSheet("background: red; color: white;")
        self.btn_stop.setObjectName("btn_stop")
        self.btn_stop.setMinimumSize(QtCore.QSize(100, 25))

        # Layout: Adding Widget
        self.BtnLayout.addWidget(self.btn_stop)
        self.gridLayout.addLayout(self.BtnLayout, 2, 0, 1, 1)

        self.StandardButtonsLayout.setContentsMargins(10, 10, 10, 10)
        self.StandardButtonsLayout.setSpacing(50)
        self.StandardButtonsLayout.setObjectName("StandardButtonsLayout")

        # Channel buttons
        for button, channel in zip(self.channel_buttons, config.CHANNELS):
            icon = QtGui.QIcon()
            icon.addPixmap(QtGui.QPixmap(channel.icon), QtGui.QIcon.Normal, QtGui.QIcon.Off)
            button.setIcon(icon)
            button.setFont(font)
            button.setMinimumSize(QtCore.QSize(100, 35))
            button.setIconSize(QtCore.QSize(25, 25))
            self.StandardButtonsLayout.addWidget(button)
        self.gridLayout.addLayout(self.StandardButtonsLayout, 4, 0, 1, 1)

        self.OutLayout.setSizeConstraint(QtWidgets.QLayout.SetDefaultConstraint)
        self.OutLayout.setContentsMargins(10, 10, 10, 10)
        self.OutLayout.setSpacing(5)
        self.OutLayout.setObjectName("OutLayout")

        # Label: Duration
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

        # Label: Image Count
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

        # Layout: Adding all widgets
        self.OutLayout.setStretch(1, 1)
        self.gridLayout.addLayout(self.OutLayout, 5, 0, 1, 1)
        self.gridLayout.setRowStretch(0, 10)
        self.setCentralWidget(self.centralWidget)

        # Status Bar
        self.statusbar.setObjectName("statusbar")
        self.statusbar.setStyleSheet("color: red")
        self.setStatusBar(self.statusbar)

        # Setting up text & titles for all widgets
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
        for button, channel in zip(self.channel_buttons, config.CHANNELS):
            button.setText(channel.label)

    def show_message(self, message: str, temporary: bool = False) -> None:
        """Show a message; a temporary one gives way to the current activity."""
        self.statusbar.showMessage(message, config.MESSAGE_MS if temporary else 0)

    def _activity_message(self) -> str:
        """What is happening right now, or "" when nothing is."""
        if self.loader.pending:
            return f"Loading {config.name_for(self.loader.pending)}..."
        if self.btn_stop.isEnabled():  # capture is running
            return f"Capturing {config.name_for(self._url)}..."
        return ""

    def _on_message_changed(self, message: str) -> None:
        if not message:  # a temporary message has expired
            self.statusbar.showMessage(self._activity_message())

    def choose_directory(self) -> None:
        input_dir = QFileDialog.getExistingDirectory(None, "Select a folder:", expanduser("~"))
        if input_dir == "":
            return
        user_dir = os.path.join(input_dir + "/", config.BASE_DIR)
        try:
            capture.ensure_folders(user_dir)
        except OSError:
            log.exception("Cannot create folders in %s", user_dir)
            self.show_message("Unable to use this folder. Choose another one.")
            return
        self.user_dir = user_dir
        self.save_dir = user_dir if self._url is None else capture.channel_dir(user_dir, self._url)
        log.info("Save location: %s", self.save_dir)
        self.show_message(f"Saving to {self.save_dir}", temporary=True)

    def play(self, url: str) -> None:
        if not url:
            self.show_message("Enter a YouTube URL first.", temporary=True)
            return
        name = config.name_for(url)
        if url == self.loader.pending:
            self.show_message(f"Still loading {name}...", temporary=True)
            return
        if url == self._url:
            if self.loader.pending:  # back to the playing video: drop the switch
                self.loader.cancel()
                self._clear_other_link(url)
                self.btn_start.setEnabled(True)
            self.show_message(f"{name} is already playing.", temporary=True)
            return

        # Switching: nothing from the previous video may carry on
        message = f"Loading {name}..."
        if self.btn_stop.isEnabled():  # capture is running
            self.stop_capture()
            message = f"Capture stopped. {message}"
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
        if self._url is None:
            self.show_message(f"Couldn't load {name}. Try again; the URL may have expired.")
            return
        self.btn_start.setEnabled(True)
        self.show_message(f"Couldn't load {name}. {config.name_for(self._url)} is still playing.")

    def _on_stream_loaded(self, url: str, stream_url: str) -> None:
        try:
            self.player.load(stream_url)
        except Exception:
            log.exception("VLC load error")
            self._on_stream_failed(url)
            return

        try:
            if self.player.is_playing():
                self.player.stop()
            self.player.attach(int(self.vidFrame.winId()))
            started = self.player.play()
        except Exception:
            log.exception("VLC playback error")
            started = False
        name = config.name_for(url)
        if not started:
            self._url = None  # so picking it again retries
            self.show_message(f"Unable to play {name}.")
            return

        # Changed only now, so the old video keeps its own folder and name while loading
        self._url = url
        self.save_dir = capture.channel_dir(self.user_dir or config.BASE_DIR, url)
        self.prefix = config.prefix_for(url)

        log.info("Playing %s", url)
        self.show_message(f"Playing {name}. Press Start to capture.", temporary=True)
        if self.txt_link.text() == url:  # keep anything typed while loading
            self.txt_link.clear()
        self.btn_start.setEnabled(True)

    def start_capture(self) -> None:
        self._threads = [t for t in self._threads if t.isRunning()]
        self._duration_thread = capture.DurationThread(self._tick)
        self._capture_thread = capture.CaptureThread(
            self.player.snapshot, float(self.spin_secs.value()),
            self.count, self.save_dir, self.prefix)
        self._capture_thread.captured.connect(self._on_captured)
        for thread in (self._duration_thread, self._capture_thread):
            self._threads.append(thread)
            thread.start()
        self._set_capturing(True)
        self.show_message(self._activity_message())
        log.info("Capture started: %s", self.save_dir)

    def stop_capture(self) -> None:
        for thread in (self._capture_thread, self._duration_thread):
            if thread is not None:
                thread.stop()
        self._set_capturing(False)
        self.show_message("Capture stopped.", temporary=True)
        log.info("Capture stopped at %d images", self.count)

    def _set_capturing(self, capturing: bool) -> None:
        self.spin_secs.setEnabled(not capturing)
        self.btn_location.setEnabled(not capturing)
        self.btn_start.setEnabled(not capturing)
        self.btn_stop.setEnabled(capturing)

    def _on_captured(self, count: int) -> None:
        self.count = count
        self.val_img_count.setText(f"Since begin: {count}")

    def _tick(self) -> None:
        self.seconds += 1
        self.val_duration.setText(capture.format_duration(self.seconds))

    def closeEvent(self, event: QtGui.QCloseEvent) -> None:
        for thread in self._threads:
            thread.stop()
        for thread in self._threads:
            thread.wait(2000)
        super().closeEvent(event)
