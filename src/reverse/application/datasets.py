"""Read models for one case and preview of candidate evidence."""

from reverse.storage.catalog import digest, timestamp
from reverse.storage.normalization import check, records


def classify(rows):
    seen = {}
    for r in rows:
        key = tuple(r[k] for k in ("source", "sensor", "t", "axis"))
        value = r["value"], r["sigma"]
        r["flag"] = ("duplicate" if seen[key] == value else "conflict") if key in seen else ""
        seen.setdefault(key, value)


def preview(path, source, kind, observed=None, existing=(), **_):
    if not source.strip():
        raise ValueError("Enter the acquisition identifier")
    timestamp(observed)
    raw = path.read_bytes()
    rows = [
        {
            "sensor": s,
            "t": m.t_s,
            "axis": m.axis.value,
            "value": m.value_m,
            "sigma": m.uncertainty.sigma_m,
            "source": source,
            "row_no": i,
        }
        for i, (s, m) in enumerate(records(raw, kind), 1)
    ]
    if kind in ("csv", "json") and not rows:
        raise ValueError("Empty dataset")
    classify([*(r.copy() for r in existing if r["source"] == source), *rows])
    return rows, digest(raw)


def details(store, row, action, data):
    code = row["code"]
    row["evaluations"] = store.evaluations(code)
    row["graph"] = store.graph(code)
    row["revisions"] = store.revisions(code)
    row["events"] = store.events(code)
    from reverse.storage.evaluations import context

    row["recommendations"] = context(row["graph"], row["events"])["gaps"]
    row["availability"] = store.availability(code)
    if action == "verify":
        row["checks"] = store.integrity(code)
    for e in row["evidence"]:
        n = row["graph"]["nodes"][e["id"]]
        e.update(state=n["state"], reviews=n["record"]["reviews"])
        try:
            check(store.db, e)
            e["verified"] = True
        except (ValueError, TypeError, OverflowError):
            e["verified"] = False
    rows = store.many(
        """SELECT o.*,m.axis,m.value,m.sigma,e.source FROM observations o
        JOIN measurements m ON m.cid=o.cid AND m.oid=o.id JOIN evidence e ON e.id=o.evidence_id AND e.cid=o.cid
        WHERE o.cid=? ORDER BY e.imported,o.row_no""",
        row["id"],
    )
    classify(rows)
    row["samples"] = rows
    row["runs"] = [store.result(code, r["id"]) for r in row["history"]]
    if action == "compare":
        row["comparison"] = store.compare(code, **data)
