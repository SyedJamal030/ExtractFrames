"""The Manage Channels window: add, edit, delete and reset."""

import logging
import sqlite3

from PyQt5 import QtCore, QtGui, QtWidgets

from . import channels, config, icons
from .channels import ChannelError, ChannelStore
from .config import Channel
from .stream import StreamLoader

log = logging.getLogger(__name__)

SAVE_ERRORS = (ChannelError, OSError, sqlite3.Error)
PREVIEW = 25


class ChannelForm(QtWidgets.QDialog):
    """Name, link and icon of one channel. A new link must be playable."""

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
        # An empty box means the default icon
        custom = channel.icon if channel else ""
        if channel and custom == icons.default_icon(channel.id):
            custom = ""
        self._initial_icon = custom
        self._png: bytes | None = None  # None: leave the icon as it is
        self.icon_loader = icons.IconLoader(self)
        self.preview_loader = icons.IconLoader(self)  # fetches a pasted link
        self.preview_timer = QtCore.QTimer(self)  # waits for typing to stop
        self.preview_timer.setSingleShot(True)
        self.preview_timer.setInterval(500)
        self.lbl_icon = QtWidgets.QLabel(self)
        self.lbl_icon.setFixedSize(PREVIEW, PREVIEW)
        self.txt_icon = QtWidgets.QLineEdit(custom, self)
        self.txt_icon.setPlaceholderText("Image link (blank = default)")
        self.btn_file = QtWidgets.QPushButton("Choose File", self)
        self.btn_file.setAutoDefault(False)
        icon_row = QtWidgets.QHBoxLayout()
        for widget in (self.lbl_icon, self.txt_icon, self.btn_file):
            icon_row.addWidget(widget)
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
        layout.addRow("Icon", icon_row)
        layout.addRow(self.lbl_status)
        layout.addRow(buttons)

        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)
        self.loader.loaded.connect(lambda _url, _stream: self._store())
        self.loader.failed.connect(self._on_failed)
        self.icon_loader.loaded.connect(self._on_icon)
        self.icon_loader.failed.connect(self._on_icon_failed)
        self.btn_file.clicked.connect(self.choose_file)
        self.txt_icon.textChanged.connect(self._on_icon_text)
        self.preview_timer.timeout.connect(
            lambda: self.preview_loader.load(self._icon_source())
        )
        self.preview_loader.loaded.connect(self._show_png)
        self.preview_loader.failed.connect(self._on_preview_failed)
        self._preview()

    def _icon_source(self) -> str:
        return self.txt_icon.text().strip().strip('"')  # "Copy as path" adds quotes

    def _on_icon_text(self, _text: str) -> None:
        self.lbl_status.clear()
        self._preview()

    def _preview(self) -> None:
        """A local file or the default at once; a link after a short pause."""
        self.preview_timer.stop()
        self.preview_loader.cancel()
        source = self._icon_source()
        if icons.is_link(source):
            self.lbl_icon.clear()
            self.preview_timer.start()
            return
        if not source:
            source = icons.default_icon(self.channel.id if self.channel else None)
        self._show_pixmap(QtGui.QPixmap(source))

    def _show_png(self, png: bytes) -> None:
        pixmap = QtGui.QPixmap()
        pixmap.loadFromData(png)
        self._show_pixmap(pixmap)

    def _show_pixmap(self, pixmap: QtGui.QPixmap) -> None:
        if not pixmap.isNull():
            pixmap = pixmap.scaled(
                PREVIEW,
                PREVIEW,
                QtCore.Qt.KeepAspectRatio,
                QtCore.Qt.SmoothTransformation,
            )
        self.lbl_icon.setPixmap(pixmap)

    def _on_preview_failed(self, message: str) -> None:
        if not (self.loader.pending or self.icon_loader.pending):
            self.lbl_status.setText(message)

    def choose_file(self) -> None:
        path, _filter = QtWidgets.QFileDialog.getOpenFileName(
            self, "Choose an icon", "", "Images (*.png *.jpg *.jpeg)"
        )
        if path:
            self.txt_icon.setText(path)

    def save(self) -> None:
        if self.loader.pending or self.icon_loader.pending:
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
        source = self._icon_source()
        if source == self._initial_icon:
            self._png = None
        elif not source:
            self._png = b""
        else:
            self._set_checking(True)
            self.lbl_status.setText("Getting the image...")
            self.icon_loader.load(source)
            return
        self._check_link()

    def _on_icon(self, png: bytes) -> None:
        self._png = png
        self._check_link()

    def _on_icon_failed(self, message: str) -> None:
        self._set_checking(False)
        self.lbl_status.setText(message)

    def _check_link(self) -> None:
        if self.channel and self.channel.url == self._url:  # rename: nothing to check
            self._store()
            return
        self._set_checking(True)
        self.lbl_status.setText("Checking the link...")
        self.loader.load(self._url)

    def _set_checking(self, checking: bool) -> None:
        for widget in (
            self.txt_name,
            self.txt_url,
            self.txt_icon,
            self.btn_file,
            self.btn_save,
        ):
            widget.setEnabled(not checking)

    def _on_failed(self, _url: str) -> None:
        self._set_checking(False)
        self.lbl_status.setText(
            "No playable stream found at this link. Check it and your connection."
        )

    def _store(self) -> None:
        try:
            if self.channel:
                self.store.update(self.channel.id, self._name, self._url, self._png)
            else:
                self.store.add(self._name, self._url, self._png)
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
        self.icon_loader.cancel()
        self.preview_timer.stop()
        self.preview_loader.cancel()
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
