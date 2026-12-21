"""Render real demonstration tabs with temporary preferences."""

from pathlib import Path
from tempfile import TemporaryDirectory, gettempdir

from PySide6.QtCore import QSettings, Qt

from .screenshots import Window, application, settle


def capture():
    app = application()
    app.setQuitOnLastWindowClosed(False)
    out = Path("experiments/results/captures/screenshots43")
    out.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory() as tmp:
        w = Window(None, True, QSettings(str(Path(tmp) / "layout.ini"), QSettings.IniFormat))
        try:
            w.show()
            w.resize(1600, 920)
            settle(w)
            for code in ("RV-003", "RV-005", "RV-004"):
                w.refresh(code)
                w.open_current()
                ws = w.details
                ws.tabs.setCurrentIndex(5)
                settle(w)
                page = ws.timeline
                page.seek({"RV-003": 62, "RV-005": 25, "RV-004": 12}[code])
                settle(w)
                pix = w.grab()
                name = ws.row["domain"] + ".png"
                assert pix.save(str(out / name))
                pix.scaledToWidth(760, Qt.SmoothTransformation).save(
                    str(Path(gettempdir()) / ("rv43-" + name))
                )
                print(name, len(page.rows), page.read.text())
                if code == "RV-003":
                    page.seek(120)
                    page.cutoff()
                    ws.execute.click()
                    settle(w)
                    print(ws.run["settings"]["mode"], len(ws.run["inputs"]), ws.run["status"])
                    assert len(ws.run["inputs"]) == 268
                w.home()
        finally:
            w.close()
            settle(w)


if __name__ == "__main__":
    capture()
