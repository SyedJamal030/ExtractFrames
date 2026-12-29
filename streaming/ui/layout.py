"""Widgets and layout of the main window."""

from PyQt5 import QtCore, QtGui, QtWidgets

from .. import config
from .channel_bar import ChannelBar
from .message_panel import MessagePanel

VALUE_STYLE = "background-color: rgb(85, 255, 255);"


def _font(bold: bool = False) -> QtGui.QFont:
    font = QtGui.QFont()
    font.setFamily("Century Gothic")
    font.setPointSize(8)
    font.setBold(bold)
    return font


def _row() -> QtWidgets.QHBoxLayout:
    row = QtWidgets.QHBoxLayout()
    row.setContentsMargins(10, 10, 10, 10)
    row.setSpacing(5)
    return row


class MainLayout(QtWidgets.QMainWindow):
    def build_ui(self) -> None:
        self.setMinimumSize(800, 600)
        self.setWindowTitle(config.APP_TITLE)
        self.setWindowIcon(QtGui.QIcon(QtGui.QPixmap(config.APP_ICON)))
        self._create_widgets()

        central = self.centralWidget
        grid = QtWidgets.QGridLayout(central)
        grid.setContentsMargins(5, 5, 5, 5)
        grid.setSpacing(5)
        grid.addLayout(self._video_row(), 0, 0)
        grid.addLayout(self._link_row(), 2, 0)
        self.channel_bar.setFont(_font())
        grid.addWidget(self.channel_bar, 4, 0)
        grid.addLayout(self._counter_row(), 5, 0)
        grid.addLayout(self._bottom_row(), 10, 0)
        grid.setRowStretch(0, 10)
        self.setCentralWidget(central)

        self.statusbar.setStyleSheet("color: red")
        self.setStatusBar(self.statusbar)

    def _create_widgets(self) -> None:
        self.centralWidget = QtWidgets.QWidget(self)
        central = self.centralWidget
        self.vidFrame = QtWidgets.QFrame(central)
        self.vidFrame.setAttribute(QtCore.Qt.WA_DontCreateNativeAncestors)

        self.message_panel = MessagePanel(central)

        # Creation order sets the Tab order.
        self.btn_manage = QtWidgets.QPushButton("Manage Channels", central)
        self.btn_exit = QtWidgets.QPushButton("Exit", central)
        self.btn_location = QtWidgets.QPushButton("Select Save Location", central)
        self.btn_start = QtWidgets.QPushButton("Start", central)
        self.btn_stop = QtWidgets.QPushButton("Stop", central)
        self.lbl_link = QtWidgets.QLabel("Enter Link", central)
        self.lbl_seconds = QtWidgets.QLabel("Capture Image Every:", central)
        self.lbl_sec_info = QtWidgets.QLabel("sec", central)
        self.lbl_duration = QtWidgets.QLabel("Duration: ", central)
        self.val_duration = QtWidgets.QLabel("00:00:00", central)
        self.spin_secs = QtWidgets.QSpinBox(central)
        self.txt_link = QtWidgets.QLineEdit(central)
        self.channel_bar = ChannelBar(central)
        self.lbl_img_count = QtWidgets.QLabel("Images Captured", central)
        self.val_img_count = QtWidgets.QLabel("0", central)
        self.statusbar = QtWidgets.QStatusBar(self)

        self.btn_start.setEnabled(False)
        self.btn_stop.setEnabled(False)

    def _video_row(self) -> QtWidgets.QVBoxLayout:
        self.vidFrame.setStyleSheet("border: 1px solid black; padding: 5px;")
        self.vidFrame.setFrameShape(QtWidgets.QFrame.Box)
        self.vidFrame.setFrameShadow(QtWidgets.QFrame.Raised)
        row = QtWidgets.QVBoxLayout()
        row.setContentsMargins(10, 10, 10, 10)
        row.setSpacing(5)
        self.video_stack = QtWidgets.QStackedLayout()
        self.video_stack.addWidget(self.vidFrame)
        self.video_stack.addWidget(self.message_panel)
        row.addLayout(self.video_stack)
        return row

    def _link_row(self) -> QtWidgets.QHBoxLayout:
        self.lbl_link.setFont(_font(bold=True))
        self.txt_link.setFont(_font())
        self.txt_link.setPlaceholderText("Enter YouTube URL")
        self.txt_link.setMinimumSize(75, 25)
        self.txt_link.setFocus()
        self.btn_location.setFont(_font(bold=True))
        self.btn_location.setMinimumSize(150, 25)
        self.btn_start.setFont(_font())
        self.btn_start.setMinimumSize(100, 25)
        self.btn_start.setStyleSheet("background: lightgreen;")
        self.btn_stop.setFont(_font())
        self.btn_stop.setMinimumSize(100, 25)
        self.btn_stop.setStyleSheet("background: red; color: white;")

        row = _row()
        row.addWidget(self.lbl_link, 0, QtCore.Qt.AlignLeft)
        row.setAlignment(QtCore.Qt.AlignVCenter)
        for widget in (self.txt_link, self.btn_location, self.btn_start, self.btn_stop):
            row.addWidget(widget)
        return row

    def _counter_row(self) -> QtWidgets.QHBoxLayout:
        self.lbl_duration.setFont(_font(bold=True))
        self.lbl_img_count.setFont(_font(bold=True))
        self.lbl_img_count.setAlignment(QtCore.Qt.AlignRight)
        for value in (self.val_duration, self.val_img_count):
            value.setFont(_font())
            value.setMinimumSize(140, 0)
            value.setStyleSheet(VALUE_STYLE)
            value.setAlignment(QtCore.Qt.AlignCenter)

        row = _row()
        row.addWidget(self.lbl_duration, 0, QtCore.Qt.AlignLeft)
        row.addWidget(self.val_duration, 0, QtCore.Qt.AlignLeft)
        row.setAlignment(QtCore.Qt.AlignVCenter)
        row.addWidget(self.val_img_count, 0, QtCore.Qt.AlignRight)
        row.addWidget(self.lbl_img_count, 0, QtCore.Qt.AlignRight)
        row.setStretch(1, 1)
        return row

    def _bottom_row(self) -> QtWidgets.QHBoxLayout:
        self.lbl_seconds.setFont(_font(bold=True))
        self.spin_secs.setFont(_font())
        self.spin_secs.setMinimum(1)
        self.lbl_sec_info.setFont(_font())
        self.lbl_sec_info.setStyleSheet("color: gray;")
        self.btn_manage.setFont(_font())
        self.btn_manage.setMinimumSize(130, 25)
        self.btn_exit.setFont(_font())
        self.btn_exit.setMinimumSize(100, 25)
        policy = QtWidgets.QSizePolicy(
            QtWidgets.QSizePolicy.Minimum, QtWidgets.QSizePolicy.Minimum
        )
        policy.setHorizontalStretch(1)
        policy.setVerticalStretch(1)
        self.btn_exit.setSizePolicy(policy)

        row = _row()
        row.addWidget(self.lbl_seconds)
        row.addWidget(self.spin_secs, 0, QtCore.Qt.AlignLeft)
        row.setAlignment(QtCore.Qt.AlignVCenter)
        row.addWidget(self.lbl_sec_info)
        row.addWidget(self.btn_manage, 0, QtCore.Qt.AlignRight)
        row.addWidget(self.btn_exit, 0, QtCore.Qt.AlignRight)
        return row
