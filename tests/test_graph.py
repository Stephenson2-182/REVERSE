"""Phase 5 case isolation, migrations, provenance and Qt workflows."""

import json
import os
import sqlite3
from pathlib import Path

import pytest
from PySide6.QtCore import QPoint, QSettings, Qt
from PySide6.QtTest import QTest

from experiments.screenshots import settle
from experiments.workspace_demo import populate
from reverse.application.investigations import Investigations
from reverse.domain.graph import shortest, walk
from reverse.storage.recovery import backup, verify
from reverse.ui.app import application
from reverse.ui.main_window import Window


@pytest.fixture
def demo(tmp_path):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = application()
    app.setQuitOnLastWindowClosed(False)
    db = tmp_path / "regular.db"
    w = Window(db, True, QSettings(str(tmp_path / "p.ini"), QSettings.IniFormat))
    try:
        w.show()
        w.resize(1500, 900)
        settle(w)
        w.refresh("RV-003")
        w.open_current()
        yield w
    finally:
        w.close()
        settle(w)
        assert not db.exists()


def test_visible_cutoff_without_go(demo):
    ws = demo.details
    ws.tabs.setCurrentIndex(5)
    settle(demo)
    page = ws.timeline
    page.seek(160)
    for bad in ("", "oops", "nan", "inf"):
        page.time.setText(bad)
        page.cut.click()
        assert ws.tabs.currentIndex() == 5 and "No cutoff" in page.read.text()
    for cutoff, count, status in [(30, 3, "insufficient_evidence"), (160, 519, "success")]:
        ws.tabs.setCurrentIndex(5)
        page = ws.timeline
        page.time.selectAll()
        QTest.keyClicks(page.time, str(cutoff))
        QTest.mouseClick(page.cut, Qt.LeftButton)
        assert ws.tabs.currentIndex() == 2 and float(ws.cutoff.text()) == cutoff
        ws.execute.click()
        settle(demo)
        assert ws.run["settings"]["cutoff"] == cutoff
        assert ws.run["status"] == status and len(ws.run["inputs"]) == count


def test_event_revision_and_projection(tmp_path):
    with Investigations(tmp_path / "test.db") as db:
        code = db.create("Test")
        f = tmp_path / "doc.json"
        f.write_text('[[0,"E",3,1]]')
        eid = db.register(code, f, "A")
        other = db.save_event(code, "Second", lo=2, identity="key")
        key = db.save_event(
            code,
            "First",
            description="old",
            source="S",
            category="X",
            lo=0,
            hi=1,
            available=8,
            links=[eid],
            precedes=other,
            identity="key",
        )
        old = db.events(code)[0]
        graph = db.graph(code)
        assert (eid, key, "Linked to") in graph["edges"]
        assert any(k[2] == "Contradicts" for k in graph["edges"])
        db.reclassify(code, eid, "json", "verified")
        assert db.graph(code)["nodes"][eid]["record"]["kind"] == "json"
        db.save_event(
            code,
            "Edited",
            id=key,
            kind="inferred",
            lo=4,
            hi=5,
            available=7,
            description="new",
            source="B",
            category="Z",
        )
        revision = db.revisions(code)[0]
        assert json.loads(revision["previous"]) == old
        assert json.loads(revision["current"]) == db.events(code)[1]
        assert revision["at"] and not db.graph(code)["edges"]
        with pytest.raises(sqlite3.IntegrityError):
            db.save_event(code, "bad", id=key, links=["missing"])
        assert db.revisions(code)[0] == revision
        with pytest.raises(sqlite3.IntegrityError), db.db:
            db.db.execute("DELETE FROM event_revisions")


def test_graph_storage_and_backup(tmp_path):
    with Investigations(tmp_path / "case.db") as db:
        code = db.create("Local")
        other = db.create("Other")
        f = tmp_path / "source.txt"
        f.write_text("example")
        eid = db.register(code, f, "source")
        a = db.save_entity(code, "A", "Person", links=[eid])
        b = db.save_entity(code, "B", "Organization")
        c = db.save_entity(other, "C", "Device")
        for source, target, kind in [(a, a, "Supports"), (a, b, "Invalid"), (a, c, "Supports")]:
            with pytest.raises((ValueError, LookupError)):
                db.relate(code, source, target, kind, "reason")
        with pytest.raises(sqlite3.IntegrityError):
            db.save_entity(other, "Foreign", "Person", links=[eid])
        rid = db.relate(code, a, b, "Involves", "Test", [eid])
        with pytest.raises(ValueError):
            db.relate(code, a, b, "Involves", "again")
        db.review_relation(code, rid, "Reviewed")
        db.save_entity(code, "Renamed", "Person", id=a, links=[eid])
        db.position(code, a, 10, 31)
        expected = db.graph(code)
        assert (
            c not in expected["nodes"]
            and expected["edges"][a, b, "Involves"]["review"] == "Reviewed"
        )
        db.archive(code)
        with pytest.raises(ValueError):
            db.position(code, a, 1, 1)
        with pytest.raises(ValueError):
            db.review_relation(code, rid, "Pending")
        backup(db, tmp_path / "case.zip")
    verify(tmp_path / "case.zip", tmp_path / "new.db")
    with Investigations(tmp_path / "new.db") as db:
        assert db.graph(code) == expected


