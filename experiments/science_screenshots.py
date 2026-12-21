"""Capture real Qt widgets using disposable synthetic data."""

from pathlib import Path
from tempfile import TemporaryDirectory, gettempdir

from PySide6.QtCore import QSettings, Qt
from PySide6.QtWidgets import QDialog, QVBoxLayout

from reverse.ui.analysis import Comparison
from reverse.ui.app import application
from reverse.ui.evidence import Explorer, ImportDialog
from reverse.ui.main_window import Window
from reverse.ui.plots import Chart

from .screenshots import settle


def capture():
    app = application()
    app.setQuitOnLastWindowClosed(False)
    out = Path("experiments/results/captures/screenshots42")
    out.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=".") as tmp:
        w = Window(None, True, QSettings(str(Path(tmp) / "layout.ini"), QSettings.IniFormat))

        def save(name, widget=w):
            widget.show()
            settle(w)
            pix = widget.grab()
            print(name, pix.size(), flush=True)
            if not pix.save(str(out / (name + ".png"))):
                raise OSError(name)
            pix.scaledToWidth(660, Qt.SmoothTransformation).save(
                str(Path(gettempdir()) / ("rv42-" + name + ".png"))
            )
            if widget != w:
                widget.close()

        try:
            w.show()
            w.resize(1500, 900)
            settle(w)
            w.refresh("RV-003")
            w.open_current()
            ws = w.details
            save("01_overview")
            ws.tabs.setCurrentIndex(1)
            settle(w)
            save("02_evidence")
            file = Path(tmp) / "sample.json"
            file.write_text('[[0,"E",1000,10],[0,"N",2000,10],[0,"U",5000,15]]')
            import os

            relative = Path(os.path.relpath(file))
            dlg = ws.dialog = ImportDialog(ws, relative)
            dlg.resize(880, 570)
            dlg.show()
            dlg.source.setText("Training fix")
            dlg.provenance.setText("Synthetic preview only")
            dlg.preview()
            settle(w)
            assert dlg.confirm.isEnabled()
            save("03_import", dlg)
            ws.dialog = None
            explorer = Explorer(ws.evidence)
            explorer.resize(1100, 590)
            save("04_measurements", explorer)
            ws.tabs.setCurrentIndex(2)
            ws.execute.click()
            settle(w)
            save("05_reconstruction")
            large = QDialog(w)
            large.resize(1250, 720)
            QVBoxLayout(large).addWidget(Chart(ws.run, 1, expanded=True))
            save("06_trajectory", large)
            ws.tabs.setCurrentIndex(3)
            save("07_analysis")
            ws.tabs.setCurrentIndex(2)
            ws.boxes[ws.ev[1]["id"]].click()
            ws.execute.click()
            settle(w)
            ws.tabs.setCurrentIndex(4)
            save("08_history")
            a, b = ws.runs[-2:]
            from reverse.application.investigations import Investigations

            with Investigations(Path(w.settings.location.text())) as store:
                result = store.compare("RV-003", a["id"], b["id"])
            comparison = Comparison(ws, a, b, result)
            comparison.resize(1680, 800)
            save("09_comparison", comparison)
            ws.tabs.setCurrentIndex(2)
            ws.boxes[ws.ev[0]["id"]].click()
            ws.execute.click()
            settle(w)
            assert "estimate" not in ws.run
            save("10_insufficient")
        finally:
            w.close()
            settle(w)


if __name__ == "__main__":
    capture()
