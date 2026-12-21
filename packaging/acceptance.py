"""Opt-in frozen validation. Restricted to a fresh synthetic sandbox."""

import json
import time
from pathlib import Path
from tempfile import gettempdir

from PySide6.QtCore import QEvent, QSettings
from PySide6.QtWidgets import QMessageBox

from reverse import __version__
from reverse.application.investigations import Investigations
from reverse.storage.recovery import backup, verify
from reverse.ui.intelligence import Thermal
from reverse.ui.main_window import Window


def validate(app, demo, start):
    import os

    folder = Path(os.environ["LOCALAPPDATA"]).resolve()
    assert folder.parent == Path(gettempdir()).resolve() and folder.name.startswith(
        "reverse-validation-"
    )
    mode = "demo" if demo else "regular"
    target = folder / (mode + ".json")
    dbfile = folder / "REVERSE" / "cases.sqlite3"
    data = {"version": __version__, "platform": app.platformName(), "mode": mode}

    def record():
        target.write_text(json.dumps(data, indent=2), encoding="utf8")

    def fail(*args):
        data["dialog"] = str(args[2])
        record()
        raise RuntimeError("Unexpected warning")

    QMessageBox.warning = fail
    app.setQuitOnLastWindowClosed(False)
    window_start = time.perf_counter()
    w = Window(None, demo, QSettings(str(folder / (mode + ".ini")), QSettings.IniFormat))

    def wait():
        end = time.monotonic() + 60
        for _ in range(3):
            app.processEvents()
            time.sleep(0.03)
        while w.busy or w.closing and w.thread_db.isRunning():
            app.processEvents()
            if time.monotonic() > end:
                raise TimeoutError()
            time.sleep(0.02)
        app.processEvents()

    def snap(name):
        wait()
        app.sendPostedEvents(None, QEvent.DeferredDelete)
        app.processEvents()
        assert w.grab().save(str(folder / (name + ".png")))

    try:
        w.resize(1920, 1080)
        w.show()
        wait()
        data["ready_seconds"] = time.perf_counter() - start
        data["initialization_seconds"] = time.perf_counter() - window_start
        import ctypes

        assert not ctypes.windll.kernel32.GetConsoleWindow()
        data["console"] = False
        data["cases"] = len(w.rows)
        record()
        assert not w.windowIcon().isNull() and app.styleSheet() and app.font().family()
        if not demo:
            assert len(w.rows) <= 1
            if not w.rows:
                with Investigations(dbfile) as db:
                    c = db.create("Synthetic validation")
                    db.edit(c, title="Synthetic record")
                    source = folder / "test.txt"
                    source.write_text("Synthetic observation")
                    eid = db.register(c, source, "offline log", kind="text")
                    db.document_review(c, eid, "Reviewed", "training", "single source")
                    db.note(c, "Synthetic note")
                    event = db.save_event(c, "Reading")
                    edge = db.relate(c, eid, event, "Supports", "training log")
                    db.review_relation(c, edge, "Reviewed")
                    backup(db, folder / "test.zip")
                verify(folder / "test.zip", folder / "copy.db")
                with Investigations(folder / "copy.db") as restored:
                    assert (
                        restored.events(c)
                        and restored.graph(c)["nodes"][eid]["state"] == "Reviewed"
                    )
                data["recovery"] = True
            else:
                r = w.rows[0]
                assert (
                    r["title"] == "Synthetic record"
                    and r["notes"][0]["body"] == "Synthetic note"
                )
                w.open_current()
                w.details.tabs.setCurrentIndex(6)
                wait()
                assert w.details.graph.edges and w.details.ev[0]["state"] == "Reviewed"
                data["reopened"] = True
            return
        assert len(w.rows) == 5
        for code in ("RV-003", "RV-005", "RV-004"):
            w.refresh(code)
            w.open_current()
            ws = w.details
            ws.tabs.setCurrentIndex(7)
            wait()
            item = ws.reasoning.items[0]
            if code == "RV-003":
                ws.reasoning.save()
                wait()
                result = ws.reasoning.items[0]["result"]
                assert result == item["result"]
                data.update(
                    posterior=result["bayesian"]["posterior"],
                    bits=result["bayesian"]["bits"],
                    gains=[c["gain_bits"] for c in result["rankings"]],
                )
                snap("Bayesian")
                ws.reasoning.tabs.setCurrentIndex(2)
                snap("InformationGain")
                ws.tabs.setCurrentIndex(0)
                snap("Overview")
                ws.tabs.setCurrentIndex(2)
                start = time.perf_counter()
                ws.execute.click()
                wait()
                data["aviation_seconds"] = time.perf_counter() - start
                assert len(ws.run["inputs"]) == 519
                ws.chart.mode.setCurrentIndex(1)
                assert len(ws.chart.plot.listDataItems()) >= 4
                snap("Aviation")
            elif code == "RV-005":
                ws.tabs.setCurrentIndex(2)
                start = time.perf_counter()
                ws.findChildren(Thermal)[-1].run()
                wait()
                data["thermal_seconds"] = time.perf_counter() - start
                panel = ws.findChildren(Thermal)[-1]
                assert panel.curve.listDataItems() and panel.residual.listDataItems()
                data["parameters"] = panel.records[0]["result"]["parameters"]
                snap("Thermal")
            else:
                ws.tabs.setCurrentIndex(5)
                snap("Timeline")
                ws.tabs.setCurrentIndex(6)
                snap("Graph")
                assert any(k == "Temporal conflict" for k, *_ in ws.row["graph"]["findings"])
                ws.tabs.setCurrentIndex(7)
                ws.reasoning.tabs.setCurrentIndex(3)
                data["routes"] = []
                for speed in ("2", "2.5", "3"):
                    ws.reasoning.controls["max_speed_mps"].setText(speed)
                    wait()
                    data["routes"].append(ws.reasoning.route_label.text())
                    assert ws.reasoning.route_plot.isVisible()
                    if speed == "2.5":
                        snap("Travel")
            start = time.perf_counter()
            ws.tabs.setCurrentIndex(8)
            wait()
            (folder / (code + ".html")).write_text(ws.reports.html, encoding="utf8")
            ws.reports.pdf(folder / (code + ".pdf"))
            data[code + "_export_seconds"] = time.perf_counter() - start
            record()
            if code == "RV-003":
                ws.tabs.setCurrentIndex(2)
                previous = ws.run["id"]
                ws.boxes[ws.ev[1]["id"]].click()
                ws.execute.click()
                wait()
                with Investigations(Path(w.settings.location.text())) as store:
                    data["removed"] = len(
                        store.compare(code, previous, ws.run["id"])["removed"]
                    )
                assert data["removed"] == 251
            if code == "RV-004":
                ws.send(
                    "document_review",
                    eid=ws.ev[0]["id"],
                    status="Reviewed",
                    reason="training",
                    reliability="log",
                )
                wait()
                assert ws.ev[0]["state"] == "Reviewed"
            w.home()
        for code, tab in (
            ("RV-004", 7),
            ("RV-003", 2),
            ("RV-005", 2),
            ("RV-004", 5),
            ("RV-003", 7),
        ):
            w.refresh(code)
            w.open_current()
            ws.tabs.setCurrentIndex(tab)
            wait()
            app.sendPostedEvents(None, QEvent.DeferredDelete)
            assert ws.row["code"] == code and ws.tabs.currentIndex() == tab
            assert bool(ws.findChildren(Thermal)) == (code == "RV-005")
            assert all(e["cid"] == ws.row["id"] for e in ws.ev)
            w.home()
        data["repeat_navigation"] = True
        data["complete"] = True
    finally:
        record()
        w.close()
        wait()
