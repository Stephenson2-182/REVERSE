"""Local CLI adapters. Investigation commands never import experiment truth."""

import argparse
from pathlib import Path

from reverse.storage.recovery import backup, verify

from .investigations import Investigations


def add_commands(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--db", type=Path, help="override local catalog file")
    commands = parser.add_subparsers(dest="command")
    for name in ("demo", "experiments", "monte-carlo", "case-demo"):
        commands.add_parser(name)
    commands.add_parser("gui").add_argument("--demo", action="store_true")
    cases = commands.add_parser("case").add_subparsers(dest="action", required=True)
    for name in ("create", "list", "show", "archive", "restore", "edit", "note"):
        sub = cases.add_parser(name)
        if name not in ("create", "list"):
            sub.add_argument("code")
        if name == "list":
            sub.add_argument("--search", default="")
        if name == "edit":
            sub.add_argument("--confirm-domain-change", action="store_true")
        if name in ("create", "edit"):
            for field in ("title", "description", "category", "incident-utc", "location"):
                sub.add_argument("--" + field, required=name == "create" and field == "title")
        if name == "note":
            sub.add_argument("body")
    evidence = commands.add_parser("evidence").add_subparsers(dest="action", required=True)
    for name in ("list", "add", "exclude", "approve", "reclassify"):
        sub = evidence.add_parser(name)
        sub.add_argument("code")
        if name == "add":
            sub.add_argument("path", type=Path)
            sub.add_argument("--source", required=True)
            sub.add_argument("--kind", default="document")
            sub.add_argument("--parent")
            sub.add_argument("--provenance", default="")
            sub.add_argument("--independent", action="store_true")
        if name == "reclassify":
            sub.add_argument("--kind", required=True, choices=["csv", "json"])
        if name in ("exclude", "approve", "reclassify"):
            sub.add_argument("eid")
            sub.add_argument("--reason", required=True)
    for name in (
        "history",
        "integrity",
        "reconstruct",
        "result",
        "reproduce",
        "compare",
        "audit",
        "notes",
    ):
        sub = commands.add_parser(name)
        sub.add_argument("code")
        if name == "reconstruct":
            sub.add_argument("--evidence", nargs="+")
            sub.add_argument(
                "--mode", choices=["retrospective", "chronological"], default="retrospective"
            )
            sub.add_argument("--cutoff", type=float)
            sub.add_argument("--times", nargs="+", type=float)
            sub.add_argument("--position-limit-m", type=float, default=15.0)
        if name in ("result", "reproduce", "compare"):
            sub.add_argument("rid")
        if name == "compare":
            sub.add_argument("second")
    commands.add_parser("backup").add_argument("--output", required=True, type=Path)
    restore = commands.add_parser("verify-backup")
    restore.add_argument("archive", type=Path)
    restore.add_argument("--restore-to", type=Path)


def execute(args: argparse.Namespace):
    cmd = args.command
    if cmd == "verify-backup":
        verify(args.archive, args.restore_to)
        return "verified"
    with Investigations(args.db) as store:
        code = getattr(args, "code", None)
        if cmd == "backup":
            backup(store, args.output)
            return "backup verified"
        if cmd == "case":
            if args.action == "list":
                return store.search(args.search)
            if args.action in ("create", "edit"):
                fields = {
                    k: v
                    for k, v in vars(args).items()
                    if k in ("title", "description", "category", "incident_utc", "location")
                    and v is not None
                }
                if args.action == "create":
                    code = store.create(**fields)
                else:
                    store.edit(code, confirm_domain_change=args.confirm_domain_change, **fields)
            if args.action in ("archive", "restore"):
                store.archive(code, restore=args.action == "restore")
            if args.action == "note":
                store.note(code, args.body)
            return store.open(code)
        if cmd == "evidence":
            if args.action == "add":
                return store.register(
                    code,
                    args.path,
                    args.source,
                    kind=args.kind,
                    parent=args.parent,
                    provenance=args.provenance,
                    independent=args.independent,
                )
            if args.action == "reclassify":
                return store.reclassify(code, args.eid, args.kind, args.reason)
            if args.action != "list":
                store.review(code, args.eid, args.reason, exclude=args.action == "exclude")
            return store.evidence(code)
        if cmd in ("audit", "notes"):
            return store.many(
                f"SELECT * FROM {cmd} WHERE cid=? ORDER BY id", store.open(code)["id"]
            )
        if cmd == "integrity":
            return store.integrity(code)
        if cmd == "history":
            return store.history(code)
        if cmd == "compare":
            return store.compare(code, args.rid, args.second)
        if cmd == "result":
            return store.result(code, args.rid)
        rid = (
            store.reproduce(code, args.rid)
            if cmd == "reproduce"
            else store.reconstruct(
                code,
                args.evidence,
                mode=args.mode,
                cutoff=args.cutoff,
                times=args.times,
                position_limit_m=args.position_limit_m,
            )
        )
        result = store.result(code, rid)
        d = result["diagnostics"]
        return {
            "id": rid,
            "status": result["status"],
            "message": d["message"],
            "mode": result["settings"].get("mode", "retrospective"),
            "cutoff": result["settings"].get("cutoff"),
            "original_domain": result["settings"].get("original_domain"),
            "model": result["settings"]["model"],
            "replay_of": result["replay_of"],
            "acceptance": d["acceptance"],
            "warnings": d.get("warnings", []),
            "inputs": len(result["inputs"]),
            "duplicates": len(d["duplicates"]),
        }
