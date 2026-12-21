"""Capture actual widgets from the isolated fictional workspace."""

from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, sleep

from PySide6.QtCore import QCoreApplication, QEvent, QSettings
from PySide6.QtTest import QTest

from reverse.ui.app import application
from reverse.ui.dialog import Editor
from reverse.ui.main_window import Window


def settle(window):
    deadline = monotonic() + 35
    while window.busy or window.closing and window.thread_db.isRunning():
        QCoreApplication.processEvents()
        sleep(0.02)
        if monotonic() > deadline:
            raise TimeoutError("workspace did not settle")
    QTest.qWait(100)
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    QCoreApplication.processEvents()


def capture():
    app = application()
    app.setQuitOnLastWindowClosed(False)
    out = Path("experiments/results/captures/screenshots")
    out.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory() as tmp:
        w = Window(None, True, QSettings(str(Path(tmp) / "layout.ini"), QSettings.IniFormat))

        def save(name, widget=w):
            settle(w)
            if not widget.grab().save(str(out / (name + ".png"))):
                raise OSError(name)

        try:
            w.show()
            w.resize(1366, 768)
            settle(w)
            w.root.setSizes([220, 1146])
            w.panes.setSizes([710, 436])
            save("01_dashboard")
            dialog = Editor(w)
            dialog.show()
            save("02_new_case", dialog)
            dialog.reject()
            w.view.setCurrentIndex(w.model.index(4))
            save("03_industrial")
            w.view.setCurrentIndex(w.model.index(2))
            save("04_aviation")
            w.open_current()
            save("05_overview")
            w.home()
            w.view.setCurrentIndex(w.model.index(3))
            w.archive()
            settle(w)
            w.navigate(1)
            save("06_archived")
            w.navigate(2)
            save("07_settings")
        finally:
            w.close()
            settle(w)


if __name__ == "__main__":
    capture()
