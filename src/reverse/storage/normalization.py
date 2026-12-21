"""Versioned source-to-scalar verification. No repair operations."""

import csv
import io
import json
import sqlite3
from pathlib import Path

from reverse.domain.contracts import Axis, Measurement, Uncertainty

from .catalog import digest, encode

SCIENTIFIC = ("csv", "json")


def records(raw: bytes, kind: str):
    """Phase 2 scalar formats only. Other evidence stays opaque."""
    if kind == "csv":
        reader = csv.reader(io.StringIO(raw.decode("utf-8-sig")))
        if next(reader, None) != ["sensor_id", "t_s", "axis", "value_m", "sigma_m"]:
            raise ValueError("expected Phase 2 CSV header")
        for sensor, t, a, y, s in reader:
            if not sensor.strip():
                raise ValueError("missing sensor")
            yield sensor, Measurement(float(t), Axis(a), float(y), Uncertainty(float(s)))
    elif kind == "json":
        rows = json.loads(raw)
        if type(rows) is not list:
            raise ValueError("expected scalar row list")
        for t, a, y, s in rows:
            yield "S1", Measurement(t, Axis(a), y, Uncertainty(s))


def canonical(db: sqlite3.Connection, e: sqlite3.Row) -> tuple:
    """Reparse the original and compare every ordinal, identity and binary64 quantity."""
    cid, eid, kind = e["cid"], e["id"], e["kind"]
    file = db.execute(
        "SELECT content,size FROM files WHERE cid=? AND digest=?", (cid, e["digest"])
    ).fetchone()
    if (
        not file
        or not isinstance(file[0], bytes)
        or len(file[0]) != file[1]
        or digest(file[0]) != e["digest"]
    ):
        raise ValueError(f"evidence integrity failure: archived bytes for {eid}")
    parser = f"{kind}-1" if kind in SCIENTIFIC else "opaque-1"
    rules = (
        "identity ENU SI; elapsed s; metres; sigma m; binary64; "
        + ("sensor=S1" if kind == "json" else "sensor=CSV column")
        if kind in SCIENTIFIC
        else "no measurement extraction"
    )
    actual = iter(
        db.execute(
            """SELECT o.id,o.row_no,o.sensor,o.t,m.axis,m.value,m.sigma
        FROM observations o LEFT JOIN measurements m ON m.cid=o.cid AND m.oid=o.id
        WHERE o.cid=? AND o.evidence_id=? ORDER BY o.row_no""",
            (cid, eid),
        ).fetchall()
    )
    normalized = []
    for ordinal, (sensor, m) in enumerate(records(file[0], kind), 1):
        row = next(actual, None)
        expected = (
            ordinal,
            sensor,
            float(m.t_s),
            m.axis.value,
            float(m.value_m),
            float(m.uncertainty.sigma_m),
        )
        if not row or tuple(row)[1:] != expected:
            raise ValueError(
                f"normalized integrity failure: evidence {eid}, record {ordinal} missing or changed"
            )
        normalized.append(
            [
                row[0],
                ordinal,
                sensor,
                *[float(x or 0).hex() if isinstance(x, float) else x for x in expected[2:]],
            ]
        )
    if next(actual, None):
        raise ValueError(f"normalized integrity failure: unexpected records for {eid}")
    payload = encode(
        {
            "binding": {
                k: e[k]
                for k in (
                    "cid",
                    "id",
                    "source",
                    "digest",
                    "kind",
                    "parent",
                    "provenance",
                    "observed",
                    "filename",
                    "imported",
                )
            },
            "parser": parser,
            "rules": rules,
            "rows": normalized,
        }
    )
    return parser, rules, payload, digest(payload.encode("utf8"))


def seal(db: sqlite3.Connection, e: sqlite3.Row, origin: str) -> None:
    revision = 2 if origin == "reclassified" else 1
    db.execute(
        "INSERT INTO normalization VALUES(?,?,?,?,?,?,?,?)",
        (e["cid"], e["id"], revision, *canonical(db, e), origin),
    )


def check(db: sqlite3.Connection, e: sqlite3.Row) -> None:
    expected = canonical(db, e)
    manifest = db.execute(
        """SELECT parser,rules,canonical,sha256 FROM normalization
        WHERE cid=? AND eid=? ORDER BY revision DESC LIMIT 1""",
        (e["cid"], e["id"]),
    ).fetchone()
    if not manifest or tuple(manifest) != expected:
        raise ValueError(
            f"normalized integrity failure: source association or manifest changed for {e['id']}"
        )


def migrate(db: sqlite3.Connection) -> None:
    """Schema 1 has no manifests. Refuse inconsistent rows rather than sealing them."""
    with db:
        db.executescript(
            (Path(__file__).with_name("migrations") / "002.sql").read_text(encoding="utf8")
        )
        if db.execute("PRAGMA foreign_key_check").fetchone():
            raise ValueError("legacy foreign key integrity failure")
        for e in db.execute("SELECT * FROM evidence").fetchall():
            seal(db, e, "verified-v1-migration")
        db.execute("INSERT INTO migrations(version) VALUES(2)")
        db.execute("PRAGMA user_version=2")
