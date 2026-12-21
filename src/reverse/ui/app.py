"""Offline Qt entry point."""

import os
import sys
from pathlib import Path

from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import QApplication

from . import theme
from .main_window import Window


def application():
    app = QApplication.instance() or QApplication([sys.argv[0]])
    if sys.platform == "win32" and not QFontDatabase.families():
        directory = Path(os.environ["WINDIR"]) / "Fonts"
        for filename in (
            "segoeui.ttf",
            "seguisb.ttf",
            "segoeuib.ttf",
            "consola.ttf",
            "consolab.ttf",
        ):
            QFontDatabase.addApplicationFont(str(directory / filename))
    app.setStyle("Fusion")
    app.setFont(theme.font())
    app.setStyleSheet(theme.sheet())
    return app


def launch(path: Path | None = None, demo: bool = False) -> int:
    app = application()
    window = Window(path, demo)
    window.show()
    return app.exec()
