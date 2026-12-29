"""The row of channel buttons; those that do not fit go under "..."."""

from PyQt5 import QtCore, QtGui, QtWidgets

from ..channels.icons import shown_path
from ..channels.model import Channel

BUTTON_HEIGHT = 35
MARGIN = 10
SPACING = 50
MORE_WIDTH = 60


class ChannelBar(QtWidgets.QWidget):
    picked = QtCore.pyqtSignal(str)

    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        # Ignored width: many channels must never make the window wider
        self.setSizePolicy(QtWidgets.QSizePolicy.Ignored, QtWidgets.QSizePolicy.Fixed)
        self._layout = QtWidgets.QHBoxLayout(self)
        self._layout.setContentsMargins(MARGIN, MARGIN, MARGIN, MARGIN)
        self._layout.setSpacing(SPACING)
        self.channels: tuple[Channel, ...] = ()
        self.buttons: list[QtWidgets.QPushButton] = []
        self.menu = QtWidgets.QMenu(self)
        self.more = QtWidgets.QPushButton("...", self)
        self.more.setMenu(self.menu)
        self.more.setToolTip("More channels")
        self.more.setMinimumHeight(BUTTON_HEIGHT)
        self.more.setFixedWidth(MORE_WIDTH)
        self._layout.addWidget(self.more)

    def set_channels(self, channels: tuple[Channel, ...]) -> None:
        for button in self.buttons:
            self._layout.removeWidget(button)
            button.hide()
            button.deleteLater()
        self.channels = channels
        self.buttons = []
        for index, channel in enumerate(channels):
            button = QtWidgets.QPushButton(self)
            button.setText(" " + channel.name.replace("&", "&&"))  # & is not a shortcut
            button.setIcon(QtGui.QIcon(shown_path(channel.icon)))
            button.setIconSize(QtCore.QSize(25, 25))
            button.setMinimumSize(QtCore.QSize(100, BUTTON_HEIGHT))
            button.clicked.connect(lambda _checked, url=channel.url: self.picked.emit(url))
            self._layout.insertWidget(index, button)
            self.buttons.append(button)
        self._fit()

    def _fit(self) -> None:
        """Show as many buttons as the width allows; list the rest in the menu."""
        room = self.width() - 2 * MARGIN
        widths = [max(b.sizeHint().width(), b.minimumWidth()) for b in self.buttons]
        shown = len(widths)
        if sum(widths) + SPACING * max(0, shown - 1) > room:
            used = MORE_WIDTH
            shown = 0
            while shown < len(widths) and used + SPACING + widths[shown] <= room:
                used += SPACING + widths[shown]
                shown += 1
        self.menu.clear()
        for index, (button, channel) in enumerate(zip(self.buttons, self.channels)):
            button.setVisible(index < shown)
            if index >= shown:
                action = self.menu.addAction(button.icon(), channel.name.replace("&", "&&"))
                action.triggered.connect(
                    lambda _checked, url=channel.url: self.picked.emit(url)
                )
        self.more.setVisible(shown < len(widths))

    def resizeEvent(self, event: QtGui.QResizeEvent) -> None:
        super().resizeEvent(event)
        self._fit()
