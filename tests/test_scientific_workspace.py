"""End-to-end desktop and scientific regression with disposable catalogs."""

import json
import os
from pathlib import Path

import numpy as np
import pytest
from PySide6.QtCore import QSettings, QTimer
from PySide6.QtWidgets import QMessageBox

from experiments.screenshots import settle
from experiments.workspace_demo import populate
from reverse.application.datasets import preview
from reverse.application.investigations import Investigations
from reverse.application.worker import decode
from reverse.science.wls import analyze
from reverse.ui.app import application
from reverse.ui.evidence import Explorer, ImportDialog
from reverse.ui.main_window import Window
from reverse.ui.plots import pairs, residuals
from reverse.ui.workspace import grid


@pytest.fixture
def win(tmp_path):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = application()
    app.setQuitOnLastWindowClosed(False)
    windows = []

    def start(demo=True):
        w = Window(
            tmp_path / "catalog.db",
            demo,
            QSettings(str(tmp_path / "prefs.ini"), QSettings.IniFormat),
        )
        windows.append(w)
        w.show()
        settle(w)
        if demo:
            w.refresh("RV-003")
        w.open_current()
        return w

    yield start
    for w in windows:
        if w.thread_db.isRunning():
            if w.details.active:
                w.details.input.clear()
            w.close()
            settle(w)


def test_gui_recompute_and_plot(win, tmp_path):
    w = win()
    ws = w.details
    ws.tabs.setCurrentIndex(2)
    settle(w)
    assert len(ws.selected) == 3
    timer = []
    QTimer.singleShot(0, lambda: timer.append(w.busy))
    ws.execute.click()
    ws.execute.click()
    settle(w)
    assert timer == [True] and len(ws.runs) == 2
    run = ws.run
    batch = decode([[x[k] for k in ("t", "axis", "value", "sigma")] for x in run["inputs"]])
    baseline = analyze(batch, range(121))
    assert run["estimate"] == baseline["candidate"]
    assert len(run["inputs"]) == 519
    chart = ws.chart
    chart.mode.setCurrentIndex(1)
    curves = chart.plot.listDataItems()
    assert np.allclose(curves[1].yData, [p[0] - h[0] for _, p, h in run["path"]])
    assert np.allclose(curves[2].yData, [p[0] + h[0] for _, p, h in run["path"]])
    chart.plot.setXRange(20, 40, padding=0)
    assert np.allclose(ws.diagnostic.plot.viewRange()[0], [20, 40])
    for m in range(9):
        chart.mode.setCurrentIndex(m)
        assert chart.plot.listDataItems()
    assert len(residuals(run, True)) == 519
    ws.boxes[ws.ev[1]["id"]].click()
    assert ws.ev[1]["review"] == "ready"
    ws.execute.click()
    settle(w)
    second = ws.run
    assert len(second["inputs"]) == 268
    with Investigations(Path(w.settings.location.text())) as db:
        result = db.compare("RV-003", run["id"], second["id"])
        assert len(result["removed"]) == 251 and not result["numerical_equivalence"]
    ws.boxes[ws.ev[0]["id"]].click()
    ws.execute.click()
    settle(w)
    assert "path" not in ws.run and ws.run["diagnostics"]["rank"] == 3
    ws.choose(ws.runs[0])
    assert ws.tabs.currentIndex() == 3 and "path" in ws.run
    assert not (tmp_path / "catalog.db").exists()


def test_import_filters_reclassification_and_restart(win, tmp_path):
    db = tmp_path / "catalog.db"
    with Investigations(db) as store:
        code = store.create("Local")
    w = win(False)
    ws = w.details
    ws.tabs.setCurrentIndex(1)
    settle(w)
    path = tmp_path / "file.json"
    path.write_text('[[0,"E",1,2],[1,"N",3,4]]')
    dlg = ws.dialog = ImportDialog(ws, path)
    dlg.source.setText("A")
    dlg.kind.setCurrentText("document")
    dlg.preview()
    settle(w)
    assert dlg.confirm.isEnabled()
    ws.dialog = None
    ws.send("register", **dlg.args)
    settle(w)
    assert not ws.samples
    eid = ws.ev[0]["id"]
    ws.send("reclassify", eid=eid, kind="json", reason="checked format")
    settle(w)
    explorer = Explorer(ws.evidence)
    explorer.axis.setCurrentText("E")
    assert len(explorer.rows) == 1
    explorer.lo.setText("0.5")
    explorer.refresh()
    assert not explorer.rows
    ws.tabs.setCurrentIndex(2)
    ws.execute.click()
    settle(w)
    rid = ws.run["id"]
    w.close()
    settle(w)
    w = win(False)
    assert w.current["history"][0]["id"] == rid
    with Investigations(db) as store:
        assert len(store.result(code, rid)["inputs"]) == 2
        with store.db:
            store.db.execute("UPDATE measurements SET value=value+100")
    w.details.tabs.setCurrentIndex(1)
    settle(w)
    w.details.send("verify")
    settle(w)
    assert "FAILED" in w.details.checks and not w.details.available


def test_note_navigation(win, monkeypatch):
    w = win()
    ws = w.details
    ws.input.setPlainText("Preserve me")
    ws.tabs.setCurrentIndex(1)
    settle(w)
    answer = QMessageBox.Cancel
    monkeypatch.setattr(QMessageBox, "question", lambda *_: answer)
    w.nav[2].click()
    w.editor(True)
    w.close()
    assert w.isVisible() and ws.draft() == "Preserve me" and w.stack.currentWidget() == ws
    answer = QMessageBox.Save
    ws.go.click()
    settle(w)
    assert w.current["notes"][0]["body"] == "Preserve me" and w.stack.currentWidget() == w.panes
    w.open_current()
    ws.input.setPlainText("discard me")
    answer = QMessageBox.Discard
    w.nav[2].click()
    assert w.stack.currentWidget() == w.settings and not ws.draft()


