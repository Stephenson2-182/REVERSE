"""Temporary synthetic investigations only."""

import json
import sqlite3
import sys
from zipfile import ZipFile

import numpy as np
import pytest

from experiments.baseline.synthetic import Config, generate
from reverse import __main__
from reverse.application.investigations import Investigations
from reverse.application.worker import decode
from reverse.domain.contracts import Status
from reverse.science.wls import analyze, reconstruct
from reverse.storage.recovery import backup, verify


@pytest.fixture
def store(tmp_path):
    with Investigations(tmp_path / "lab.db") as db:
        db.create("Training flight")
        yield db


CODE = "RV-001"


def register(store, rows, source="recorder", **kwargs):
    path = store.path.parent / "rows.json"
    path.write_text(json.dumps(rows))
    return store.register(CODE, path, source, kind="json", **kwargs)


def test_delayed_observations():
    rows, truth = generate(Config())
    batch = decode([[t + 3600, a, y, s] for t, a, y, s in rows])
    d = analyze(batch, [3660, 3700])
    expected = truth["theta"][:3] - 3600 * truth["theta"][3:]
    assert np.linalg.norm(d["candidate"]["theta"][:3] - expected) == pytest.approx(
        254.917312, abs=1e-5
    )
    assert not d["parameters_valid"] and d["trajectory_valid"]
    assert len(d["warnings"]) == 3 and min(d["epoch_half95_m"]) > 200
    assert d["ranges"]["E"][0] >= 3600
    assert reconstruct(batch, np.array([3660])).parameters is None
    assert analyze(batch, [3660], position_limit_m=400)["parameters_valid"]
    normal = decode(rows)
    forecast = analyze(normal, [60, 3600])
    assert forecast["parameters_valid"] and not forecast["trajectory_valid"]
    assert forecast["reliable_times"] == [True, False]
    assert forecast["status"] == Status.INSUFFICIENT
    assert not reconstruct(normal, np.array([3600])).trajectory
    assert reconstruct(normal, np.array([60])).status == Status.SUCCESS
    assert analyze(normal, [60], position_limit_m=0.1)["status"] == Status.INSUFFICIENT
    with pytest.raises(ValueError):
        analyze(normal, [-1])
    for bad in (0, np.inf, True):
        with pytest.raises(ValueError):
            analyze(normal, position_limit_m=bad)


def test_case_lifecycle(store):
    assert store.db.execute("PRAGMA foreign_keys").fetchone()[0]
    assert store.db.execute("SELECT version FROM migrations").fetchone()[0] == 1
    store.edit(
        CODE, description="quote '", incident_utc="2024-01-20T08:00:00+02:00", location="West"
    )
    assert store.search("WEST")[0]["incident_utc"].startswith("2024-01-20T06")
    assert not store.search("' OR 1=1")
    store.note(CODE, "Initial inspection")
    with pytest.raises(ValueError):
        store.edit(CODE, id="forged")
    with pytest.raises(ValueError):
        store.edit(CODE, incident_utc="2024-01-01")
    with pytest.raises(sqlite3.IntegrityError):
        store.edit(CODE, title=" ")
    assert store.open(CODE)["title"] == "Training flight"
    store.archive(CODE)
    with pytest.raises(ValueError):
        store.note(CODE, "late")
    store.archive(CODE, restore=True)
    assert store.open(CODE)["status"] == "open"
    assert [r[0] for r in store.db.execute("SELECT event FROM audit ORDER BY id")] == [
        "created",
        "edited",
        "note_added",
        "archived",
        "restored",
    ]


