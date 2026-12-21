"""Case indicators shared by the dashboard and reports."""

from reverse.domain.temporal import findings


def summary(row: dict) -> dict:
    events = row["events"]
    files = row["evidence"]
    last = {i["kind"]: i for i in reversed(row["evaluations"])}
    r = last.get("hypotheses", {}).get("result", {})
    cases = r.get("alternatives", [])
    reviewed = sum(e.get("state") in ("Verified", "Reviewed") for e in files)
    warnings = sum(not e["verified"] for e in files)
    pending = sum(e.get("state") == "Pending" for e in files)
    checks = findings(events)
    conflicts = sum(c.startswith(("Conflicting timestamps", "Contradiction ·")) for c in checks)
    status = [f"Aviation · {row['runs'][-1]['status']}"] if row["runs"] else []
    for k in ("thermal", "travel"):
        if k in last:
            status.append(k.title() + " · " + last[k]["result"]["status"])
    missing = [str(h["missing"]) for h in cases if h["missing"]]
    ranking = r.get("rankings", [])
    return {
        "What do we know?": f"{len(files)} files · {reviewed} reviewed or ready · {pending} pending · {warnings} integrity warnings · {len(events)} timeline entries",
        "What can we reconstruct?": " / ".join(status)
        or "No saved reconstruction or travel test.",
        "What remains uncertain?": f"{conflicts} temporal conflicts · {len(row['recommendations'])} review prompts. "
        + " / ".join(dict.fromkeys(missing)),
        "Which explanations are consistent?": f"{len(cases)} alternatives. "
        + " / ".join(h["title"] + " — " + h["compatibility"] for h in cases),
        "What should we collect next?": ("Highest modeled gain · " + ranking[0]["candidate"])
        if ranking
        else next(iter(missing + row["recommendations"]), "No recommendation recorded."),
    }
