"""Capture synthetic cases only. Never open the regular database."""

from pathlib import Path
from tempfile import TemporaryDirectory, gettempdir

from PySide6.QtCore import QSettings, Qt

from .screenshots import Window, application, settle


def capture():
    app = application()
    app.setQuitOnLastWindowClosed(False)
    out = Path("experiments/results/captures/phase7")
    out.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory() as tmp:
        w = Window(None, True, QSettings(str(Path(tmp) / "layout.ini"), QSettings.IniFormat))

        def save(name):
            settle(w)
            pix = w.grab()
            assert pix.save(str(out / (name + ".png")))
            pix.scaledToWidth(700, Qt.SmoothTransformation).save(
                str(Path(gettempdir()) / ("rv7-" + name + ".png"))
            )

        try:
            w.show()
            w.resize(1920, 1080)
            settle(w)
            for code in ("RV-003", "RV-005", "RV-004"):
                w.refresh(code)
                w.open_current()
                ws = w.details
                settle(w)
                settle(w)
                if code == "RV-003":
                    save("dashboard")
                    ws.tabs.setCurrentIndex(2)
                    save("aviation")
                if code == "RV-004":
                    for idx, name in [(6, "graph"), (5, "timeline"), (1, "evidence")]:
                        ws.tabs.setCurrentIndex(idx)
                        save(name)
                    e = ws.evidence
                    e.table.selectRow(0)
                    dlg = e.review_form()
                    dlg.show()
                    settle(w)
                    assert dlg.grab().save(str(out / "review.png"))
                    dlg.close()
                ws.tabs.setCurrentIndex(7)
                settle(w)
                if code == "RV-003":
                    save("hypotheses")
                    ws.reasoning.tabs.setCurrentIndex(1)
                    save("editor")
                    ws.reasoning.tabs.setCurrentIndex(2)
                    save("gaps")
                elif code == "RV-005":
                    ws.tabs.setCurrentIndex(2)
                    save("thermal")
                else:
                    ws.reasoning.tabs.setCurrentIndex(3)
                    save("travel")
                ws.tabs.setCurrentIndex(8)
                settle(w)
                if code == "RV-004":
                    save("report")
                text = ws.reports.html
                assert "SYNTHETIC" in text and "data:image/png" in text
                (out / (code + ".html")).write_text(text, encoding="utf8")
                dest = out / (code + ".pdf")
                ws.reports.pdf(dest)
                print(code, len(text), dest.stat().st_size, flush=True)
                assert dest.read_bytes().startswith(b"%PDF")
                w.home()
        finally:
            w.close()
            settle(w)


if __name__ == "__main__":
    capture()
