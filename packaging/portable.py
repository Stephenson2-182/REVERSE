"""Verify a one-folder Windows distribution and its extracted copy."""

import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import pefile


def portable(root: Path, dest: Path):
    files = {p.relative_to(root.parent).as_posix(): p for p in root.rglob("*") if p.is_file()}
    for f in (
        "qwindows.dll",
        "qsvg.dll",
        "python312.dll",
        "Qt6PrintSupport.dll",
        "sqlite3.dll",
        "dark.qss",
        "reverse.ico",
        "005.sql",
        "REVERSE Demo.exe",
        "REVERSE.exe",
        "LICENSE_DEJAVU",
    ):
        assert any(p.name == f for p in files.values()), f
    assert sum(p.suffix == ".svg" and "reverse/ui/assets/" in k for k, p in files.items()) == 33
    for key, p in files.items():
        assert not set(p.parts) & {
            "__pycache__",
            "pytest",
            "pip",
            "coverage",
            "ruff",
            ".venv",
            "experiments",
        }
        assert p.name != "direct_url.json" and p.suffix not in (
            ".db",
            ".sqlite",
            ".sqlite3",
            ".pyc",
        )
        if p.suffix in (".ini", ".json", ".txt", ".md", ".qss", ".py"):
            assert b"c:\\users\\" not in p.read_bytes().lower(), key
    exe = pefile.PE(str(root / "REVERSE.exe"))
    assert exe.FILE_HEADER.Machine == 0x8664 and exe.OPTIONAL_HEADER.Subsystem == 2
    assert {3, 14, 16}.issubset({r.id for r in exe.DIRECTORY_ENTRY_RESOURCE.entries})
    exe.close()
    out = dest / "REVERSE-1.0.0-Windows-x64-Portable.zip"
    extracted = dest / "Release check été 01"
    extracted.mkdir()
    with ZipFile(out, "x", ZIP_DEFLATED, compresslevel=6) as archive:
        for key, p in sorted(files.items()):
            archive.write(p, key)
    with ZipFile(out) as archive:
        assert archive.testzip() is None and sorted(archive.namelist()) == sorted(files)
        archive.extractall(extracted)
    for name, p in files.items():
        assert (extracted / name).read_bytes() == p.read_bytes(), name
    print(
        "Files, folder bytes, ZIP bytes",
        len(files),
        sum(p.stat().st_size for p in files.values()),
        out.stat().st_size,
    )


if __name__ == "__main__":
    portable(*(Path(s).resolve() for s in sys.argv[1:]))
