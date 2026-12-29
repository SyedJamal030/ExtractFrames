"""The Manage Channels window: add, edit, delete and reset."""

import logging

from PyQt5 import QtCore, QtGui, QtWidgets

from ..channels import icons
from ..channels.model import Channel, ChannelList
from ..channels.store import ChannelStore
from .form import SAVE_ERRORS, ChannelForm

log = logging.getLogger(__name__)


class ChannelDialog(QtWidgets.QDialog):
    changed = QtCore.pyqtSignal()

    def __init__(
        self,
        store: ChannelStore,
        channels: ChannelList,
        parent: QtWidgets.QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.store = store
        self.channels = channels
        self.setWindowTitle("Manage Channels")
        self.resize(560, 320)

        self.list = QtWidgets.QListWidget(self)
        self.btn_add = QtWidgets.QPushButton("Add", self)
        self.btn_edit = QtWidgets.QPushButton("Edit", self)
        self.btn_delete = QtWidgets.QPushButton("Delete", self)
        self.btn_reset = QtWidgets.QPushButton("Reset", self)
        self.btn_close = QtWidgets.QPushButton("Close", self)

        buttons = QtWidgets.QHBoxLayout()
        for button in (self.btn_add, self.btn_edit, self.btn_delete, self.btn_reset):
            button.setAutoDefault(False)
            buttons.addWidget(button)
        buttons.addStretch()
        buttons.addWidget(self.btn_close)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(self.list)
        layout.addLayout(buttons)

        self.btn_add.clicked.connect(self.add)
        self.btn_edit.clicked.connect(self.edit)
        self.list.itemDoubleClicked.connect(lambda _item: self.edit())
        self.btn_delete.clicked.connect(self.delete)
        self.btn_reset.clicked.connect(self.reset)
        self.btn_close.clicked.connect(self.accept)
        self.list.currentRowChanged.connect(self._on_row_changed)
        self.refresh()

    def refresh(self) -> None:
        row = max(0, self.list.currentRow())
        self.list.clear()
        for channel in self.channels.items:
            item = QtWidgets.QListWidgetItem(f"{channel.name}  -  {channel.url}")
            item.setData(QtCore.Qt.UserRole, channel)
            item.setIcon(QtGui.QIcon(icons.shown_path(channel.icon)))
            self.list.addItem(item)
        self.list.setCurrentRow(min(row, self.list.count() - 1))

    def selected(self) -> Channel | None:
        item = self.list.currentItem()
        return item.data(QtCore.Qt.UserRole) if item else None

    def _on_row_changed(self, row: int) -> None:
        self.btn_edit.setEnabled(row >= 0)
        self.btn_delete.setEnabled(row >= 0)

    def add(self) -> None:
        if ChannelForm(self.store, parent=self).exec_():
            self._apply()

    def edit(self) -> None:
        channel = self.selected()
        if channel and ChannelForm(self.store, channel, self).exec_():
            self._apply()

    def delete(self) -> None:
        channel = self.selected()
        if not channel:
            return
        text = f"Delete {channel.name}? Saved images are kept."
        if len(self.channels.items) == 1:
            text += "\n\nIt is the last channel, so the default channels will load again."
        if self._confirm("Delete Channel", text):
            self._change(lambda: self.store.delete(channel.id))

    def reset(self) -> None:
        if self._confirm(
            "Reset Channels",
            "Restore the default channels and links?\n\n"
            "Channels you added are removed. Saved images are kept.",
        ):
            self._change(self.store.reset)

    def _confirm(self, title: str, text: str) -> bool:
        answer = QtWidgets.QMessageBox.question(
            self,
            title,
            text,
            QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No,
            QtWidgets.QMessageBox.No,
        )
        return answer == QtWidgets.QMessageBox.Yes

    def _change(self, action) -> None:
        try:
            action()
        except SAVE_ERRORS as ex:
            self._report(ex)
            return
        self._apply()

    def _apply(self) -> None:
        self.changed.emit()
        self.refresh()

    def _report(self, ex: Exception) -> None:
        log.error("Cannot save the channel list: %s", ex)
        QtWidgets.QMessageBox.warning(self, self.windowTitle(), "Couldn't save the channel list.")