def test_domain_and_legacy(tmp_path):
    with Investigations(tmp_path / "cases.db") as store:
        populate(store)
        code = "RV-003"
        rid = store.history(code)[0]["id"]
        old = store.result(code, rid)
        assert old["settings"]["original_domain"] == "aviation"
        with pytest.raises(ValueError, match="Confirm domain"):
            store.edit(code, category="industrial")
        store.edit(code, category="industrial", confirm_domain_change=True)
        with pytest.raises(ValueError, match="No reconstruction"):
            store.reconstruct(code)
        replay = store.reproduce(code, rid)
        assert store.result(code, replay)["replay_of"] == rid
        assert old == store.result(code, rid)
        settings = old["settings"]
        settings.pop("original_domain")
        with store.db:
            store.db.execute(
                "UPDATE configs SET settings=? WHERE id=?",
                (json.dumps(settings), old["config"]),
            )
        assert store.history(code)[0]["origin"] is None
        with pytest.raises(ValueError, match="Incompatible"):
            store.compare(code, rid, replay)


@pytest.mark.parametrize(
    "raw", ['[[0,"Y",1,2]]', '[[-1,"E",1,2]]', '[[0,"E",1,0]]', '[[0,"E",NaN,1]]']
)
def test_preview_rejection(tmp_path, raw):
    p = tmp_path / "invalid.json"
    p.write_text(raw)
    with pytest.raises(ValueError):
        preview(p, "A", "json")


def test_preview_conflicts_and_changed_file(tmp_path):
    p = tmp_path / "data.csv"
    p.write_text("sensor_id,t_s,axis,value_m,sigma_m\ns,1,E,1,1\ns,1,E,1,1\ns,1,E,3,1")
    rows, sha = preview(p, "A", "csv")
    assert [x["flag"] for x in rows] == ["", "duplicate", "conflict"]
    p.write_text("wrong")
    with pytest.raises(ValueError):
        preview(p, "A", "csv")
    with (
        Investigations(tmp_path / "new.db") as store,
        pytest.raises(ValueError, match="changed"),
    ):
        store.register(store.create("Test"), p, "A", kind="csv", expected_digest=sha)


def test_exact_pairs_and_sampling():
    east = {"source": "A", "sensor": "S", "t": 1, "axis": "E", "value": 3}
    north = dict(east, axis="N", value=4)
    assert not pairs([east, dict(north, source="B"), dict(north, sensor="T"), dict(north, t=2)])
    assert pairs([east, north]) == [(3, 4)]
    assert grid(0, 3, 2, 15) == [0, 2, 3]
    with pytest.raises(ValueError):
        grid(0, 5, 0, 15)


def test_responsive_workspace(win):
    w = win()
    ws = w.details
    ws.tabs.setCurrentIndex(1)
    settle(w)
    for width, height in [(1366, 768), (1920, 1080)]:
        for factor in (1, 1.25, 1.5):
            w.resize(int(width / factor), int(height / factor) - 40)
            for tab in range(5):
                ws.tabs.setCurrentIndex(tab)
                settle(w)
                assert w.width() <= int(width / factor) and ws.tabs.isVisible()
                assert ws.tabs.height() > 200 and not w.grab().isNull()


def test_domain_editor_and_historical_reproduction(win, monkeypatch):
    from PySide6.QtWidgets import QApplication

    w = win()
    ws = w.details

    def change():
        dialog = QApplication.activeModalWidget()
        dialog.domain.setCurrentIndex(dialog.domain.findData("industrial"))
        dialog.save.click()

    answer = QMessageBox.No
    monkeypatch.setattr(QMessageBox, "question", lambda *_: answer)
    QTimer.singleShot(10, change)
    ws.edit_button.click()
    assert w.current["domain"] == "aviation"
    answer = QMessageBox.Yes
    QTimer.singleShot(10, change)
    ws.edit_button.click()
    settle(w)
    assert w.current["domain"] == "industrial"
    ws.tabs.setCurrentIndex(4)
    settle(w)
    assert "Previous domain" in ws.banner.text() and not ws.boxes
    original = ws.run
    ws.replay(original)
    settle(w)
    assert ws.run["replay_of"] == original["id"]
    assert (
        "historical replay" in ws.banner.text() and ws.run["estimate"] == original["estimate"]
    )


def test_dialog_registration_and_shutdown_save(win, tmp_path, monkeypatch):
    with Investigations(tmp_path / "catalog.db") as db:
        db.create("Test")
    w = win(False)
    ws = w.details
    ws.tabs.setCurrentIndex(1)
    settle(w)
    file = tmp_path / "sample.json"
    file.write_text('[[1,"N",10,2]]')

    def confirm():
        if w.busy:
            QTimer.singleShot(25, confirm)
        elif ws.dialog.confirm.isEnabled():
            ws.dialog.confirm.click()
        else:
            ws.dialog.reject()

    def fill():
        ws.dialog.source.setText("Ground sensor")
        ws.dialog.preview()
        QTimer.singleShot(25, confirm)

    QTimer.singleShot(25, fill)
    ws.add(file)
    settle(w)
    assert len(ws.samples) == 1
    ws.input.setPlainText("Saved on exit")
    monkeypatch.setattr(QMessageBox, "question", lambda *_: QMessageBox.Save)
    w.close()
    settle(w)
    with Investigations(tmp_path / "catalog.db") as db:
        assert db.one("SELECT body FROM notes")["body"] == "Saved on exit"
