"""Audited, case-scoped event and availability operations."""

from reverse.domain.temporal import KINDS, seconds

from .catalog import Catalog, encode, now, uid


class TimelineStore(Catalog):
    def availability(self, code: str) -> dict:
        return {
            r["eid"]: r["available"]
            for r in self.many("SELECT * FROM availability WHERE cid=?", self.open(code)["id"])
        }

    def set_available(self, code: str, eid: str, available: float | None) -> None:
        value = seconds(available)
        with self.write():
            cid = self.active(code)
            self.one("SELECT id FROM evidence WHERE cid=? AND id=?", cid, eid)
            self.db.execute("DELETE FROM availability WHERE cid=? AND eid=?", (cid, eid))
            if value is not None:
                self.db.execute("INSERT INTO availability VALUES(?,?,?)", (cid, eid, value))
            self.audit(cid, "availability_changed", eid=eid, available=value)

    def events(self, code: str) -> list[dict]:
        cid = self.open(code)["id"]
        rows = self.many(
            "SELECT * FROM events WHERE cid=? ORDER BY lo IS NULL,lo,hi,title,id", cid
        )
        links = {e["id"]: [] for e in rows}
        for r in self.many("SELECT * FROM event_links WHERE cid=? ORDER BY eid", cid):
            links[r["event"]].append(r["eid"])
        for e in rows:
            e["links"] = links[e["id"]]
        return rows

    def revisions(self, code: str) -> list[dict]:
        return self.many(
            "SELECT * FROM event_revisions WHERE cid=? ORDER BY seq DESC", self.open(code)["id"]
        )

    def save_event(
        self,
        code: str,
        title: str,
        *,
        id=None,
        description="",
        category="",
        source="",
        kind="reported",
        lo=None,
        hi=None,
        available=None,
        identity="",
        precedes=None,
        links=(),
    ) -> str:
        lo, hi, available = map(seconds, (lo, hi, available))
        if hi is None:
            hi = lo
        if not title.strip() or kind not in KINDS:
            raise ValueError("Event title and valid kind required")
        if hi is not None and (lo is None or hi < lo):
            raise ValueError("Check occurrence bounds")
        if kind == "unknown period" and (lo is None or hi == lo):
            raise ValueError("A gap needs two distinct bounds")
        key = id or uid()
        if precedes == key:
            raise ValueError("An event cannot precede itself")
        with self.write():
            cid = self.active(code)
            previous = (
                next((r for r in self.events(code) if r["id"] == key), None) if id else None
            )
            if id and not previous:
                raise LookupError("Unknown event")
            links = sorted(set(links))
            self.db.execute(
                """INSERT INTO events VALUES(?,?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(cid,id) DO UPDATE SET title=excluded.title,description=excluded.description,
            category=excluded.category,source=excluded.source,kind=excluded.kind,lo=excluded.lo,
            hi=excluded.hi,available=excluded.available,identity=excluded.identity,precedes=excluded.precedes""",
                (
                    cid,
                    key,
                    title.strip(),
                    description,
                    category,
                    source,
                    kind,
                    lo,
                    hi,
                    available,
                    identity.strip(),
                    precedes,
                ),
            )
            self.db.execute("DELETE FROM event_links WHERE cid=? AND event=?", (cid, key))
            self.db.executemany(
                "INSERT INTO event_links VALUES(?,?,?)", [(cid, key, x) for x in set(links)]
            )
            current = next(r for r in self.events(code) if r["id"] == key)
            self.db.execute(
                "INSERT INTO event_revisions(cid,event,at,previous,current) VALUES(?,?,?,?,?)",
                (cid, key, now(), encode(previous) if previous else None, encode(current)),
            )
            self.audit(
                cid,
                "event_edited" if id else "event_created",
                record=key,
                links=list(links),
                lo=lo,
                hi=hi,
                available=available,
            )
        return key
