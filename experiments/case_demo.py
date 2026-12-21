"""Disposable synthetic investigation. No generator metadata enters the catalog."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from reverse.application.investigations import Investigations

from .baseline.synthetic import Config, generate


def run() -> None:
    with TemporaryDirectory() as directory:
        root = Path(directory)
        db = root / "demo.sqlite3"
        path = root / "measurements.json"
        rows, _ = generate(Config())
        path.write_text(json.dumps(rows))
        with Investigations(db) as store:
            code = store.create("Synthetic steady descent")
            original = store.register(code, path, "S1", kind="json")
            first = store.reconstruct(code, times=range(121))
        with Investigations(db) as store:
            saved = store.result(code, first)
            replay = store.reproduce(code, first)
            print(
                "Reopened",
                code,
                "exact replay",
                store.compare(code, first, replay)["identical"],
            )
            print("Estimated", saved["estimate"]["theta"])
            print(
                "Repeat import reused",
                original == store.register(code, path, "S1", kind="json"),
            )
            path.write_text(json.dumps(rows * 2))
            double = store.register(code, path, "S1", kind="json")
            dedup = store.result(code, store.reconstruct(code, [double]))
            print(
                "Duplicate rows removed",
                len(dedup["diagnostics"]["duplicates"]),
                "east SE (m)",
                dedup["estimate"]["se"][0],
            )
            path.write_text(json.dumps([[t + 3600, a, y, s] for t, a, y, s in rows]))
            late = store.register(code, path, "S1", kind="json")
            shifted = store.result(code, store.reconstruct(code, [late], times=[3660]))
            d = shifted["diagnostics"]
            print(
                "Shifted",
                shifted["status"],
                d["warnings"],
                "epoch half-widths (m)",
                d["epoch_half95_m"],
                "interpolation reliable",
                d["trajectory_valid"],
            )
            path.write_text(json.dumps(rows[::2]))
            subset = store.register(code, path, "S1", kind="json")
            other = store.reconstruct(code, [subset], times=range(121))
            print("Removed inputs", len(store.compare(code, first, other)["removed"]))
            print("History", [(r["id"], r["status"]) for r in store.history(code)])
            print("Integrity", all(store.integrity(code).values()))
