"""Render real demonstration tabs with temporary preferences."""

from pathlib import Path
from tempfile import TemporaryDirectory, gettempdir

from PySide6.QtCore import QSettings, Qt

from .screenshots import Window, application, settle


def capture():
    app = application()
    app.setQuitOnLastWindowClosed(False)
    out = Path("experiments/results/captures/screenshots5")
    out.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory() as tmp:
        w = Window(None, True, QSettings(str(Path(tmp) / "layout.ini"), QSettings.IniFormat))
        try:
            w.show()
            w.resize(1920, 1040)
            settle(w)
            for code in ("RV-003", "RV-005", "RV-004"):
                w.refresh(code)
                w.open_current()
                ws = w.details
                ws.tabs.setCurrentIndex(6)
                settle(w)
                page = ws.graph
                settle(w)
                page.canvas.fit()
                if code == "RV-004":
                    page.list.setCurrentRow(0)
                    assert "Disjoint" in page.info.toPlainText()
                else:
                    page.select(next(k for k, n in page.nodes.items() if n["kind"] == "Object"))
                settle(w)
                pix = w.grab()
                name = ws.row["domain"] + ".png"
                assert pix.save(str(out / name))
                pix.scaledToWidth(980, Qt.SmoothTransformation).save(
                    str(Path(gettempdir()) / ("rv5-" + name))
                )
                print(name, len(page.nodes), len(page.edges))
                w.home()
        finally:
            w.close()
            settle(w)


if __name__ == "__main__":
    capture()
