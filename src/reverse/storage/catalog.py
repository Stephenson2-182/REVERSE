"""Transactional local catalog. Archived bytes participate in the same SQLite commit."""

import hashlib
import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4


def now() -> str:
    return datetime.now(UTC).isoformat()


def uid() -> str:
    return uuid4().hex


def encode(data: object) -> str:
    return json.dumps(data, sort_keys=True, allow_nan=False, separators=(",", ":"))


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def timestamp(value: str | None) -> str | None:
    if value is None:
        return None
    dt = datetime.fromisoformat(value)
    if not dt.tzinfo:
        raise ValueError("include a UTC offset")
    return dt.astimezone(UTC).isoformat()


class Catalog:
    def __init__(self, path: Path | None = None):
        self.path = (
            Path(path)
            if path
            else Path(os.environ["LOCALAPPDATA"]) / "REVERSE" / "cases.sqlite3"
        )
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.path)
        self.db.row_factory = sqlite3.Row
        try:
            self.db.execute("PRAGMA foreign_keys=ON")
            version = self.db.execute("PRAGMA user_version").fetchone()[0]
            if version == 0:
                if self.db.execute("SELECT 1 FROM sqlite_master WHERE type='table'").fetchone():
                    raise ValueError("refusing to initialize an unrelated database")
                sql = Path(__file__).with_name("migrations") / "001.sql"
                self.db.executescript(sql.read_text(encoding="utf8"))
            elif version not in (1, 2):
                raise ValueError("unknown schema")
            if not self.db.execute("SELECT 1 FROM migrations WHERE version=1").fetchone():
                raise ValueError("missing migration record")
            if version < 2:
                from .normalization import migrate

                migrate(self.db)
            elif not self.db.execute("SELECT 1 FROM migrations WHERE version=2").fetchone():
                raise ValueError("missing normalization migration")
            if not self.db.execute("SELECT 1 FROM migrations WHERE version=3").fetchone():
                self.db.executescript(
                    (Path(__file__).with_name("migrations") / "003.sql").read_text(
                        encoding="utf8"
                    )
                )
            if not self.db.execute("SELECT 1 FROM migrations WHERE version=4").fetchone():
                self.db.executescript(
                    (Path(__file__).with_name("migrations") / "004.sql").read_text(
                        encoding="utf8"
                    )
                )
            if not self.db.execute("SELECT 1 FROM migrations WHERE version=5").fetchone():
                self.db.executescript(
                    (Path(__file__).with_name("migrations") / "005.sql").read_text(
                        encoding="utf8"
                    )
                )
        except BaseException:
            self.db.close()
            raise

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.db.close()

    @contextmanager
    def write(self):
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            yield

    def one(self, sql: str, *args) -> dict:
        row = self.db.execute(sql, args).fetchone()
        if row is None:
            raise LookupError("record not found in this investigation")
        return dict(row)

    def many(self, sql: str, *args) -> list[dict]:
        return [dict(r) for r in self.db.execute(sql, args)]

    def audit(self, cid: str, event: str, **detail) -> None:
        at = now()
        self.db.execute(
            "INSERT INTO audit(cid,at,event,detail) VALUES(?,?,?,?)",
            (cid, at, event, encode(detail)),
        )
        self.db.execute("UPDATE cases SET modified=? WHERE id=?", (at, cid))

    def open(self, code: str) -> dict:
        return self.one("SELECT * FROM cases WHERE code=?", code)

    def active(self, code: str) -> str:
        case = self.open(code)
        if case["status"] != "open":
            raise ValueError("archived case is read-only")
        return case["id"]

    def create(
        self,
        title: str,
        description="",
        category="aviation",
        incident_utc=None,
        location="",
        initial_note="",
    ) -> str:
        with self.write():
            cid = uid()
            code = f"RV-{self.db.execute('SELECT count(*)+1 FROM cases').fetchone()[0]:03d}"
            self.db.execute(
                "INSERT INTO cases VALUES(?,?,?,?,?,?,?,?,?,?)",
                (
                    cid,
                    code,
                    title,
                    description,
                    category,
                    timestamp(incident_utc),
                    location,
                    "open",
                    now(),
                    now(),
                ),
            )
            self.audit(cid, "created", code=code, title=title)
            if initial_note.strip():
                self.db.execute(
                    "INSERT INTO notes(cid,at,body) VALUES(?,?,?)", (cid, now(), initial_note)
                )
                self.audit(cid, "note_added")
        return code

    def search(self, text: str = "") -> list[dict]:
        return self.many(
            """SELECT * FROM cases WHERE instr(lower(code||' '||title||' '||description||' '||location||' '||category),lower(?))>0 ORDER BY created""",
            text,
        )

    def edit(self, code: str, *, confirm_domain_change=False, **changes) -> None:
        if not changes or changes.keys() - {
            "title",
            "description",
            "category",
            "incident_utc",
            "location",
        }:
            raise ValueError("invalid metadata fields")
        with self.write():
            cid = self.active(code)
            if (
                "category" in changes
                and changes["category"] != self.open(code)["category"]
                and self.db.execute("SELECT 1 FROM runs WHERE cid=?", (cid,)).fetchone()
                and not confirm_domain_change
            ):
                raise ValueError("Historical results exist. Confirm domain change explicitly.")
            if "incident_utc" in changes:
                changes["incident_utc"] = timestamp(changes["incident_utc"])
            fields = ",".join(f"{k}=?" for k in changes)
            self.db.execute(f"UPDATE cases SET {fields} WHERE id=?", (*changes.values(), cid))
            self.audit(cid, "edited", changes=changes)

    def archive(self, code: str, *, restore=False) -> None:
        with self.write():
            cid = self.open(code)["id"]
            self.db.execute(
                "UPDATE cases SET status=? WHERE id=?", ("open" if restore else "archived", cid)
            )
            self.audit(cid, "restored" if restore else "archived")

    def note(self, code: str, body: str) -> None:
        with self.write():
            cid = self.active(code)
            self.db.execute("INSERT INTO notes(cid,at,body) VALUES(?,?,?)", (cid, now(), body))
            self.audit(cid, "note_added")
