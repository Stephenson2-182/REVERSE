"""Deterministic case graph projections and structural checks. No I/O."""

from collections import defaultdict, deque
from itertools import combinations

from .temporal import disjoint

ENTITIES = ("Person", "Object", "Location", "Device", "Organization", "Analyst claim")
TYPES = ("Evidence", "Event", *ENTITIES, "Reconstruction")
KINDS = (
    "Supports",
    "Contradicts",
    "Observed by",
    "Reported by",
    "Located at",
    "Involves",
    "Precedes",
    "Derived from",
    "Associated with",
    "May explain",
)
REVIEWS = ("Pending", "Reviewed", "Disputed")


def project(evidence: list, events: list, runs: list, entities: list, relations: list) -> dict:
    nodes = {}
    edges = {}

    def node(r, kind, name, refs):
        nodes[r["id"]] = {"id": r["id"], "kind": kind, "name": name, "links": refs, "record": r}

    def link(a, b, k, reason, refs, at, origin="Explicit record"):
        edges[a, b, k] = {
            "src": a,
            "dst": b,
            "kind": k,
            "reason": reason,
            "links": sorted(set(refs)),
            "created": at,
            "origin": origin,
            "review": "Recorded",
        }

    for e in evidence:
        node(e, "Evidence", e["filename"], [e["id"]])
        if e["parent"]:
            link(
                e["id"],
                e["parent"],
                "Derived from",
                "Registered parent evidence",
                [e["id"], e["parent"]],
                e["imported"],
            )
    identities = defaultdict(list)
    for e in events:
        a = e["id"]
        node(e, "Event", e["title"], e["links"])
        for b in e["links"]:
            link(
                b, a, "Linked to", "Timeline evidence reference only", [b], e.get("revision_at")
            )
        if e["precedes"]:
            link(
                a,
                e["precedes"],
                "Precedes",
                "Explicit timeline ordering claim",
                e["links"],
                e.get("revision_at"),
            )
        if e["identity"]:
            identities[e["identity"]].append(e)
    for identity, group in identities.items():
        for x, y in combinations(sorted(group, key=lambda r: r["id"]), 2):
            a, b = x["id"], y["id"]
            refs = x["links"] + y["links"]
            at = max(filter(None, [x.get("revision_at"), y.get("revision_at")]), default=None)
            link(
                a, b, "Same event", "Shared identity key " + identity + " (symmetric)", refs, at
            )
            if disjoint(x, y):
                link(
                    a,
                    b,
                    "Contradicts",
                    f"Disjoint accounts for {identity} · {x['lo']}–{x['hi']} and {y['lo']}–{y['hi']} s (symmetric)",
                    refs,
                    at,
                    "Rule-derived",
                )
    for r in runs:
        refs = sorted({x["evidence_id"] for x in r["inputs"]})
        node(
            {k: r[k] for k in ("id", "status", "started", "version", "replay_of")},
            "Reconstruction",
            "Run " + r["id"][:7],
            refs,
        )
        for b in refs:
            link(r["id"], b, "Derived from", "Frozen run input", [b], r["started"])
    for e in entities:
        node(e, e["kind"], e["name"], e["links"])
        for b in e["links"]:
            link(
                b,
                e["id"],
                "Linked to",
                "Analyst attached reference",
                [b],
                e["created"],
                "Analyst",
            )
    for r in relations:
        key = r["src"], r["dst"], r["kind"]
        edge = dict(r, origin="Analyst")
        if key in edges:
            prior = edges[key]
            edge.update(
                reason=prior["reason"] + " • Analyst assertion: " + r["reason"],
                origin=prior["origin"] + " + Analyst",
                links=sorted(set(prior["links"] + r["links"])),
            )
        edges[key] = edge
    return {"nodes": nodes, "edges": edges}


def walk(start: str, edges: dict, directed=False) -> dict:
    adj = defaultdict(list)
    for key in sorted(edges):
        a, b, _ = key
        adj[a].append((b, key))
        if not directed or key[2] in ("Same event", "Contradicts"):
            adj[b].append((a, key))
    parent = {start: None}
    queue = deque([start])
    while queue:
        a = queue.popleft()
        for b, key in adj[a]:
            if b not in parent:
                parent[b] = (a, key)
                queue.append(b)
    return parent


def shortest(start: str, end: str, edges: dict, directed=False) -> list | None:
    parent = walk(start, edges, directed)
    if end not in parent:
        return None
    path = []
    while end != start:
        end, key = parent[end]
        path.append(key)
    return path[::-1]


