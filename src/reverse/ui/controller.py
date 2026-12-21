"""Queued operations: the SQLite connection lives exclusively in a worker thread."""

import csv
import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtCore import QObject, Signal, Slot

from reverse.application.investigations import Investigations
from reverse.application.workspace import change, snapshot


class Worker(QObject):
    previewed = Signal(object)
    completed = Signal(object, str, str)
    failed = Signal(str)
    store = None
    folder = None

    def __init__(self, path: Path | None, demo: bool):
        super().__init__()
        self.path = path
        self.demo = demo

    @Slot(str, str, float, float)
    def move_node(self, code, key, x, y):
        try:
            self.store.position(code, key, x, y)
        except (sqlite3.Error, ValueError, LookupError) as exc:
            self.move_failed.emit(str(exc))

    move_failed = Signal(str)

    @Slot(str, str, object)
    def perform(self, action, code, data):
        try:
            if self.store is None:
                if self.demo:
                    self.folder = TemporaryDirectory(prefix="reverse-demo-")
                    self.path = Path(self.folder.name) / "demo.sqlite3"
                self.store = Investigations(self.path)
                if self.demo:
                    from reverse.demo.workspace import populate

                    populate(self.store)
            from reverse.application.datasets import details, preview

            if action == "preview":
                self.previewed.emit(preview(**data))
                return
            target = change(self.store, action, code, data)
            rows = snapshot(self.store)
            if action in (
                "assess",
                "edit",
                "note",
                "save_entity",
                "relate",
                "review_relation",
                "save_event",
                "set_available",
                "inspect",
                "compare",
                "register",
                "review",
                "document_review",
                "verify",
                "reclassify",
                "reconstruct",
                "reproduce",
            ):
                row = next(r for r in rows if r["code"] == target)
                details(self.store, row, action, data)
            self.completed.emit(rows, target, str(self.store.path))
        except (
            AttributeError,
            csv.Error,
            sqlite3.Error,
            OSError,
            ValueError,
            LookupError,
            TypeError,
            ImportError,
            RuntimeError,
            ArithmeticError,
        ) as exc:
            self.failed.emit(str(exc))

    @Slot()
    def finish(self):
        try:
            if self.store:
                self.store.db.close()
            if self.folder:
                self.folder.cleanup()
        finally:
            self.thread().quit()
