"""Frozen, audited evaluations independent of the original aviation run tables."""

import csv
import io
import json
from math import isfinite

from reverse import __version__
from reverse.domain.graph import walk
from reverse.domain.temporal import findings
from reverse.science.inference import evaluate, feasibility
from reverse.science.thermal import fit

from .catalog import encode, now
from .graph import GraphStore
from .normalization import check


def temperatures(raw: bytes) -> list:
    reader = csv.reader(io.StringIO(raw.decode("utf-8-sig")), strict=True)
    if next(reader, None) != ["t_s", "temperature_C", "sigma_C"]:
        raise ValueError("Expected t_s,temperature_C,sigma_C")
    rows = []
    times = set()
    for i, row in enumerate(reader, 2):
        t, y, s = map(float, row)
        if not all(map(isfinite, (t, y, s))) or t < 0 or y < -273.15 or s <= 0 or t in times:
            raise ValueError(f"Invalid time, temperature or σ at line {i}")
        rows.append([t, y, s])
        times.add(t)
    if not rows:
        raise ValueError("No temperatures")
    return sorted(rows)


def context(graph: dict, events: list) -> dict:
    nodes = graph["nodes"]
    names = {k: n["name"] for k, n in nodes.items()}
    derived = {k: e for k, e in graph["edges"].items() if k[2] == "Derived from"}
    origins = {}
    documents = []
    for key, n in nodes.items():
        if n["kind"] != "Evidence":
            continue
        lineage = [nodes[i] for i in walk(key, derived, True) if nodes[i]["kind"] == "Evidence"]
        if n["state"] == "Reviewed" and all(
            x["state"] in ("Reviewed", "Verified") for x in lineage
        ):
            documents.append(key)
        if all(x["state"] == "Verified" for x in lineage):
            origins[key] = sorted(
                {
                    s
                    for x in lineage
                    for s in (
                        "source " + x["record"]["source"],
                        "digest " + x["record"]["digest"],
                    )
                }
            )
    gaps = list(findings(events))
    deps = []
    for kind, reason, ids, _ in graph["findings"]:
        detail = kind + " · " + ", ".join(names[i] for i in ids) + " — " + reason
        if kind in ("Shared origin", "Dependency"):
            deps.append(detail)
        if kind != "Dependency":
            action = {
                "Unsupported": "Obtain a supporting reference",
                "Disconnected": "Check provenance",
                "Shared origin": "Seek an independent acquisition",
                "Pending": "Review the assertion or source",
                "Compromised": "Recover and verify original bytes",
                "Temporal conflict": "Verify timestamps independently",
            }.get(kind, "Investigate")
            gaps.append(action + " · " + detail)
    return {
        "documents": documents,
        "names": names,
        "origins": origins,
        "gaps": gaps,
        "dependencies": deps,
    }


def compute(kind: str, data: dict) -> dict:
    if kind == "hypotheses":
        return evaluate(data["model"], data["context"])
    if kind == "travel":
        return feasibility(data["first"], data["second"], data["model"])
    if kind == "thermal":
        return fit(data["rows"], data["model"]["ambient"])
    raise ValueError("Unknown evaluation")


class EvaluationStore(GraphStore):
    def evaluations(self, code: str) -> list:
        rows = self.many(
            "SELECT * FROM evaluations WHERE cid=? ORDER BY seq DESC", self.open(code)["id"]
        )
        for r in rows:
            for field in ("inputs", "result"):
                r[field] = json.loads(r[field])
        return rows

    def assess(self, code: str, kind: str, model=None, replay=None) -> int:
        with self.write():
            cid = self.active(code)
            record = self.open(code)
            if replay is not None:
                data = json.loads(
                    self.one(
                        "SELECT inputs FROM evaluations WHERE cid=? AND seq=? AND kind=?",
                        cid,
                        replay,
                        kind,
                    )["inputs"]
                )
            else:
                if isinstance(model, str):
                    model = json.loads(model)
                if not isinstance(model, dict):
                    raise ValueError("Expected a model object")
                data = {"model": model, "domain": record["category"]}
                if kind == "hypotheses":
                    data["context"] = context(self.graph(code), self.events(code))
                elif kind == "thermal":
                    if record["category"].casefold() != "industrial":
                        raise ValueError("Industrial cases only")
                    e = self.one(
                        "SELECT * FROM evidence WHERE cid=? AND id=?", cid, model["file"]
                    )
                    if e["kind"] != "temperature" or e["review"] != "ready" or e["parent"]:
                        raise ValueError("Select eligible temperature CSV")
                    check(self.db, e)
                    raw = self.one(
                        "SELECT content FROM files WHERE cid=? AND digest=?", cid, e["digest"]
                    )["content"]
                    data.update(
                        rows=temperatures(raw),
                        digest=e["digest"],
                        parser="thermal-csv-1",
                        source=e["source"],
                    )
                elif kind == "travel":
                    events = {e["id"]: e for e in self.events(code)}
                    if model["first"] == model["second"]:
                        raise ValueError("Select two different events")
                    data.update(first=events[model["first"]], second=events[model["second"]])
                    graph = self.graph(code)
                    availability = self.availability(code)
                    refs = set(data["first"]["links"] + data["second"]["links"])
                    data["references"] = {
                        k: [graph["nodes"][k]["state"], availability.get(k)] for k in refs
                    }
            result = compute(kind, data)
            if kind == "travel":
                cutoff = data["model"].get("cutoff")
                if any(
                    state in ("Excluded", "Compromised", "Disputed")
                    or (cutoff is not None and (at is None or at > cutoff))
                    for state, at in data["references"].values()
                ):
                    result.update(
                        status="Insufficient information",
                        reason="Linked file unavailable, excluded or compromised",
                    )
            data["replay_of"] = replay
            seq = self.db.execute(
                "INSERT INTO evaluations(cid,kind,created,version,inputs,result) VALUES(?,?,?,?,?,?)",
                (cid, kind, now(), __version__, encode(data), encode(result)),
            ).lastrowid
            self.audit(cid, "evaluation", kind=kind, seq=seq, replay=replay)
            return seq