def test_duplicate_lineage_and_independent_identical(store):
    rows, _ = generate(Config())
    first = register(store, rows)
    assert register(store, rows, "alias") == first
    doubled = register(store, rows * 2)
    d = store.result(CODE, store.reconstruct(CODE))
    assert len(d["inputs"]) == 265
    assert len(d["diagnostics"]["duplicates"]) == 530
    assert d["estimate"]["se"][0] == pytest.approx(2.05805557165984)
    assert len(store.evidence(CODE)) == 2
    with pytest.raises(ValueError):
        register(store, rows, "second", independent=True)
    second = register(
        store, rows, "second", independent=True, provenance="independent calibrated instrument"
    )
    separate = store.result(CODE, store.reconstruct(CODE, [first, second]))
    assert len(separate["inputs"]) == 530
    assert separate["estimate"]["se"][0] == pytest.approx(d["estimate"]["se"][0] / np.sqrt(2))
    derived = register(store, rows[:10], "copy", parent=first)
    with pytest.raises(ValueError):
        store.reconstruct(CODE)
    with pytest.raises(ValueError):
        store.review(CODE, derived, "derived", exclude=False)
    store.review(CODE, derived, "same instrument")
    assert store.reconstruct(CODE, [doubled])
    changed = [rows[0].copy()]
    changed[0][2] += 1
    bad = register(store, changed)
    with pytest.raises(ValueError, match="conflicting"):
        store.reconstruct(CODE, [bad, first])


def test_unresolved(store):
    rows, _ = generate(Config())
    register(store, rows)
    other = register(store, rows[:10], "unknown")
    with pytest.raises(ValueError, match="review"):
        store.reconstruct(CODE)
    store.review(CODE, other, "separate calibrated recorder", exclude=False)
    assert len(store.result(CODE, store.reconstruct(CODE))["inputs"]) == 275


def test_history_and_rejected_results(store):
    rows, _ = generate(Config())
    a = register(store, rows[:120])
    b = register(store, rows[120:])
    full = store.reconstruct(CODE, times=[0, 60, 120])
    original = store.result(CODE, full)
    assert len(original["path"]) == 3
    assert len(original["estimate"]["covariance"]) == 6
    store.review(CODE, a, "low quality")
    with pytest.raises(ValueError):
        store.reconstruct(CODE, [a])
    later = store.reconstruct(CODE, [b], position_limit_m=0.01)
    rejected = store.result(CODE, later)
    assert "estimate" not in rejected and "path" not in rejected
    assert "candidate" not in rejected["diagnostics"]
    diff = store.compare(CODE, full, later)
    assert len(diff["removed"]) == 120 and "position_limit_m" in diff["changed_settings"]
    original["inputs"].clear()
    with Investigations(store.path) as second:
        repeat = second.reproduce(CODE, full)
        assert second.compare(CODE, full, repeat)["identical"]
        assert len(second.history(CODE)) == 3 and repeat != full
    new = store.create("Another")
    with pytest.raises(LookupError):
        store.reconstruct(new, [b])
    with pytest.raises(LookupError):
        store.result(new, full)
    with pytest.raises(sqlite3.IntegrityError), store.write():
        store.db.execute(
            "INSERT INTO estimates VALUES(?,?,?)", (store.open(CODE)["id"], later, "{}")
        )
    assert store.result(new, store.reconstruct(new))["status"] == Status.INSUFFICIENT


def test_interrupted_import(store, tmp_path, monkeypatch):
    path = tmp_path / "records.csv"
    path.write_text("sensor_id,t_s,axis,value_m,sigma_m\nS,0,E,1,2\nS,2,N,3,0")
    with pytest.raises(ValueError):
        store.register(CODE, path, "A", kind="csv")
    assert not store.evidence(CODE)
    path.write_text("sensor_id,t_s,axis,value_m,sigma_m\nS,0,E,1,2")
    store.register(CODE, path, "A", kind="csv")
    assert store.evidence(CODE)[0]["size"] == path.stat().st_size

    def interrupt(*args, **kwargs):
        raise KeyboardInterrupt

    with monkeypatch.context() as m:
        m.setattr(store, "audit", interrupt)
        with pytest.raises(KeyboardInterrupt):
            register(store, generate(Config())[0])
        with pytest.raises(KeyboardInterrupt):
            store.reconstruct(CODE)
    assert len(store.evidence(CODE)) == 1 and not store.history(CODE)
    assert store.db.execute("SELECT count(*) FROM files").fetchone()[0] == 1
    assert store.db.execute("SELECT count(*) FROM observations").fetchone()[0] == 1


