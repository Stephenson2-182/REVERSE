"""Byte-preserving evidence registration and scalar record lineage."""

from pathlib import Path

from .catalog import digest, now, timestamp, uid
from .normalization import SCIENTIFIC, check, records, seal
from .timeline import TimelineStore


class EvidenceStore(TimelineStore):
    def register(
        self,
        code: str,
        path: Path,
        source: str,
        *,
        kind="document",
        observed=None,
        description="",
        provenance="",
        parent=None,
        independent=False,
        expected_digest=None,
    ) -> str:
        """Source identifies original acquisition, not a file alias. Independent requires rationale."""
        if not source.strip() or (independent and not provenance.strip()):
            raise ValueError("supply origin and justify independence")
        raw = path.read_bytes()
        if kind == "temperature":
            from .evaluations import temperatures

            if self.open(code)["category"].casefold() != "industrial" or not provenance.strip():
                raise ValueError("Industrial case and provenance required")
            temperatures(raw)
        sha = digest(raw)
        if expected_digest is not None and expected_digest != sha:
            raise ValueError("File changed since preview. Preview again.")
        with self.write():
            cid = self.active(code)
            previous = self.many("SELECT * FROM evidence WHERE cid=? AND digest=?", cid, sha)
            for old in previous:
                if source == old["source"] or (not independent and not parent):
                    check(self.db, old)
                    if kind in SCIENTIFIC and kind != old["kind"]:
                        raise ValueError(
                            f"already registered as {old['kind']}. Use evidence reclassify {code} {old['id']} --kind {kind} --reason TEXT"
                        )
                    self.audit(
                        cid,
                        "duplicate_import",
                        original=old["id"],
                        filename=path.name,
                        source=source,
                    )
                    return old["id"]
            self.db.execute(
                "INSERT OR IGNORE INTO files VALUES(?,?,?,?)", (cid, sha, len(raw), raw)
            )
            if (
                self.one("SELECT content FROM files WHERE cid=? AND digest=?", cid, sha)[
                    "content"
                ]
                != raw
            ):
                raise ValueError("archived content mismatch")
            eid = uid()
            pending = bool(parent) or kind not in ("csv", "json", "temperature")
            if (
                not independent
                and self.db.execute(
                    "SELECT 1 FROM evidence WHERE cid=? AND review='ready' GROUP BY cid HAVING sum(source=?)=0",
                    (cid, source),
                ).fetchone()
            ):
                pending = True
            self.db.execute(
                "INSERT INTO evidence VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    cid,
                    eid,
                    sha,
                    kind,
                    path.name,
                    source,
                    now(),
                    timestamp(observed),
                    description,
                    provenance,
                    "pending" if pending else "ready",
                    parent,
                ),
            )
            self._parse(cid, eid, raw, kind, "import")
            self.audit(
                cid,
                "registered",
                evidence=eid,
                sha256=sha,
                independent=independent,
                pending=pending,
            )
            return eid

    def _parse(self, cid: str, eid: str, raw: bytes, kind: str, origin: str) -> None:
        for i, (sensor, m) in enumerate(records(raw, kind), 1):
            oid = uid()
            self.db.execute(
                "INSERT INTO observations VALUES(?,?,?,?,?,?)",
                (cid, oid, eid, i, sensor, m.t_s),
            )
            self.db.execute(
                "INSERT INTO measurements VALUES(?,?,?,?,?)",
                (cid, oid, m.axis, m.value_m, m.uncertainty.sigma_m),
            )
        seal(self.db, self.one("SELECT * FROM evidence WHERE cid=? AND id=?", cid, eid), origin)

    def reclassify(self, code: str, eid: str, kind: str, reason: str) -> str:
        """Explicitly interpret an opaque original once, retaining its prior manifest."""
        if kind not in SCIENTIFIC or not reason.strip():
            raise ValueError("select csv or json and provide a reason")
        with self.write():
            cid = self.active(code)
            old = self.one("SELECT * FROM evidence WHERE cid=? AND id=?", cid, eid)
            check(self.db, old)
            if old["kind"] in (*SCIENTIFIC, "temperature"):
                raise ValueError("already parsed. Cannot replace normalized records")
            raw = self.one(
                "SELECT content FROM files WHERE cid=? AND digest=?", cid, old["digest"]
            )["content"]
            other = self.db.execute(
                "SELECT 1 FROM evidence WHERE cid=? AND review='ready' AND source<>?",
                (cid, old["source"]),
            ).fetchone()
            state = (
                "excluded"
                if old["review"] == "excluded"
                else ("pending" if other or old["parent"] else "ready")
            )
            self.db.execute(
                "UPDATE evidence SET kind=?,review=? WHERE cid=? AND id=?",
                (kind, state, cid, eid),
            )
            self._parse(cid, eid, raw, kind, "reclassified")
            self.audit(
                cid,
                "reclassified",
                evidence=eid,
                original_kind=old["kind"],
                kind=kind,
                reason=reason,
                sha256=old["digest"],
                review=state,
            )
            return eid

    def evidence(self, code: str) -> list[dict]:
        return self.many(
            """SELECT e.*,f.size,'sqlite:files/'||e.cid||'/'||e.digest AS archive_location
        FROM evidence e JOIN files f USING(cid,digest) WHERE cid=? ORDER BY imported""",
            self.open(code)["id"],
        )

    def document_review(
        self,
        code: str,
        eid: str,
        status: str,
        reason: str,
        reliability: str,
        observations: str = "",
        limitations: str = "",
    ) -> None:
        """Append semantic decisions to case audit. Never grant solver eligibility."""
        if (
            status not in ("Pending", "Reviewed", "Disputed", "Excluded")
            or not reason.strip()
            or not reliability.strip()
        ):
            raise ValueError(
                "Provide a review decision, justification and reliability assessment"
            )
        with self.write():
            cid = self.active(code)
            e = self.one("SELECT * FROM evidence WHERE cid=? AND id=?", cid, eid)
            if e["kind"] in ("csv", "json", "temperature"):
                raise ValueError("Use numerical review")
            if status == "Reviewed":
                check(self.db, e)
            self.db.execute(
                "UPDATE evidence SET review=? WHERE cid=? AND id=?",
                ("excluded" if status == "Excluded" else "pending", cid, eid),
            )
            self.audit(
                cid,
                "document_review",
                evidence=eid,
                status=status,
                reason=reason,
                reliability=reliability,
                observations=observations,
                limitations=limitations,
            )

    def review(self, code: str, eid: str, reason: str, *, exclude=True) -> None:
        if not reason.strip():
            raise ValueError("review reason required")
        with self.write():
            cid = self.active(code)
            e = self.one("SELECT * FROM evidence WHERE cid=? AND id=?", cid, eid)
            if not exclude and (e["parent"] or e["kind"] not in ("csv", "json", "temperature")):
                raise ValueError("derived or opaque records cannot be independent inputs")
            self.db.execute(
                "UPDATE evidence SET review=? WHERE cid=? AND id=?",
                ("excluded" if exclude else "ready", cid, eid),
            )
            self.audit(
                cid,
                "excluded" if exclude else "independence_confirmed",
                evidence=eid,
                reason=reason,
            )

    def integrity(self, code: str) -> dict:
        with self.write():
            cid = self.open(code)["id"]
            checks = {
                r["digest"]: digest(r["content"]) == r["digest"]
                and len(r["content"]) == r["size"]
                for r in self.db.execute("SELECT * FROM files WHERE cid=?", (cid,))
            }
            failures = []
            for e in self.db.execute("SELECT * FROM evidence WHERE cid=?", (cid,)):
                try:
                    check(self.db, e)
                except (ValueError, TypeError, OverflowError) as exc:
                    checks[e["digest"]] = False
                    failures.append(str(exc))
            if self.db.execute("PRAGMA foreign_key_check").fetchone():
                checks["catalog_foreign_keys"] = False
            self.audit(cid, "integrity", checks=checks, failures=failures)
            return checks

    def select_rows(
        self, cid: str, selection: list[str] | None, cutoff=None
    ) -> tuple[list, list]:
        """Deduplicate original acquisition + sensor + exact time + axis before fitting."""
        chosen = set(selection) if selection is not None else None
        available = self.many("SELECT * FROM evidence WHERE cid=?", cid)
        if chosen is not None and chosen - {e["id"] for e in available}:
            raise LookupError("unknown evidence in case")
        for e in available:
            if chosen is not None and e["id"] not in chosen:
                continue
            if e["review"] != "ready":
                if chosen is not None or (
                    e["review"] == "pending" and e["kind"] in ("csv", "json")
                ):
                    raise ValueError("evidence excluded or dependence requires review")
                continue
            check(self.db, e)
        if self.db.execute(
            """SELECT 1 FROM measurements m LEFT JOIN observations o ON o.cid=m.cid AND o.id=m.oid WHERE m.cid=?1 AND o.id IS NULL
            UNION ALL SELECT 1 FROM observations o LEFT JOIN evidence e ON o.cid=e.cid AND o.evidence_id=e.id WHERE o.cid=?1 AND e.id IS NULL
            UNION ALL SELECT 1 FROM normalization n LEFT JOIN evidence e ON n.cid=e.cid AND n.eid=e.id WHERE n.cid=?1 AND e.id IS NULL""",
            (cid,),
        ).fetchone():
            raise ValueError("normalized integrity failure: orphan measurement or source")
        rows = self.many(
            """SELECT o.id,o.evidence_id,o.row_no,o.sensor,o.t,m.axis,m.value,m.sigma,e.source,e.digest
            FROM observations o JOIN measurements m ON o.cid=m.cid AND o.id=m.oid
            JOIN evidence e ON e.cid=o.cid AND e.id=o.evidence_id
            WHERE o.cid=? AND e.review='ready' ORDER BY e.imported,e.id,o.row_no""",
            cid,
        )
        seen = {}
        duplicates = []
        for r in rows:
            if chosen is not None and r["evidence_id"] not in chosen:
                continue
            if cutoff is not None and r["t"] > cutoff:
                continue
            key = (r["source"], r["sensor"], r["t"], r["axis"])
            prior = seen.get(key)
            if prior:
                if (prior["value"], prior["sigma"]) != (r["value"], r["sigma"]):
                    raise ValueError("conflicting original record requires review")
                duplicates.append([r["id"], prior["id"]])
            else:
                seen[key] = r
        return list(seen.values()), duplicates
