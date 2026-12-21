"""Metadata-only read model for desktop clients. Call from the connection owner."""

from .investigations import Investigations

DOMAINS = {
    "aviation": "Aviation",
    "criminal": "Criminal investigation",
    "industrial": "Industrial incidents",
    "road": "Road traffic accidents",
    "environmental": "Environmental incidents",
    "maritime": "Maritime incidents",
    "structural": "Structural failures",
    "custom": "Custom investigation",
}


def domain(value: str) -> str:
    for key, label in DOMAINS.items():
        if value.casefold() in (key, label.casefold()):
            return key
    return "custom"


def snapshot(store: Investigations) -> list:
    rows = store.search()
    for row in rows:
        cid = row["id"]
        row["domain"] = domain(row["category"])
        row["evidence"] = store.evidence(row["code"])
        counts = {
            x["evidence_id"]: x["n"]
            for x in store.many(
                "SELECT evidence_id,count(*) n FROM observations WHERE cid=? GROUP BY evidence_id",
                cid,
            )
        }
        for e in row["evidence"]:
            e["count"] = counts.get(e["id"], 0)
        row["history"] = store.history(row["code"])
        row["notes"] = store.many("SELECT at,body FROM notes WHERE cid=? ORDER BY id DESC", cid)
        row["activity"] = store.many(
            "SELECT at,event FROM audit WHERE cid=? ORDER BY id DESC LIMIT 12", cid
        )
    return rows


def change(store: Investigations, action: str, code: str, values: dict) -> str:
    if action == "create":
        return store.create(**values)
    if action == "edit":
        store.edit(code, **values)
    elif action == "note":
        store.note(code, values["body"])
    elif action in ("archive", "restore"):
        store.archive(code, restore=action == "restore")
    elif action in (
        "assess",
        "save_entity",
        "relate",
        "review_relation",
        "save_event",
        "set_available",
        "register",
        "review",
        "document_review",
        "reclassify",
        "reconstruct",
        "reproduce",
    ):
        getattr(store, action)(code, **values)
    elif action not in ("load", "inspect", "compare", "verify"):
        raise ValueError("Unknown action")
    return code
