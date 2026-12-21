"""Windowed entry point. Never dispatch experiment subprocesses."""

import multiprocessing
import os
import sys
import time
from pathlib import Path


def main():
    multiprocessing.freeze_support()
    start = time.perf_counter()
    root = Path(os.environ["LOCALAPPDATA"]) / "REVERSE"
    validation = sys.argv[1:] == ["--validate-release"]
    demo = Path(sys.executable).stem.casefold() == "reverse demo" or "--demo" in sys.argv
    try:
        root.mkdir(parents=True, exist_ok=True)
        os.environ.setdefault("MPLCONFIGDIR", str(root / "plot-cache"))
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            "REVERSE.Scientific.Desktop"
        )
        from reverse.ui.app import Window, application
        from reverse.ui.theme import ASSETS

        for f in ("reverse.ico", "logo.svg", "../dark.qss", "../../storage/migrations/005.sql"):
            if not (ASSETS / f).is_file():
                raise FileNotFoundError(f)
        app = application()
        if validation:
            from acceptance import validate

            validate(app, demo, start)
            return 0
        w = Window(None, demo)
        w.show()
        return app.exec()
    except Exception as error:  # noqa: BLE001 - terminal GUI boundary, no sensitive exception text
        import traceback

        try:
            with (root / "startup.log").open("a", encoding="utf8") as stream:
                print(time.strftime("%Y-%m-%d %H:%M:%S"), type(error).__name__, file=stream)
                for frame in traceback.extract_tb(error.__traceback__):
                    print(Path(frame.filename).name, frame.lineno, frame.name, file=stream)
        except OSError:
            pass
        if not validation:
            import ctypes

            ctypes.windll.user32.MessageBoxW(
                0,
                "Cannot start REVERSE. Check the complete extracted folder and write access to %LOCALAPPDATA%\\REVERSE. See startup.log there if available.",
                "REVERSE",
                16,
            )
        return 1


if __name__ == "__main__":
    sys.exit(main())
