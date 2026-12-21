"""Offline integration checks using only temporary investigations."""

import base64
import re
import shutil
import subprocess
from io import BytesIO

import pytest
from PIL import Image, ImageStat
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QTableWidget

from experiments.screenshots import settle
from experiments.workspace_demo import populate
from reverse.application.datasets import details
from reverse.application.investigations import Investigations
from reverse.application.summary import summary
from reverse.application.workspace import snapshot
from reverse.science.inference import evaluate, feasibility
from reverse.storage.evaluations import context
from reverse.ui.app import application
from reverse.ui.main_window import Window


def test_document_lifecycle(tmp_path):
    f = tmp_path / "log.txt"
    f.write_text("reported")
    path = tmp_path / "test.db"
    with Investigations(path) as db:
        code = db.create("Review")
        eid = db.register(code, f, "log")
        event = db.save_event(code, "Reading")
        edge = db.relate(code, eid, event, "Supports", "Log entry")
        db.review_relation(code, edge, "Reviewed")
        with pytest.raises(ValueError):
            db.document_review(code, eid, "Reviewed", "", "")
        with pytest.raises(ValueError):
            db.review(code, eid, "wrong", exclude=False)
        for state in ("Reviewed", "Disputed", "Excluded", "Pending", "Reviewed"):
            db.document_review(code, eid, state, "synthetic", "one source")
            g = db.graph(code)
            assert g["nodes"][eid]["state"] == state
            assert g["nodes"][event]["support"] == (
                "Reviewed documentary support" if state == "Reviewed" else "Unsupported"
            )
            ctx = context(g, db.events(code))
            assert eid not in ctx["origins"]
            assert (eid in ctx["documents"]) == (state == "Reviewed")
    with Investigations(path) as db:
        row = snapshot(db)[0]
        details(db, row, "inspect", {})
        assert len(row["evidence"][0]["reviews"]) == 5
        assert "1 reviewed" in next(iter(summary(row).values()))
        with db.db:
            db.db.execute("UPDATE files SET content=?", (b"altered!",))
        assert db.graph(code)["nodes"][eid]["state"] == "Compromised"
        with pytest.raises(ValueError):
            db.document_review(code, eid, "Reviewed", "check", "log")


@pytest.fixture
def cases(tmp_path):
    with Investigations(tmp_path / "cases.db") as store:
        populate(store)
        yield store


def test_demo_science(cases):
    item = cases.evaluations("RV-003")[0]
    r = item["result"]
    assert r["bayesian"]["posterior"] == pytest.approx([0.432432, 0.432432, 0.135135], abs=1e-6)
    assert r["bayesian"]["bits"] == pytest.approx(1.436220, abs=1e-6)
    assert [x["gain_bits"] for x in r["rankings"]] == pytest.approx(
        [0.536859, 0.287616], abs=1e-6
    )
    data = item["inputs"]
    m = data["model"]
    m["independence"] = "test"
    m["blocks"] *= 2
    assert "Duplicate" in evaluate(m, data["context"])["withheld"]
    thermal = cases.evaluations("RV-005")[1]
    assert list(thermal["result"]["parameters"].values())[-1][0] == pytest.approx(
        83.240, abs=0.001
    )
    cases.assess("RV-005", "thermal", replay=thermal["seq"])
    assert cases.evaluations("RV-005")[0]["result"] == thermal["result"]


def test_route(cases):
    item = cases.evaluations("RV-004")[1]["inputs"]
    for speed, status in [(2, "Incompatible"), (2.5, "Indeterminate"), (3, "Compatible")]:
        assert feasibility(
            item["first"], item["second"], dict(item["model"], max_speed_mps=speed)
        )["status"].startswith(status)


