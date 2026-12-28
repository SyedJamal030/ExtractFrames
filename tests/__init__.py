"""One Qt application for all tests, created before any test module needs it."""
import os
from pathlib import Path

import PyQt5
from PyQt5.QtWidgets import QApplication

plugins = Path(PyQt5.__file__).parent / "Qt5" / "plugins" / "platforms"
if plugins.is_dir():
    os.environ.setdefault("QT_QPA_PLATFORM_PLUGIN_PATH", str(plugins))

app = QApplication.instance() or QApplication([])