def test_components_paths_and_cycles(tmp_path):
    with Investigations(tmp_path / "test.db") as db:
        code = db.create("Case")
        a, b, c, d = [db.save_event(code, title) for title in "ABCD"]
        for x, y in [(a, b), (b, c)]:
            db.relate(code, x, y, "Precedes", "assertion")
        g = db.graph(code)
        assert g["components"] == 2 and shortest(c, a, g["edges"], True) is None
        assert len(shortest(c, a, g["edges"])) == 2 and shortest(a, d, g["edges"]) is None
        assert set(walk(a, g["edges"])) == {a, b, c}
        db.relate(code, c, a, "Precedes", "assertion")
        db.relate(code, a, b, "Supports", "one")
        db.relate(code, a, b, "Contradicts", "two")
        flags = {x[0] for x in db.graph(code)["findings"]}
        assert {"Temporal conflict", "Conflict", "Isolated", "Unreferenced"} <= flags


def test_shared_origin(tmp_path):
    with Investigations(tmp_path / "case.db") as db:
        code = db.create("Sources")
        f = tmp_path / "file.txt"
        f.write_text("original")
        parent = db.register(code, f, "sensor")
        for i in range(2):
            f.write_text(str(i))
            db.register(code, f, "copy" + str(i), parent=parent)
        g = db.graph(code)
        assert any(k == "Shared origin" and len(ids) == 3 for k, _, ids, _ in g["findings"])


def test_upgrade_without_invented_revisions(tmp_path):
    path = tmp_path / "old.db"
    folder = Path("src/reverse/storage/migrations")
    with sqlite3.connect(path) as conn:
        for name in ("001", "002", "003"):
            conn.executescript((folder / (name + ".sql")).read_text())
        conn.execute("INSERT OR IGNORE INTO migrations(version) VALUES(2)")
        conn.execute("PRAGMA user_version=2")
        conn.execute(
            "INSERT INTO cases VALUES('id','RV-001','Test','','road',NULL,'','open','a','a')"
        )
        conn.execute(
            "INSERT INTO events(cid,id,title,kind) VALUES('id','event','Existing','reported')"
        )
    conn.close()
    with Investigations(path) as db:
        assert not db.revisions("RV-001")
        db.save_event("RV-001", "Updated", id="event")
        assert json.loads(db.revisions("RV-001")[0]["previous"])["title"] == "Existing"
        assert db.graph("RV-001")["nodes"]["event"]["name"] == "Updated"


def test_scene_filter_selection_and_drag(demo):
    ws = demo.details
    ws.tabs.setCurrentIndex(6)
    settle(demo)
    g = ws.graph
    g.nt.setCurrentText("Device")
    assert len(g.canvas.items_by_id) == 3
    g.search.setText("Radar A")
    g.find()
    key = g.current
    assert g.nodes[key]["kind"] == "Device"
    g.nt.setCurrentIndex(0)
    g.rt.setCurrentText("Observed by")
    assert len(g.canvas.arrows) == 3
    view = g.canvas
    item = view.items_by_id[key]
    start = view.mapFromScene(item.pos())
    end = start + QPoint(12, 18)
    QTest.mousePress(view.viewport(), Qt.LeftButton, pos=start)
    QTest.mouseMove(view.viewport(), end, delay=25)
    QTest.mouseRelease(view.viewport(), Qt.LeftButton, pos=end)
    assert key in g.data["positions"]
    ws.send("inspect")
    settle(demo)
    assert key in ws.graph.data["positions"]
    ws.graph.navigate(next(r["id"] for r in ws.row["events"]))
    assert ws.tabs.currentIndex() == 5


def test_demo_projections(tmp_path):
    with Investigations(tmp_path / "demo.db") as db:
        populate(db)
        assert any(n["kind"] == "Analyst claim" for n in db.graph("RV-005")["nodes"].values())
        assert any(k == "Temporal conflict" for k, *_ in db.graph("RV-004")["findings"])
        assert any(n["kind"] == "Reconstruction" for n in db.graph("RV-003")["nodes"].values())


def test_graph_dialog_roundtrip(demo):
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication

    ws = demo.details
    ws.tabs.setCurrentIndex(6)
    settle(demo)

    def new_entity():
        d = QApplication.activeModalWidget()
        d.fields["name"].setText("Synthetic device")
        d.kind.setCurrentText("Device")
        d.refs.item(0).setCheckState(Qt.Checked)
        d.accept()

    QTimer.singleShot(25, new_entity)
    ws.graph.add.click()
    settle(demo)
    graph = ws.graph
    k = next(k for k, n in graph.nodes.items() if n["name"] == "Synthetic device")
    graph.select(k)
    dest = ws.ev[0]["id"]
    graph.end.setCurrentIndex(graph.end.findData(dest))

    def new_link():
        d = QApplication.activeModalWidget()
        d.kind.setCurrentText("Associated with")
        d.fields["reason"].setText("Training link")
        d.accept()

    QTimer.singleShot(25, new_link)
    graph.link.click()
    settle(demo)
    graph = ws.graph
    key = (k, dest, "Associated with")
    assert graph.edges[key]["reason"] == "Training link"
    arrow = graph.canvas.arrows[key]
    point = graph.canvas.mapFromScene(arrow.box.mapToScene(arrow.box.rect().center()))
    QTest.mouseClick(graph.canvas.viewport(), Qt.LeftButton, pos=point)
    assert graph.current == key and graph.review.isEnabled()
    graph.start.setCurrentIndex(graph.start.findData(k))
    graph.end.setCurrentIndex(graph.end.findData(dest))
    graph.path()
    assert "1 hops" in graph.info.toPlainText()
