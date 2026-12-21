"""Phase 4.3 regression using temporary cases and real Qt plots."""

import os
import sqlite3

import pytest
from PySide6.QtCore import QSettings

from experiments.screenshots import settle
from experiments.workspace_demo import populate
from reverse.application.investigations import Investigations
from reverse.domain.temporal import findings
from reverse.storage.recovery import backup, verify
from reverse.ui.app import application
from reverse.ui.main_window import Window
from reverse.ui.plots import Chart, groups


def test_temporal_records_and_recovery(tmp_path):
    path = tmp_path / "case.db"
    with Investigations(path) as db:
        code = db.create("Case", category="industrial")
        file = tmp_path / "source.txt"
        file.write_text("synthetic")
        eid = db.register(code, file, "A")
        db.set_available(code, eid, 20)
        key = db.save_event(code, "A", lo=8, links=[eid])
        db.save_event(code, "Revised", id=key, lo=6, hi=9, available=12, links=[eid])
        with pytest.raises(ValueError):
            db.save_event(code, "Bad bounds", lo=12, hi=8)
        other = db.create("Other")
        with pytest.raises(sqlite3.IntegrityError):
            db.save_event(other, "Wrong case", links=[eid])
        assert not db.events(other)
        backup(db, tmp_path / "case.zip")
    verify(tmp_path / "case.zip", tmp_path / "restored.db")
    for name in ("case.db", "restored.db"):
        with Investigations(tmp_path / name) as db:
            (r,) = db.events(code)
            assert (r["title"], r["lo"], r["hi"], r["available"], r["links"]) == (
                "Revised",
                6,
                9,
                12,
                [eid],
            )
            assert db.availability(code) == {eid: 20}


def test_order_constraints_and_absence(tmp_path):
    with Investigations(tmp_path / "case.db") as db:
        code = db.create("Test")
        a = db.save_event(code, "First", lo=4, hi=7, identity="door")
        db.save_event(code, "Unknown", precedes=a)
        flags = " ".join(findings(db.events(code)))
        assert (
            "Missing occurrence" in flags
            and "Unsupported" in flags
            and "Contradiction" not in flags
        )
        b = db.save_event(code, "Second", lo=10, identity="door", precedes=a)
        flags = " ".join(findings(db.events(code)))
        assert "non-overlapping" in flags and "cannot occur" in flags
        db.save_event(code, "First", id=a, lo=8, hi=10, identity="door", precedes=b)
        flags = " ".join(findings(db.events(code)))
        assert "cycle" in flags and "non-overlapping" not in flags


def test_chronological_cutoff_and_baseline(tmp_path):
    with Investigations(tmp_path / "demo.db") as db:
        populate(db)
        code = "RV-003"
        a, b, c = [e["id"] for e in db.evidence(code)]

        def run(**kw):
            return db.result(code, db.reconstruct(code, times=range(121), **kw))

        full = run()
        assert full["estimate"]["theta"][0] == pytest.approx(
            1002.0849462599581, abs=1e-9, rel=0
        )
        assert run(selection=[a])["estimate"]["theta"][0] == pytest.approx(
            1002.6216927916612, abs=1e-9, rel=0
        )
        early = run(mode="chronological", cutoff=120)
        assert early["settings"]["selection"] == sorted([a, c])
        assert len(early["inputs"]) == 268
        assert [len(rows) for rows, _, _ in groups(full["inputs"], early["inputs"], False)] == [
            268,
            251,
            0,
        ]
        db.set_available(code, a, None)
        assert len(run(mode="chronological", cutoff=120)["inputs"]) == 3
        db.set_available(code, b, 10)
        part = run(mode="chronological", cutoff=20)
        assert all(x["t"] <= 20 and x["evidence_id"] != a for x in part["inputs"])
        assert run()["estimate"] == full["estimate"]
        assert db.compare(code, early["id"], db.reproduce(code, early["id"]))["identical"]
        assert not run(mode="chronological", cutoff=0)["inputs"]
        with pytest.raises(ValueError):
            run(mode="chronological")
        assert "Conflicting timestamps" in " ".join(findings(db.events("RV-004")))
        assert not db.history("RV-005") and not db.history("RV-004")


def test_timeline_cursor_and_equal_geometry(tmp_path):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = application()
    app.setQuitOnLastWindowClosed(False)
    path = tmp_path / "regular.db"
    w = Window(path, True, QSettings(str(tmp_path / "prefs.ini"), QSettings.IniFormat))
    try:
        w.show()
        settle(w)
        w.refresh("RV-003")
        w.open_current()
        ws = w.details
        ws.tabs.setCurrentIndex(5)
        settle(w)
        page = ws.timeline
        page.lo.setText("30")
        page.hi.setText("70")
        page.refresh()
        assert len(page.rows) == 1 and page.rows[0]["kind"] == "unknown period"
        page.seek(40)
        page.toggle()
        page.advance()
        page.pause()
        assert ws.chart.time == ws.diagnostic.time == 41 and "Estimated" in page.read.text()
        page.seek(120)
        page.cutoff()
        ws.execute.click()
        settle(w)
        assert ws.run["settings"]["cutoff"] == 120 and len(ws.run["inputs"]) == 268
        chart = Chart(ws.runs[0], 0, ws.run)
        chart.show()
        for width, height in [(800, 400), (480, 700)]:
            chart.resize(width, height)
            settle(w)
            view = chart.plot.getViewBox()
            view.scaleBy((0.65, 0.65))
            view.translateBy(x=30, y=4)
            settle(w)
            x, y = view.viewPixelSize()
            assert abs(x) == pytest.approx(abs(y), rel=1e-5)
        assert {item.name() for item in chart.plot.listDataItems()} >= {"Shared", "A only"}
        chart.close()
    finally:
        w.close()
        settle(w)
    assert not path.exists()