@pytest.fixture
def window(tmp_path, monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    app = application()
    app.setQuitOnLastWindowClosed(False)
    w = Window(
        tmp_path / "untouched.db",
        True,
        QSettings(str(tmp_path / "layout.ini"), QSettings.IniFormat),
    )
    w.show()
    settle(w)
    try:
        yield w
    finally:
        w.details.drafts.clear()
        w.close()
        settle(w)
        assert not (tmp_path / "untouched.db").exists()


def show_case(w, code, tab):
    w.refresh(code)
    w.open_current()
    w.details.tabs.setCurrentIndex(tab)
    settle(w)
    return w.details


def test_gui_validation(window):
    ws = show_case(window, "RV-003", 7)
    editor = ws.reasoning.editor
    assert editor.save.isEnabled()
    for field, value in [("prior", 2), ("prior", 0.5), ("prior", 0.4)]:
        editor.set(editor.m["hypotheses"][0], field, value)
        assert editor.save.isEnabled() == (value == 0.4)
    table = editor.tabs.widget(2).findChild(QTableWidget)
    editor.set(editor.m["hypotheses"][0], "title", "Changed")
    assert table.horizontalHeaderItem(0).text() == "Changed"
    table.item(0, 0).setText("-1")
    assert not editor.save.isEnabled()
    table.item(0, 0).setText("0.8")
    assert editor.save.isEnabled()
    editor.tabs.widget(3).findChild(QTableWidget).item(0, 0).setText("0")
    assert not editor.save.isEnabled()
    window.home()
    ws = show_case(window, "RV-004", 7)
    ws.reasoning.controls["max_speed_mps"].setText("3")
    assert "Compatible" in ws.reasoning.route_label.text()
    window.home()
    assert not show_case(window, "RV-003", 7).reasoning.editor.save.isEnabled()


def test_export_without_opening_thermal_tab(window, tmp_path):
    ws = show_case(window, "RV-005", 8)
    html = ws.reports.html
    assert "SYNTHETIC" in html and "83.2399" in html and "RV-003" not in html
    images = re.findall('base64,([^"]+)', html)
    assert len(images) == 2
    im = Image.open(BytesIO(base64.b64decode(images[-1]))).convert("L")
    assert im.width >= 1000 and ImageStat.Stat(im).stddev[0] > 12
    path = tmp_path / "case.pdf"
    ws.reports.pdf(path)
    raw = path.read_bytes()
    assert raw.count(b"/Type /Page") >= 3 and b"/Image" in raw and b"%%EOF" in raw[-100:]
    if renderer := shutil.which("pdftoppm"):
        subprocess.run(
            [renderer, "-scale-to", "600", "-png", str(path), str(tmp_path / "proof")],
            check=True,
        )
        pages = list(tmp_path.glob("proof*.png"))
        assert len(pages) >= 3
        for page in pages:
            with Image.open(page) as pic:
                assert ImageStat.Stat(pic.convert("L")).stddev[0] > 8


def test_rebuild_hides_detached_panels_before_deletion(window):
    from PySide6.QtCore import QCoreApplication, QEvent
    from shiboken6 import isValid

    from reverse.ui.intelligence import Thermal

    for code, tab in [
        ("RV-003", 2),
        ("RV-005", 2),
        ("RV-004", 7),
        ("RV-003", 5),
        ("RV-005", 7),
        ("RV-004", 5),
    ]:
        ws = show_case(window, code, tab)
        for _ in range(2):
            panel = ws.panels[tab - 1]
            previous = panel.itemAt(0).widget()
            assert previous.isVisible()
            ws.build()
            assert isValid(previous) and previous.isHidden()
            assert panel.count() == 1 and panel.itemAt(0).widget() is not previous
            QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
            assert not isValid(previous)
            settle(window)
            assert bool(ws.findChildren(Thermal)) == (code == "RV-005")
            assert all(e["cid"] == ws.row["id"] for e in ws.ev)
        window.home()


def test_saved_scenarios_reach_only_their_own_report(window):
    from PySide6.QtWidgets import QPushButton

    from reverse.ui.intelligence import Thermal

    def report(ws):
        ws.tabs.setCurrentIndex(8)
        settle(window)
        html = ws.reports.html
        assert ws.row["code"] in html
        return html

    ws = show_case(window, "RV-003", 7)
    editor = ws.reasoning.editor
    editor.set(editor.m["hypotheses"][0], "title", "Changed aviation scenario")
    editor.save.click()
    settle(window)
    ws.tabs.setCurrentIndex(2)
    ws.boxes[ws.ev[1]["id"]].click()
    ws.execute.click()
    settle(window)
    html = report(ws)
    assert "Changed aviation scenario" in html and "268 inputs" in html
    window.home()

    ws = show_case(window, "RV-005", 2)
    panel = ws.findChild(Thermal)
    panel.ambient.setText("22.1")
    panel.run()
    settle(window)
    html = report(ws)
    assert "Ambient 22.1" in html and "Changed aviation scenario" not in html
    window.home()

    ws = show_case(window, "RV-004", 7)
    ws.reasoning.tabs.setCurrentIndex(3)
    ws.reasoning.controls["max_speed_mps"].setText("2.5")
    next(
        b
        for b in ws.reasoning.findChildren(QPushButton)
        if b.text() == "Check and save constraints"
    ).click()
    settle(window)
    html = report(ws)
    assert "maximum 2.5 m/s" in html and "Indeterminate" in html
    assert "Ambient 22.1" not in html and "Changed aviation scenario" not in html
