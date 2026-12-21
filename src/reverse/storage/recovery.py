"""Verified backups for trusted local catalogs. Restore only to a new file."""

import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

from .catalog import Catalog, digest
from .normalization import canonical, check


def _validate(path: Path) -> None:
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        schema = db.execute("PRAGMA user_version").fetchone()[0]
        if (
            schema not in (1, 2)
            or db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]
            or db.execute("PRAGMA foreign_key_check").fetchone()
        ):
            raise ValueError("database integrity or schema failure")
        if not db.execute("SELECT 1 FROM migrations WHERE version=1").fetchone():
            raise ValueError("missing migration record")
        if (
            schema == 2
            and not db.execute("SELECT 1 FROM migrations WHERE version=2").fetchone()
        ):
            raise ValueError("missing normalization migration")
        db.row_factory = sqlite3.Row
        for e in db.execute("SELECT * FROM evidence").fetchall():
            if schema == 1:
                canonical(db, e)
            else:
                check(db, e)
        for sha, size, raw in db.execute("SELECT digest,size,content FROM files"):
            if digest(raw) != sha or size != len(raw):
                raise ValueError("evidence digest mismatch")


def backup(store: Catalog, output: Path) -> None:
    """SQLite online snapshot includes every original byte."""
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "catalog.sqlite3"
        with closing(sqlite3.connect(path)) as target:
            store.db.backup(target)
        _validate(path)
        raw = path.read_bytes()
        with ZipFile(output, "x", ZIP_DEFLATED) as archive:
            archive.writestr("catalog.sqlite3", raw)
            archive.writestr("sha256", digest(raw))
    verify(output)


def verify(archive: Path, destination: Path | None = None) -> None:
    """Verify CRC, SHA-256, SQLite constraints and embedded files before optional restoration."""
    with ZipFile(archive) as z:
        if sorted(z.namelist()) != ["catalog.sqlite3", "sha256"]:
            raise ValueError("unexpected archive entries")
        raw = z.read("catalog.sqlite3")
        if digest(raw).encode() != z.read("sha256"):
            raise ValueError("backup digest mismatch")
    with TemporaryDirectory(dir=destination.parent if destination else None) as folder:
        path = Path(folder).resolve() / "checked.sqlite3"
        path.write_bytes(raw)
        _validate(path)
        if destination:
            # Atomic create-only publication on Windows NTFS. Never replace an existing case.
            destination.hardlink_to(path)
