import PyQt5
import ctypes, sys, os
from pathlib import Path

plugins = Path(PyQt5.__file__).parent / "Qt5" / "plugins" / "platforms"
if plugins.is_dir():
    os.environ.setdefault("QT_QPA_PLATFORM_PLUGIN_PATH", str(plugins))

import logging

from PyQt5 import QtCore
from PyQt5.QtWidgets import QApplication, QMessageBox


from streaming import capture, config
from streaming.player import PlayerError, VlcPlayer
from streaming.ui import LiveStreamGui


log = logging.getLogger("streaming")

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    # VLC needs a native video frame; keep the other widgets non-native (mouse pointer)
    QApplication.setAttribute(QtCore.Qt.AA_DontCreateNativeWidgetSiblings)
    if sys.platform == "win32":  # own taskbar entry and icon, not Python's
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("ExtractFrames")
    app = QApplication(sys.argv)
    try:
        capture.ensure_folders(config.BASE_DIR)
        player = VlcPlayer()
    except (OSError, PlayerError) as ex:
        log.exception("Startup failed")
        QMessageBox.critical(None, config.APP_TITLE,
                             f"Could not start: {ex}\n\nCheck that VLC (64-bit) is installed.")
        sys.exit(1)
    view = LiveStreamGui(player)
    view.show()
    code = app.exec_()
    if view.worker.busy:  # VLC never finished stopping: skip teardown, which could crash
        logging.shutdown()
        os._exit(code)
    sys.exit(code)
