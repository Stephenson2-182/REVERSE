"""Single-writer investigation use cases. Only normalized numeric rows reach WLS."""

import json
import platform
from importlib.metadata import version
from math import isclose

from reverse import __version__
from reverse.application.worker import decode
from reverse.domain.contracts import Status
from reverse.science.motion import positions
from reverse.science.wls import analyze
from reverse.storage.catalog import encode, now, uid
from reverse.storage.evaluations import EvaluationStore


def _close(a, b) -> bool:
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        return len(a) == len(b) and all(_close(x, y) for x, y in zip(a, b, strict=True))
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(_close(a[k], b[k]) for k in a)
    if type(a) in (int, float) and type(b) in (int, float):
        return isclose(a, b, rel_tol=1e-10, abs_tol=1e-9)
    return a == b


class Investigations(EvaluationStore):
    def history(self, code: str) -> list[dict]:
        return self.many(
            "SELECT r.*,json_extract(c.settings,'$.original_domain') AS origin FROM runs r JOIN configs c ON r.cid=c.cid AND r.config=c.id WHERE r.cid=? ORDER BY started",
            self.open(code)["id"],
        )

    def result(self, code: str, rid: str) -> dict:
        cid = self.open(code)["id"]
        run = self.one(
            """SELECT r.*,c.settings,d.record FROM runs r
            JOIN configs c ON c.cid=r.cid AND c.id=r.config
            JOIN diagnostics d ON d.cid=r.cid AND d.rid=r.id WHERE r.cid=? AND r.id=?""",
            cid,
            rid,
        )
        run["settings"] = json.loads(run["settings"])
        run["diagnostics"] = json.loads(run.pop("record"))
        run["inputs"] = [
            json.loads(x["snapshot"])
            for x in self.many(
                "SELECT snapshot FROM inputs WHERE cid=? AND rid=? ORDER BY seq", cid, rid
            )
        ]
        if run["status"] == Status.SUCCESS:
            run["estimate"] = json.loads(
                self.one("SELECT parameters FROM estimates WHERE cid=? AND rid=?", cid, rid)[
                    "parameters"
                ]
            )
            run["path"] = [
                (x["t"], json.loads(x["position"]), json.loads(x["half95"]))
                for x in self.many(
                    "SELECT * FROM trajectory WHERE cid=? AND rid=? ORDER BY seq", cid, rid
                )
            ]
        return run

    def compare(self, code: str, first: str, second: str) -> dict:
        a, b = (self.result(code, r) for r in (first, second))
        for key in ("model", "frame", "units", "epoch", "original_domain"):
            if (key != "original_domain" and key not in a["settings"]) or a["settings"].get(
                key
            ) != b["settings"].get(key):
                raise ValueError(f"Incompatible historical settings — {key}")
        left, right = ({x["id"] for x in r["inputs"]} for r in (a, b))
        outputs = ("estimate", "path")
        numbers = (
            all(_close(a[k], b[k]) for k in outputs)
            if "estimate" in a and "estimate" in b
            else None
        )
        return {
            "numerical_equivalence": numbers,
            "input_equivalence": a["inputs"] == b["inputs"],
            "configuration_equivalence": a["settings"] == b["settings"],
            "diagnostic_metadata_equivalence": a["diagnostics"] == b["diagnostics"],
            "exact_record_equality": a == b,
            "added": sorted(right - left),
            "removed": sorted(left - right),
            "changed_settings": sorted(
                k
                for k in a["settings"].keys() | b["settings"].keys()
                if a["settings"].get(k) != b["settings"].get(k)
            ),
            "statuses": [a["status"], b["status"]],
            "parameter_delta": [
                y - x
                for x, y in zip(a["estimate"]["theta"], b["estimate"]["theta"], strict=True)
            ]
            if "estimate" in a and "estimate" in b
            else None,
            "identical": all(a.get(k) == b.get(k) for k in ("estimate", "diagnostics", "path")),
        }

    def reconstruct(
        self,
        code: str,
        selection: list[str] | None = None,
        *,
        times=None,
        position_limit_m=15.0,
        epoch="local case zero",
        mode="retrospective",
        cutoff=None,
    ) -> str:
        """Freeze selected evidence and times. Default grid is the union of measurement times."""
        with self.write():
            cid = self.active(code)
            if self.open(code)["category"].casefold() != "aviation":
                raise ValueError("No reconstruction model for this domain")
            from reverse.domain.temporal import seconds

            cutoff = seconds(cutoff)
            if mode not in ("chronological", "retrospective") or (mode == "chronological") != (
                cutoff is not None
            ):
                raise ValueError("Only chronological mode requires a cutoff in case seconds")
            evidence = self.evidence(code)
            requested = (
                sorted(set(selection))
                if selection is not None
                else sorted(e["id"] for e in evidence if e["review"] == "ready")
            )
            if set(requested) - {e["id"] for e in evidence}:
                raise LookupError("unknown evidence in case")
            availability = self.availability(code)
            if cutoff is not None:
                selection = [
                    eid
                    for eid in requested
                    if eid in availability and availability[eid] <= cutoff
                ]
            rows, duplicates = self.select_rows(cid, selection, cutoff)
            grid = sorted({r["t"] for r in rows}) if times is None else list(times)
            settings = {
                "mode": mode,
                "cutoff": cutoff,
                "requested_selection": requested,
                "availability_s": {eid: availability.get(eid) for eid in requested},
                "original_domain": "aviation",
                "selection": sorted(set(selection))
                if selection is not None
                else sorted(e["id"] for e in self.evidence(code) if e["review"] == "ready"),
                "model": "constant-velocity/wls-v3",
                "frame": "case-local ENU",
                "units": ["m", "s", "m/s"],
                "epoch": epoch,
                "times": grid,
                "position_limit_m": position_limit_m,
                "velocity_limit_mps": 1.0,
                "alpha": 0.01,
                "confidence": 0.95,
                "assumptions": [
                    "exact time",
                    "independent Gaussian",
                    "known sigma",
                    "constant velocity",
                ],
            }
            return self._execute(cid, rows, settings, duplicates, None)

    def reproduce(self, code: str, rid: str) -> str:
        with self.write():
            cid = self.active(code)
            old = self.result(code, rid)
            if old["settings"]["model"] != "constant-velocity/wls-v3":
                raise ValueError("unsupported model revision")
            return self._execute(
                cid, old["inputs"], old["settings"], old["diagnostics"]["duplicates"], rid
            )

    def _execute(
        self, cid: str, rows: list, settings: dict, duplicates: list, parent: str | None
    ) -> str:
        started = now()
        grid = settings["times"]
        batch = decode([[r["t"], r["axis"], r["value"], r["sigma"]] for r in rows])
        d = analyze(batch, grid, position_limit_m=settings["position_limit_m"])
        candidate = d.pop("candidate", None)
        d.update(
            duplicates=duplicates,
            python=platform.python_version(),
            numpy=version("numpy"),
            scipy=version("scipy"),
        )
        rid, config = uid(), uid()
        previous = self.db.execute(
            """SELECT settings FROM configs c JOIN runs r ON c.id=r.config AND c.cid=r.cid
            WHERE r.cid=? ORDER BY started DESC LIMIT 1""",
            (cid,),
        ).fetchone()
        frozen = encode(settings)
        if not previous or previous[0] != frozen:
            self.audit(cid, "configuration_changed", config=config)
        self.db.execute("INSERT INTO configs VALUES(?,?,?)", (cid, config, frozen))
        self.db.execute(
            "INSERT INTO runs VALUES(?,?,?,?,?,?,?,?)",
            (cid, rid, config, started, now(), __version__, d["status"], parent),
        )
        self.db.executemany(
            "INSERT INTO inputs VALUES(?,?,?,?,?)",
            [(cid, rid, i, r["id"], encode(r)) for i, r in enumerate(rows)],
        )
        self.db.execute("INSERT INTO diagnostics VALUES(?,?,?)", (cid, rid, encode(d)))
        if d["status"] == Status.SUCCESS:
            self.db.execute(
                "INSERT INTO estimates VALUES(?,?,?)", (cid, rid, encode(candidate))
            )
            path = positions(candidate["theta"], grid)
            self.db.executemany(
                "INSERT INTO trajectory VALUES(?,?,?,?,?,?)",
                [
                    (
                        cid,
                        rid,
                        i,
                        t,
                        encode(path[i].tolist()),
                        encode(d["position_half95_m"][i]),
                    )
                    for i, t in enumerate(grid)
                ],
            )
        self.audit(
            cid,
            "reconstruction",
            run=rid,
            status=d["status"],
            replay_of=parent,
            duplicates=len(duplicates),
        )
        return rid
