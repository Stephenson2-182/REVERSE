"""Reproduce normalization drift and document-first registration using temporary catalogs."""

import json
import sqlite3
import sys
from contextlib import closing
from zipfile import ZipFile

import pytest

from experiments.baseline.synthetic import Config, generate
from reverse import __main__
from reverse.application.investigations import Investigations
from reverse.application.worker import decode
from reverse.science.wls import analyze
from reverse.storage.catalog import digest
from reverse.storage.recovery import backup, verify

CODE = "RV-001"


@pytest.fixture
def evidence(tmp_path):
    path = tmp_path / "input.json"
    path.write_text(json.dumps(generate(Config())[0]))
    return path


@pytest.fixture
def catalog(tmp_path, evidence):
    with Investigations(tmp_path / "lab.db") as store:
        store.create("sensor test")
        store.register(CODE, evidence, "original", kind="json")
        yield store


def pack(db, path):
    # Model a self-consistent ZIP checksum with inconsistent SQLite contents.
    raw = db.read_bytes()
    with ZipFile(path, "w") as z:
        z.writestr("catalog.sqlite3", raw)
        z.writestr("sha256", digest(raw))


def test_east_shift_rejected_before_fit_and_recovery(catalog, tmp_path, monkeypatch):
    original = catalog.reconstruct(CODE)
    first = catalog.result(CODE, original)
    assert first["estimate"]["theta"][0] == pytest.approx(1002.62169279)
    with catalog.db:
        catalog.db.execute("UPDATE measurements SET value=value+100 WHERE axis='E'")
    assert not all(catalog.integrity(CODE).values())
    with monkeypatch.context() as m:
        m.setattr(
            "reverse.application.investigations.analyze",
            lambda *a, **kw: pytest.fail("WLS invoked on inconsistent data"),
        )
        with pytest.raises(ValueError, match="normalized integrity failure"):
            catalog.reconstruct(CODE)
    assert len(catalog.history(CODE)) == 1
    assert catalog.compare(CODE, original, catalog.reproduce(CODE, original))["identical"]
    assert catalog.result(CODE, original) == first
    with pytest.raises(ValueError, match="normalized"):
        backup(catalog, tmp_path / "backup.zip")
    archive = tmp_path / "inconsistent.zip"
    pack(catalog.path, archive)
    for dest in [None, tmp_path / "invalid.db"]:
        with pytest.raises(ValueError, match="normalized"):
            verify(archive, dest)
    assert not (tmp_path / "invalid.db").exists()
    assert not all(catalog.integrity(CODE).values())


@pytest.mark.parametrize(
    "mutation",
    [
        "UPDATE measurements SET sigma=sigma+1",
        "UPDATE measurements SET axis='U'",
        "UPDATE observations SET t=t+.01",
        "UPDATE observations SET sensor='different'",
        "UPDATE observations SET row_no=999 WHERE row_no=1",
        "UPDATE evidence SET source='alias'",
        "UPDATE normalization SET parser='json-2'",
        "UPDATE normalization SET rules='offset=100'",
        "UPDATE normalization SET canonical='[]'",
        "DELETE FROM normalization",
        "DELETE FROM measurements WHERE axis='N'",
        "INSERT INTO observations SELECT cid,'extra',evidence_id,999,sensor,t FROM observations LIMIT 1",
    ],
)
def test_mutations(catalog, mutation):
    with catalog.db:
        catalog.db.execute(mutation)
    assert not all(catalog.integrity(CODE).values())
    with pytest.raises(ValueError, match="integrity"):
        catalog.reconstruct(CODE)


def test_selected_subset_and_association(catalog, tmp_path):
    other = tmp_path / "file.csv"
    other.write_text("sensor_id,t_s,axis,value_m,sigma_m\nS2,2,E,0.25,1\n")
    first = catalog.evidence(CODE)[0]["id"]
    second = catalog.register(CODE, other, "original", kind="csv")
    assert all(catalog.integrity(CODE).values())
    with catalog.db:
        catalog.db.execute(
            "UPDATE observations SET sensor='forged' WHERE evidence_id=?", (second,)
        )
    assert catalog.reconstruct(CODE, [first])
    with pytest.raises(ValueError, match="integrity"):
        catalog.reconstruct(CODE, [second])
    with catalog.db:
        catalog.db.execute(
            "UPDATE observations SET evidence_id=?,row_no=999 WHERE evidence_id=?",
            (first, second),
        )
    with pytest.raises(ValueError, match="unexpected records"):
        catalog.reconstruct(CODE, [first])


