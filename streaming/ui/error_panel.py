"""Shown in place of the video when a link fails."""

from PyQt5 import QtCore, QtWidgets


class ErrorPanel(QtWidgets.QFrame):
    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        self.setStyleSheet("background: black; color: white;")
        self.lbl_title = QtWidgets.QLabel(self)
        self.lbl_title.setStyleSheet("font-weight: bold; font-size: 12pt;")
        self.lbl_hint = QtWidgets.QLabel(self)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addStretch()
        for label in (self.lbl_title, self.lbl_hint):
            # A channel name must never be read as HTML
            label.setTextFormat(QtCore.Qt.PlainText)
            label.setAlignment(QtCore.Qt.AlignCenter)
            label.setWordWrap(True)
            layout.addWidget(label)
        layout.addStretch()

    def set_error(self, title: str, hint: str) -> None:
        self.lbl_title.setText(title)
        self.lbl_hint.setText(hint)
