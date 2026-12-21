"""Transactional graph edits and projections. Endpoints use case-local foreign keys."""

from math import isfinite

from reverse.domain.graph import ENTITIES, KINDS, REVIEWS, analyze_graph, project
from reverse.domain.temporal import seconds

from .catalog import now, uid
from .evidence import EvidenceStore
from .normalization import check


class GraphStore(EvidenceStore):
    def _refs(self, cid, table, owner, links):
        self.db.execute(f"DELETE FROM {table} WHERE cid=? AND owner=?", (cid, owner))
        self.db.executemany(
            f"INSERT INTO {table} VALUES(?,?,?)", [(cid, owner, e) for e in sorted(set(links))]
        )

    def save_entity(
        self,
        code: str,
        name: str,
        kind: str,
        *,
        id=None,
        description="",
        lo=None,
        hi=None,
        links=(),
    ) -> str:
        lo, hi = seconds(lo), seconds(hi)
        if hi is None:
            hi = lo
        if (
            not name.strip()
            or kind not in ENTITIES
            or (hi is not None and (lo is None or hi < lo))
        ):
            raise ValueError("Check entity name, type and time bounds")
        key = id or uid()
        with self.write():
            cid = self.active(code)
            if id:
                self.one("SELECT id FROM entities WHERE cid=? AND id=?", cid, id)
            self.db.execute(
                """INSERT INTO entities VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(cid,id)
             DO UPDATE SET kind=excluded.kind,name=excluded.name,description=excluded.description,lo=excluded.lo,hi=excluded.hi""",
                (cid, key, kind, name.strip(), description, lo, hi, now()),
            )
            self._refs(cid, "entity_refs", key, links)
            self.audit(
                cid,
                "entity_edited" if id else "entity_created",
                node=key,
                name=name,
                kind=kind,
                description=description,
                lo=lo,
                hi=hi,
                links=list(links),
            )
        return key

    def relate(self, code: str, src: str, dst: str, kind: str, reason: str, links=()) -> str:
        if src == dst or kind not in KINDS or not reason.strip():
            raise ValueError("Choose distinct endpoints, a relationship and a justification")
        key = uid()
        with self.write():
            cid = self.active(code)
            for node in (src, dst):
                self.one("SELECT id FROM graph_nodes WHERE cid=? AND id=?", cid, node)
            if self.db.execute(
                "SELECT 1 FROM relations WHERE cid=? AND src=? AND dst=? AND kind=?",
                (cid, src, dst, kind),
            ).fetchone():
                raise ValueError("Relationship already exists")
            self.db.execute(
                "INSERT INTO relations VALUES(?,?,?,?,?,?,?,?)",
                (cid, key, src, dst, kind, reason, now(), "Pending"),
            )
            self._refs(cid, "relation_refs", key, links)
            self.audit(
                cid,
                "relationship_created",
                edge=key,
                src=src,
                dst=dst,
                kind=kind,
                reason=reason,
                links=list(links),
            )
        return key

    def review_relation(self, code: str, id: str, review: str) -> None:
        if review not in REVIEWS:
            raise ValueError("Unknown review state")
        with self.write():
            cid = self.active(code)
            self.one("SELECT id FROM relations WHERE cid=? AND id=?", cid, id)
            self.db.execute(
                "UPDATE relations SET review=? WHERE cid=? AND id=?", (review, cid, id)
            )
            self.audit(cid, "relationship_review", edge=id, review=review)

    def position(self, code: str, id: str, x: float, y: float) -> None:
        if not all(map(isfinite, (x, y))):
            raise ValueError("Invalid position")
        with self.write():
            cid = self.active(code)
            self.db.execute(
                "INSERT OR REPLACE INTO graph_positions VALUES(?,?,?,?)", (cid, id, x, y)
            )
            self.audit(cid, "node_moved", node=id, x=x, y=y)

    def graph(self, code: str) -> dict:
        cid = self.open(code)["id"]

        def records(table, refs):
            rows = self.many(f"SELECT * FROM {table} WHERE cid=? ORDER BY created,id", cid)
            links = {r["id"]: [] for r in rows}
            for r in self.many(f"SELECT * FROM {refs} WHERE cid=? ORDER BY eid", cid):
                links[r["owner"]].append(r["eid"])
            for r in rows:
                r["links"] = links[r["id"]]
            return rows

        events = self.events(code)
        revisions = {r["event"]: r["at"] for r in reversed(self.revisions(code))}
        for event in events:
            event["revision_at"] = revisions.get(event["id"])
        runs = self.history(code)
        inputs = {r["id"]: [] for r in runs}
        for r in self.many(
            "SELECT DISTINCT rid,json_extract(snapshot,'$.evidence_id') AS evidence_id FROM inputs WHERE cid=?",
            cid,
        ):
            inputs[r["rid"]].append(r)
        for r in runs:
            r["inputs"] = inputs[r["id"]]
        evidence = self.evidence(code)
        import json

        reviews = {}
        for a in self.many(
            "SELECT at,detail FROM audit WHERE cid=? AND event='document_review' ORDER BY id",
            cid,
        ):
            d = json.loads(a["detail"])
            reviews.setdefault(d.pop("evidence"), []).append(dict(at=a["at"], **d))
        for e in evidence:
            e["reviews"] = reviews.get(e["id"], [])
            try:
                check(self.db, e)
                e["state"] = {
                    "ready": "Verified",
                    "pending": "Pending",
                    "excluded": "Excluded",
                }[e["review"]]
                if (
                    e["reviews"]
                    and e["state"] == "Pending"
                    and e["kind"] not in ("csv", "json", "temperature")
                ):
                    e["state"] = e["reviews"][-1]["status"]
            except (ValueError, TypeError, OverflowError):
                e["state"] = "Compromised"
        data = project(
            evidence,
            events,
            runs,
            records("entities", "entity_refs"),
            records("relations", "relation_refs"),
        )
        data["positions"] = {
            r["id"]: (r["x"], r["y"])
            for r in self.many("SELECT * FROM graph_positions WHERE cid=?", cid)
        }
        data.update(analyze_graph(data["nodes"], data["edges"]))
        return data