def test_reclassification_cli(tmp_path, evidence, monkeypatch, capsys):
    path = tmp_path / "case.db"
    raw = evidence.read_bytes()
    with Investigations(path) as store:
        store.create("Document")
        eid = store.register(CODE, evidence, "original")
        with pytest.raises(ValueError, match="reclassify"):
            store.register(CODE, evidence, "original", kind="json")
        assert not store.db.execute("SELECT 1 FROM measurements").fetchone()
        old = store.reconstruct(CODE)
    evidence.unlink()
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "reverse",
            "--db",
            str(path),
            "evidence",
            "reclassify",
            CODE,
            eid,
            "--kind",
            "json",
            "--reason",
            "identified sensor export",
        ],
    )
    assert __main__.main() == 0
    assert json.loads(capsys.readouterr().out) == eid
    with Investigations(path) as store:
        assert store.result(CODE, old)["inputs"] == []
        assert len(store.result(CODE, store.reconstruct(CODE))["inputs"]) == 265
        with pytest.raises(ValueError, match="already parsed"):
            store.reclassify(CODE, eid, "json", "again")
        assert store.db.execute("SELECT count(*) FROM measurements").fetchone()[0] == 265
        assert store.db.execute("SELECT content FROM files").fetchone()[0] == raw
        assert [
            r[0] for r in store.db.execute("SELECT parser FROM normalization ORDER BY revision")
        ] == ["opaque-1", "json-1"]
        assert (
            "identified sensor export"
            in store.db.execute(
                "SELECT detail FROM audit WHERE event='reclassified'"
            ).fetchone()[0]
        )
        assert all(store.integrity(CODE).values())


def test_failed_reclassification_rolls_back(tmp_path):
    bad = tmp_path / "bad"
    bad.write_text('[[1,"E",2,1],[1,"N",2,-1]]')
    with Investigations(tmp_path / "x.db") as db:
        code = db.create("opaque")
        eid = db.register(code, bad, "source")
        with pytest.raises(ValueError):
            db.reclassify(code, eid, "json", "try")
        assert db.evidence(code)[0]["kind"] == "document"
        assert not db.db.execute("SELECT 1 FROM observations").fetchone()
        assert all(db.integrity(code).values())


@pytest.mark.parametrize("broken", [False, True])
def test_v1_backup_and_atomic_migration(catalog, tmp_path, broken):
    rid = catalog.reconstruct(CODE)
    legacy = tmp_path / "legacy.db"
    with closing(sqlite3.connect(legacy)) as db:
        catalog.db.backup(db)
        db.executescript(
            "DROP TABLE normalization; DELETE FROM migrations WHERE version=2; PRAGMA user_version=1;"
        )
        if broken:
            with db:
                db.execute("UPDATE measurements SET value=value+100")
    archive = tmp_path / "legacy.zip"
    pack(legacy, archive)
    dest = tmp_path / "restored.db"
    if broken:
        with pytest.raises(ValueError, match="integrity"):
            verify(archive, dest)
        with pytest.raises(ValueError, match="integrity"):
            Investigations(legacy)
        with closing(sqlite3.connect(legacy)) as db:
            assert db.execute("PRAGMA user_version").fetchone()[0] == 1
            assert not db.execute(
                "SELECT 1 FROM sqlite_master WHERE name='normalization'"
            ).fetchone()
        assert not dest.exists()
    else:
        verify(archive, dest)
        with Investigations(dest) as recovered:
            assert recovered.db.execute("PRAGMA user_version").fetchone()[0] == 2
            assert all(recovered.integrity(CODE).values())
            assert recovered.result(CODE, rid) == catalog.result(CODE, rid)


def test_precision_scope():
    rows, _ = generate(Config())
    batch = decode(rows)
    epoch = analyze(batch)["acceptance"]
    assert epoch["initial_epoch"] and epoch["requested_timestamps"] is None
    assert epoch["decision_scope"] == "epoch_only" and epoch["interval_basis"] == "observed"
    queried = analyze(batch, [60, 3600])["acceptance"]
    assert queried["observed_timestamps"] and not queried["requested_timestamps"]
    assert not queried["entire_interval"] and queried["interval_s"] == [60, 3600]
    shifted = decode([[t + 3600, a, y, s] for t, a, y, s in rows])
    late = analyze(shifted, [3610, 3660])["acceptance"]
    assert (
        not late["initial_epoch"] and late["entire_interval"] and late["requested_timestamps"]
    )
    assert analyze(decode([]))["acceptance"]["entire_interval"] is None
