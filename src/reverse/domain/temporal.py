"""Closed occurrence intervals in seconds relative to local case zero."""

from itertools import combinations
from math import isfinite

KINDS = ("observed", "reported", "inferred", "unknown period")


def seconds(value: float | None) -> float | None:
    if value is None or value == "":
        return None
    n = float(value)
    if not isfinite(n):
        raise ValueError("Enter finite elapsed seconds")
    return n


def disjoint(a: dict, b: dict) -> bool:
    """Two known closed occurrence intervals fail to intersect."""
    return all(r.get(k) is not None for r in (a, b) for k in ("lo", "hi")) and (
        a["hi"] < b["lo"] or b["hi"] < a["lo"]
    )


def findings(events: list[dict]) -> list[str]:
    by_id = {e["id"]: e for e in events}
    out = []

    def flag(reason, *items):
        out.append(
            reason
            + " — "
            + " / ".join(
                f"{x['title']} [{x['source'] or 'source unknown'} · {', '.join(x['links']) or 'no evidence link'}]"
                for x in items
            )
        )

    groups = {}
    for e in events:
        if e["lo"] is None:
            flag("Missing occurrence time", e)
        if e["available"] is None:
            flag("Information availability unknown", e)
        if e["identity"] and e["lo"] is not None:
            groups.setdefault(e["identity"], []).append(e)
        if not e["precedes"]:
            continue
        b = by_id.get(e["precedes"])
        if not b or e["lo"] is None or b["lo"] is None:
            flag("Unsupported before claim · missing time or target", e, *([b] if b else []))
        elif e["lo"] >= b["hi"]:
            flag("Contradiction · first cannot occur strictly before second", e, b)
        elif e["hi"] >= b["lo"] or not e["links"] or not b["links"]:
            flag("Unsupported strict order · overlapping bounds or missing references", e, b)
    for group in groups.values():
        for a, b in combinations(group, 2):
            if disjoint(a, b):
                flag(
                    "Conflicting timestamps · non-overlapping constraints for " + a["identity"],
                    a,
                    b,
                )
    seen = set()
    for e in events:
        chain = {}
        while e and e["id"] not in seen:
            if e["id"] in chain:
                flag(
                    "Contradiction · cycle of strict before claims",
                    *list(chain.values())[list(chain).index(e["id"]) :],
                )
                break
            chain[e["id"]] = e
            e = by_id.get(e["precedes"])
        seen.update(chain)
    return out