def analyze_graph(nodes: dict, edges: dict) -> dict:
    findings = []

    def flag(kind, reason, ids, keys=()):
        findings.append((kind, reason, tuple(sorted(set(ids))), tuple(sorted(keys))))

    pending = set(nodes)
    components = []
    while pending:
        group = set(walk(min(pending), edges))
        pending -= group
        components.append(group)
        if len(group) == 1:
            flag("Isolated", "No recorded connections", group)
    if len(components) > 1:
        for group in components:
            if any(nodes[k]["kind"] == "Evidence" for k in group):
                flag("Disconnected", "Evidence in a separate component", group)
    strict = {k: e for k, e in edges.items() if k[2] == "Precedes"}
    derived = {k: e for k, e in edges.items() if k[2] == "Derived from"}
    cycles = set()
    refs = {}
    states = {
        a: n["record"].get("state", "Pending")
        for a, n in nodes.items()
        if n["kind"] == "Evidence"
    }
    for a, state in states.items():
        nodes[a]["state"] = state
        if state not in ("Verified", "Reviewed"):
            flag(state, "Evidence unavailable for confirmed support", [a])
    disputed = set()
    for key, e in edges.items():
        a, b, k = key
        files = set(e["links"]) | ({a, b} & states.keys())
        if k == "Supports":
            files.update(nodes[a]["links"])
        blocked = {
            states[x]
            for x in files
            if x in states and states[x] not in ("Verified", "Reviewed")
        }
        state = next(
            (x for x in ("Compromised", "Excluded", "Disputed", "Pending") if x in blocked),
            None,
        )
        e["state"] = state or e["review"]
        if state and state != "Pending":
            flag(state, "Affected link · evidence " + state.lower(), [a, b], [key])
        if e["review"] == "Disputed":
            flag("Disputed", "Analyst disputed the relationship", [a, b], [key])
            if k == "Supports":
                disputed.add(b)
        if e["review"] == "Pending":
            flag("Pending", e["reason"], [a, b], [key])
        if k == "Supports" and not files and e["review"] == "Reviewed":
            e["state"] = "No evidence reference"
        if k == "Supports" and e["review"] == "Reviewed" and files and not state:
            e["state"] = (
                "Reviewed documentary support"
                if any(states.get(x) == "Reviewed" for x in files)
                else "Verified support"
            )
            refs.setdefault(b, e["state"])
        if k == "Contradicts":
            opposite = (a, b, "Supports")
            if opposite in edges:
                flag("Conflict", "Opposing assertions require review", [a, b], [key, opposite])
            if e["origin"].startswith("Rule"):
                flag("Temporal conflict", e["reason"], [a, b], [key])
            else:
                flag("Dispute", "Asserted contradiction · " + e["reason"], [a, b], [key])
        if k == "Precedes":
            x, y = nodes[a]["record"], nodes[b]["record"]
            if x.get("lo") is not None and y.get("hi") is not None and x["lo"] >= y["hi"]:
                flag(
                    "Temporal conflict",
                    "Earliest first time is at or after latest second time",
                    [a, b],
                    [key],
                )
            back = shortest(b, a, strict, True)
            if back is not None:
                cycle = tuple(sorted([key, *back]))
                if cycle not in cycles:
                    cycles.add(cycle)
                    flag(
                        "Temporal conflict",
                        "Circular strict order",
                        [c[0] for c in cycle],
                        cycle,
                    )
    origins = defaultdict(set)
    for a, n in nodes.items():
        if n["kind"] == "Event":
            n["support"] = refs.get(a, "Unsupported")
            if a not in refs:
                msg = (
                    "Only disputed or unconfirmed support"
                    if a in disputed
                    else "No confirmed support. Neutral links alone do not establish support."
                )
                flag("Unsupported", msg, [a])
        if n["kind"] == "Event" and not n["links"] and a not in refs:
            flag(
                "Unreferenced",
                "Event has no supporting reference. This alone is not a contradiction.",
                [a],
            )
        if n["kind"] == "Evidence":
            origins[n["record"]["source"]].add(a)
        if n["kind"] == "Reconstruction":
            # A run consumes evidence, it is not a second acquisition of that evidence.
            refs_used = [k for k in derived if k[0] == a]
            if refs_used:
                flag(
                    "Dependency",
                    "Frozen run inputs",
                    [a, *[k[1] for k in refs_used]],
                    refs_used,
                )
            continue
        chain = walk(a, derived, True)
        if len(chain) > 1:
            keys = [v[1] for v in chain.values() if v]
            flag("Dependency", "Recorded derivation chain", chain, keys)
            for ancestor in set(chain) - {a}:
                if nodes[ancestor]["kind"] == "Evidence":
                    origins[nodes[ancestor]["record"]["source"]].add(a)
    for source, ids in sorted(origins.items()):
        if len(ids) > 1:
            flag(
                "Shared origin",
                source
                + " · common acquisition or dependency. Do not count as independent confirmation.",
                ids,
            )
    return {"components": len(components), "findings": findings}
