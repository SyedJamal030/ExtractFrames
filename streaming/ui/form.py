"""Add or edit one channel."""

import logging
import sqlite3

from PyQt5 import QtCore, QtGui, QtWidgets

from ..channels import icons, links
from ..channels.links import ChannelError
from ..channels.model import Channel
from ..channels.store import ChannelStore
from ..media.stream import StreamLoader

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
        self.loader = StreamLoader(self)
        self._png: bytes | None = None  # None: leave the icon as it is
        self.icon_loader = icons.IconLoader(self)
        self.preview_loader = icons.IconLoader(self)
        self.preview_timer = QtCore.QTimer(self)
        self.preview_timer.setSingleShot(True)
        self.preview_timer.setInterval(500)
        self._build()
        self._connect()
        self._preview()

    def _build(self) -> None:
        channel = self.channel
        self.setWindowTitle("Edit Channel" if channel else "Add Channel")
        self.setMinimumWidth(420)

        self.txt_name = QtWidgets.QLineEdit(channel.name if channel else "", self)
        self.txt_name.setMaxLength(links.NAME_LENGTH)
        self.txt_url = QtWidgets.QLineEdit(channel.url if channel else "", self)
        # An empty box means the default icon
        custom = channel.icon if channel else ""
        if channel and custom == icons.default_icon(channel.id):
            custom = ""
        self._initial_icon = custom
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
        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)

        layout = QtWidgets.QFormLayout(self)
        layout.addRow("Name", self.txt_name)
        layout.addRow("URL", self.txt_url)
        layout.addRow("Icon", icon_row)
        layout.addRow(self.lbl_status)
        layout.addRow(buttons)

    def _connect(self) -> None:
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
            self._name, self._url = links.check(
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

    # Save, Cancel, Esc and the X all end here
    def done(self, result: int) -> None:
        self.loader.cancel()
        self.icon_loader.cancel()
        self.preview_timer.stop()
        self.preview_loader.cancel()
        super().done(result)
