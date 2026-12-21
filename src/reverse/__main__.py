"""Local installation information and smoke checks."""

import argparse
import json
import platform
import sqlite3
import struct
import sys
from importlib.metadata import PackageNotFoundError, version
from zipfile import BadZipFile

from reverse import __version__


def check() -> bool:
    """Check the active environment and load compiled numerical extensions."""
    checks = {
        "CPython 3.12": platform.python_implementation() == "CPython"
        and sys.version_info[:2] == (3, 12),
        "64-bit": struct.calcsize("P") == 8,
        "virtual environment": sys.prefix != sys.base_prefix,
    }
    try:
        import numpy as np
        from scipy import linalg

        checks["numerical libraries"] = bool(linalg.norm(np.array([3.0, 4.0])) == 5)
    except (ImportError, OSError, RuntimeError, ValueError) as error:
        print(error)
        checks["numerical libraries"] = False
    for label, passed in checks.items():
        print(f"{label}: {'OK' if passed else 'FAIL'}")
    return all(checks.values())


def main() -> int:
    """Display capabilities or return a nonzero code on failed checks."""
    parser = argparse.ArgumentParser(prog="reverse")
    parser.add_argument("--version", action="version", version=f"REVERSE {__version__}")
    parser.add_argument("--check", action="store_true")
    from reverse.application.commands import add_commands, execute

    add_commands(parser)
    args = parser.parse_args()
    if args.command == "gui":
        from reverse.ui.app import launch

        return launch(args.db, args.demo)
    if args.command == "case-demo":
        from experiments.case_demo import run

        run()
        return 0
    if args.command and args.command not in ("demo", "experiments", "monte-carlo"):
        try:
            output = execute(args)
            print(json.dumps(output, indent=2))
            return int(args.command == "integrity" and not all(output.values()))
        except (
            ValueError,
            TypeError,
            LookupError,
            OSError,
            sqlite3.Error,
            BadZipFile,
        ) as error:
            print(str(error), file=sys.stderr)
            return 1
    if args.command:
        from experiments.baseline.run import run

        run(args.command)
        return 0
    print(f"REVERSE {__version__} | Final | Python {platform.python_version()}")
    for name in ("numpy", "scipy"):
        try:
            print(name, version(name))
        except PackageNotFoundError:
            print(name, "missing")
            return 1
    print(
        "Available: Phase 1 contracts, seeded generators and constant-velocity WLS, SQLite investigations"
    )
    print("Desktop: reverse gui | Advanced dynamics: unavailable")
    return int(args.check and not check())


if __name__ == "__main__":
    raise SystemExit(main())
