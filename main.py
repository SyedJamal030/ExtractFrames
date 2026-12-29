import ctypes
import logging
import os
import sqlite3
import sys
from pathlib import Path

import PyQt5
from PyQt5 import QtCore
from PyQt5.QtWidgets import QApplication, QMessageBox

plugins = Path(PyQt5.__file__).parent / "Qt5" / "plugins" / "platforms"
if plugins.is_dir():
    os.environ.setdefault("QT_QPA_PLATFORM_PLUGIN_PATH", str(plugins))

from streaming import config
from streaming.channels.model import ChannelList
from streaming.channels.store import ChannelStore
from streaming.media import capture
from streaming.media.player import PlayerError, VlcPlayer
from streaming.ui.window import LiveStreamGui

log = logging.getLogger("streaming")


def _set_windows_app_id(app_id: str) -> None:
    if sys.platform != "win32":
        return
    try:
        hr = ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(app_id)
        if hr != 0:
            log.warning(
                "SetCurrentProcessExplicitAppUserModelID failed with HRESULT %s", hr
            )
    except (AttributeError, OSError) as ex:
        log.warning("Failed to set Windows AppUserModelID: %s", ex)


def _install_excepthook() -> None:
    previous_hook = sys.excepthook

    def _handle_exception(exc_type, exc_value, exc_tb):
        if issubclass(exc_type, KeyboardInterrupt):
            previous_hook(exc_type, exc_value, exc_tb)
            return
        log.critical("Unhandled exception", exc_info=(exc_type, exc_value, exc_tb))
        previous_hook(exc_type, exc_value, exc_tb)

    sys.excepthook = _handle_exception


def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    _install_excepthook()
    log.debug(
        "QT_QPA_PLATFORM_PLUGIN_PATH=%s", os.environ.get("QT_QPA_PLATFORM_PLUGIN_PATH")
    )

    # VLC needs a native video frame; keep the other widgets non-native (mouse pointer).
    QApplication.setAttribute(QtCore.Qt.AA_DontCreateNativeWidgetSiblings)
    _set_windows_app_id("ExtractFrames")

    app = QApplication(sys.argv)
    store = ChannelStore(config.DB_FILE)
    channels = ChannelList()
    notice = ""
    try:
        channels.items = store.load()
        if store.backup:
            notice = "The channel list was damaged. Defaults loaded; a backup was kept."
    except (OSError, sqlite3.Error):
        log.exception("Cannot read %s", store.path)
        notice = "Couldn't read your channel list. Showing the default channels."
    try:
        capture.ensure_folders(config.BASE_DIR, channels)
        player = VlcPlayer()
    except (OSError, PlayerError) as ex:
        log.exception("Startup failed")
        QMessageBox.critical(
            None,
            config.APP_TITLE,
            f"Could not start: {ex}\n\nCheck that VLC (64-bit) is installed.",
        )
        return 1

    view = LiveStreamGui(player, store, channels)
    if notice:
        view.show_message(notice)
    view.show()
    code = app.exec_()

    # VLC never finished stopping: skip teardown, which could crash
    if getattr(getattr(view, "worker", None), "busy", False):
        log.warning(
            "Worker still busy after event loop exit; forcing process exit (%s)", code
        )
        for handler in logging.getLogger().handlers:
            handler.flush()
        logging.shutdown()
        os._exit(code)

    return code


if __name__ == "__main__":
    sys.exit(main())
