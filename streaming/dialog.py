"""The Manage Channels window: add, edit, delete and reset."""

import logging
import sqlite3

from PyQt5 import QtCore, QtWidgets

from . import channels, config
from .channels import ChannelError, ChannelStore
from .config import Channel
from .stream import StreamLoader

log = logging.getLogger(__name__)

SAVE_ERRORS = (ChannelError, OSError, sqlite3.Error)


class ChannelForm(QtWidgets.QDialog):
    """Name and link of one channel. A new link must be playable to be saved."""

    def __init__(
        self,
        store: ChannelStore,
        channel: Channel | None = None,
        parent: QtWidgets.QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.store = store
        self.channel = channel
        self.loader = StreamLoader(self)  # checks the link in the background
        self.setWindowTitle("Edit Channel" if channel else "Add Channel")
        self.setMinimumWidth(420)

        self.txt_name = QtWidgets.QLineEdit(channel.name if channel else "", self)
        self.txt_name.setMaxLength(channels.NAME_LENGTH)
        self.txt_url = QtWidgets.QLineEdit(channel.url if channel else "", self)
        self.lbl_status = QtWidgets.QLabel(self)
        self.lbl_status.setStyleSheet("color: red")
        self.lbl_status.setWordWrap(True)
        buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Save | QtWidgets.QDialogButtonBox.Cancel, self
        )
        self.btn_save = buttons.button(QtWidgets.QDialogButtonBox.Save)

        layout = QtWidgets.QFormLayout(self)
        layout.addRow("Name", self.txt_name)
        layout.addRow("URL", self.txt_url)
        layout.addRow(self.lbl_status)
        layout.addRow(buttons)

        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)
        self.loader.loaded.connect(lambda _url, _stream: self._store())
        self.loader.failed.connect(self._on_failed)

    def save(self) -> None:
        if self.loader.pending:
            return
        try:
            self._name, self._url = channels.check(
                self.txt_name.text(),
                self.txt_url.text(),
                self.store.load(),
                self.channel.id if self.channel else None,
            )
        except SAVE_ERRORS as ex:
            self._show_error(ex)
            return
        if self.channel and self.channel.url == self._url:  # rename: nothing to check
            self._store()
            return
        self._set_checking(True)
        self.lbl_status.setText("Checking the link...")
        self.loader.load(self._url)

    def _set_checking(self, checking: bool) -> None:
        for widget in (self.txt_name, self.txt_url, self.btn_save):
            widget.setEnabled(not checking)

    def _on_failed(self, _url: str) -> None:
        self._set_checking(False)
        self.lbl_status.setText(
            "No playable stream found at this link. Check it and your connection."
        )

    def _store(self) -> None:
        try:
            if self.channel:
                self.store.update(self.channel.id, self._name, self._url)
            else:
                self.store.add(self._name, self._url)
        except SAVE_ERRORS as ex:
            self._set_checking(False)
            self._show_error(ex)
            return
        self.accept()

    def _show_error(self, ex: Exception) -> None:
        if not isinstance(ex, ChannelError):
            log.error("Cannot save the channel list: %s", ex)
            ex = ChannelError("Couldn't save the channel list.")
        self.lbl_status.setText(str(ex))

    def done(self, result: int) -> None:  # Save, Cancel, Esc and the X all end here
        self.loader.cancel()
        super().done(result)


class ChannelDialog(QtWidgets.QDialog):
    changed = QtCore.pyqtSignal()  # the saved list is different now

    def __init__(self, store: ChannelStore, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        self.store = store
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
        for channel in config.CHANNELS:
            item = QtWidgets.QListWidgetItem(f"{channel.name}  -  {channel.url}")
            item.setData(QtCore.Qt.UserRole, channel)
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
        if len(config.CHANNELS) == 1:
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
        self.changed.emit()  # the main window reloads config.CHANNELS
        self.refresh()

    def _report(self, ex: Exception) -> None:
        log.error("Cannot save the channel list: %s", ex)
        QtWidgets.QMessageBox.warning(self, self.windowTitle(), "Couldn't save the channel list.")