def test_recovery(store, tmp_path):
    rows, _ = generate(Config())
    register(store, rows)
    rid = store.reconstruct(CODE)
    archive = tmp_path / "backup.zip"
    backup(store, archive)
    with pytest.raises(FileExistsError):
        backup(store, archive)
    with pytest.raises(FileExistsError):
        verify(archive, store.path)
    with store.db:
        store.db.execute("UPDATE files SET content=zeroblob(size)")
    assert not all(store.integrity(CODE).values())
    with pytest.raises(ValueError):
        store.reconstruct(CODE)
    with pytest.raises(ValueError):
        backup(store, tmp_path / "broken.zip")
    new = tmp_path / "recovered.db"
    verify(archive, new)
    with Investigations(new) as recovered:
        assert all(recovered.integrity(CODE).values())
        assert recovered.compare(CODE, rid, recovered.reproduce(CODE, rid))["identical"]
    corrupt = tmp_path / "wrong.zip"
    with ZipFile(corrupt, "w") as z:
        z.writestr("catalog.sqlite3", b"damage")
        z.writestr("sha256", "false")
    with pytest.raises(ValueError):
        verify(corrupt, tmp_path / "never.db")
    assert not (tmp_path / "never.db").exists()


def test_cli(tmp_path, monkeypatch, capsys):
    def invoke(*args):
        monkeypatch.setattr(sys, "argv", ["reverse", "--db", str(tmp_path / "cli.db"), *args])
        assert __main__.main() == 0
        return json.loads(capsys.readouterr().out)

    assert invoke("case", "create", "--title", "Test")["code"] == CODE
    assert len(invoke("case", "list")) == 1
    assert invoke("case", "show", CODE)["title"] == "Test"
    path = tmp_path / "obs.json"
    path.write_text(json.dumps(generate(Config())[0]))
    eid = invoke("evidence", "add", CODE, str(path), "--kind", "json", "--source", "A")
    assert invoke("evidence", "list", CODE)[0]["id"] == eid
    rid = invoke("reconstruct", CODE)["id"]
    replay = invoke("reproduce", CODE, rid)["id"]
    assert invoke("compare", CODE, rid, replay)["identical"]
    assert invoke("result", CODE, rid)["status"] == "success"
    assert len(invoke("history", CODE)) == 2
    assert all(invoke("integrity", CODE).values())
    invoke("case", "note", CODE, "note")
    assert invoke("notes", CODE)[0]["body"] == "note"
    assert invoke("audit", CODE)
    archive = str(tmp_path / "save.zip")
    invoke("backup", "--output", archive)
    invoke("verify-backup", archive, "--restore-to", str(tmp_path / "restore.db"))


def test_unknown_database_and_default_location(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    with Investigations() as app:
        assert app.path == tmp_path / "REVERSE" / "cases.sqlite3"
        app.db.execute("PRAGMA user_version=99")
    with pytest.raises(ValueError):
        Investigations()
    other = tmp_path / "other.db"
    db = sqlite3.connect(other)
    db.execute("CREATE TABLE unrelated(id)")
    db.close()
    with pytest.raises(ValueError):
        Investigations(other)


def test_opaque_archive_and_scope(store, tmp_path):
    path = tmp_path / "evidence.bin"
    path.write_bytes(bytes(range(256)))
    eid = store.register(CODE, path, "A", kind="video", description="raw")
    path.write_bytes(b"changed")
    assert store.db.execute("SELECT content FROM files").fetchone()[0] == bytes(range(256))
    assert store.evidence(CODE)[0]["review"] == "pending"
    with pytest.raises(ValueError):
        store.review(CODE, eid, "")
    with pytest.raises(sqlite3.IntegrityError):
        store.register(store.create("Test"), path, "B", parent=eid)
    assert not store.evidence("RV-002")


def test_demo_uses_temporary_catalog(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(sys, "argv", ["reverse", "case-demo"])
    assert __main__.main() == 0
    report = capsys.readouterr().out
    assert "exact replay True" in report and "Integrity True" in report
    assert "Shifted insufficient_evidence" in report
    assert not (tmp_path / "REVERSE").exists()
