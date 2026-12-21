"""Standalone offline report. All record text is escaped."""

from html import escape

from reverse import __version__
from reverse.domain.temporal import findings
from reverse.storage.catalog import now

from .summary import summary


def report(row: dict, synthetic: bool, images: dict, blocks=None) -> str:
    if blocks is None:
        blocks = []
    parts = [
        """<!doctype html><html lang="en"><head><meta charset="utf-8"><title>REVERSE investigation report</title><style>
body{font:15px/1.55 'Segoe UI',sans-serif;color:#142f48;background:white;max-width:1040px;margin:auto;padding:28px;overflow-wrap:anywhere}
h1{color:#07536d}h2{border-bottom:2px solid #1495ac;padding-top:16px;color:#095374}h3{color:#21617b}
td,th{padding:6px 9px;border:1px solid #bfd6dc;text-align:left;vertical-align:top}th{background:#dfedf3}table{width:100%;border-collapse:collapse;font-size:13px}img{max-width:100%;height:auto}pre{white-space:pre-wrap;overflow-wrap:anywhere;font-size:12px}tr,img{break-inside:avoid}h2,h3{break-after:avoid}</style></head><body>"""
    ]

    def tag(name, text):
        if name not in ("th", "td"):
            blocks.append((name, str(text)))
        parts.append(f"<{name}>{escape(str(text))}</{name}>")

    def table(labels, rows):
        blocks.append(("th", labels))
        parts.append("<table><tr>")
        for x in labels:
            tag("th", x)
        parts.append("</tr>")
        for values in rows:
            values = [x if x is not None else "Unknown" for x in values]
            blocks.append(("td", values))
            parts.append("<tr>")
            for x in values:
                tag("td", x if x is not None else "Unknown")
            parts.append("</tr>")
        parts.append("</table>")

    def image(key):
        if key in images:
            blocks.append(("img", images[key]))
            parts.append(
                '<img width="780" alt="Scientific figure" src="data:image/png;base64,'
                + escape(images[key])
                + '">'
            )

    tag("h1", "REVERSE  /  " + row["code"] + "  ·  " + row["title"])
    tag(
        "h3",
        ("SYNTHETIC DEMONSTRATION   /   " if synthetic else "")
        + row["domain"]
        + "   ·   "
        + row["status"]
        + "   ·   v"
        + __version__,
    )
    tag("p", "Generated UTC " + now())
    tag("p", row["description"] or "No summary recorded.")
    tag(
        "p",
        f"Incident {row['incident_utc'] or 'unknown'} · {row['location'] or 'location unknown'}",
    )
    tag("h2", "Executive summary")
    tag(
        "p",
        "Objective · Compare available accounts, test constraints and identify unresolved evidence needs.",
    )
    for q, a in summary(row).items():
        tag("h3", q)
        tag("p", a)
    tag("h2", "Evidence and provenance")
    table(
        [
            "File",
            "Source / provenance",
            "Observed / available s",
            "Review / integrity",
        ],
        [
            (
                e["filename"],
                e["source"] + " · " + e["provenance"],
                str(e["observed"] or "unknown")
                + " / "
                + str(row["availability"].get(e["id"], "unknown")),
                e.get("state", e["review"])
                + " / "
                + ("verified" if e["verified"] else "COMPROMISED"),
            )
            for e in row["evidence"]
        ],
    )
    for e in row["evidence"]:
        for review in e.get("reviews", []):
            tag("p", e["filename"] + " · " + " / ".join(str(v) for v in review.values()))
    tag("h2", "Timeline · elapsed seconds")
    table(
        ["Account", "Classification", "Occurrence bounds", "Available", "Source and links"],
        [
            (
                e["title"] + " · " + e["description"],
                e["kind"],
                str([e["lo"], e["hi"]]),
                e["available"],
                e["source"],
            )
            for e in row["events"]
        ],
    )
    for msg in findings(row["events"]):
        tag("p", msg)
    tag("h2", "Evidence graph and assertions")
    image("graph")
    g = row["graph"]
    tag(
        "p",
        "Neutral links do not establish support. Dashed relationships are analyst assertions. Paths imply neither causation nor responsibility.",
    )
    table(
        ["From", "Relation", "To", "Origin / state", "Reason"],
        [
            (
                g["nodes"][a]["name"],
                k,
                g["nodes"][b]["name"],
                e["origin"] + " / " + e["review"] + " / " + e["state"],
                e["reason"],
            )
            for (a, b, k), e in g["edges"].items()
        ],
    )
    tag("h2", "Mathematical reconstructions")
    tag(
        "p",
        "Historical snapshots retain the inputs available when saved. Check current integrity above before relying on them. All estimates are conditional on assumptions. Confidence intervals are pointwise or marginal.",
    )
    if not row["runs"] and not any(e["kind"] == "thermal" for e in row["evaluations"]):
        tag("p", "No recorded physical reconstruction.")
    for r in reversed(row["runs"]):
        tag("h3", r["id"] + " · " + r["status"] + " · " + r["started"])
        d = r["diagnostics"]
        tag("p", d["message"] + " · " + " ".join(d.get("warnings", [])))
        tag(
            "p",
            "Constant velocity · weighted least squares with independent measurement uncertainties. "
            + " / ".join(
                f"{k} = {d[k]:.5g}"
                for k in ("n", "rank", "p", "chi2")
                if isinstance(d.get(k), (float, int))
            ),
        )
        if "estimate" in r:
            table(
                ["Parameter", "Estimate", "95% CI"],
                zip(
                    ["East m", "North m", "Up m", "vE m/s", "vN m/s", "vU m/s"],
                    [f"{v:.6g}" for v in r["estimate"]["theta"]],
                    [f"{a:.6g} to {b:.6g}" for a, b in r["estimate"]["ci"]],
                    strict=True,
                ),
            )
            image(r["id"])
        tag(
            "p",
            f"Version {r['version']} · {r['settings'].get('mode', 'retrospective')} · {len(r['inputs'])} inputs",
        )
    for kind, title in [
        ("thermal", "Industrial thermal analysis"),
        ("travel", "Conditional travel feasibility"),
        ("hypotheses", "Competing hypotheses and evidence gaps"),
    ]:
        items = [e for e in row["evaluations"] if e["kind"] == kind]
        if not items:
            continue
        tag("h2", title)
        if kind == "thermal":
            tag(
                "p",
                "dT/dt = a − b(T − ambient). Known independent Gaussian errors. Estimates with approximate local 95% bounds. Q, C and h cannot be separated. No unique shutdown cause follows.",
            )
        if kind == "hypotheses":
            tag(
                "p",
                "Analyst interpretations. Posterior probabilities depend on supplied priors and likelihoods. Information gain is expressed in bits. Neither establishes historical truth.",
            )
        for item in items:
            tag("h3", f"Snapshot {item['seq']} · {item['created']} · v{item['version']}")
            r = item["result"]
            if r.get("status") == "success":
                image(item["seq"])
            model = item["inputs"]["model"]
            if kind == "thermal":
                tag(
                    "p",
                    f"Ambient {model['ambient']} °C · {r['status']} · " + r.get("reason", ""),
                )
                if r.get("parameters"):
                    table(
                        ["Parameter", "Estimate", "Lower", "Upper"],
                        [[k, *[f"{x:.6g}" for x in v]] for k, v in r["parameters"].items()],
                    )
                tag(
                    "p",
                    " / ".join(
                        f"{k} = {v:.5g}" for k, v in r.items() if isinstance(v, (float, int))
                    ),
                )
            elif kind == "travel":
                tag("p", model["assumptions"])
                tag(
                    "p",
                    f"{model['from_location']} to {model['to_location']} · maximum {model.get('max_speed_mps')} m/s. "
                    + r["status"]
                    + " · "
                    + r["reason"],
                )
            else:
                b = r.get("bayesian")
                for i, h in enumerate(r["alternatives"]):
                    tag("h3", h["title"] + " · " + h["compatibility"])
                    tag(
                        "p",
                        h["description"]
                        + " "
                        + h["justification"]
                        + " Assumptions · "
                        + h["assumptions"],
                    )
                    for k in ("support", "against", "missing", "withheld"):
                        if h[k]:
                            tag(
                                "p",
                                k.title()
                                + " · "
                                + (", ".join(h[k]) if isinstance(h[k], list) else str(h[k])),
                            )
                if b:
                    tag("p", model["prior_basis"] + " · " + model["exclusive_exhaustive"])
                    table(
                        ["Alternative", "Prior", "Posterior", "Uniform prior"],
                        [
                            [
                                h["title"],
                                *[
                                    f"{b[k][i]:.3%}"
                                    for k in ("prior", "posterior", "uniform prior sensitivity")
                                ],
                            ]
                            for i, h in enumerate(r["alternatives"])
                        ],
                    )
                    tag(
                        "p",
                        f"Shannon entropy {b['bits']:.6f} bits. Gain measures expected entropy reduction.",
                    )
                    if r.get("rankings"):
                        table(
                            ["Candidate", "Gain (bits)", "Remaining", "Bits / cost"],
                            [
                                [
                                    c["candidate"],
                                    *[
                                        round(c[k], 6) if c[k] is not None else "—"
                                        for k in (
                                            "gain_bits",
                                            "remaining_bits",
                                            "bits_per_cost",
                                        )
                                    ],
                                ]
                                for c in r["rankings"]
                            ],
                        )
                if r.get("withheld"):
                    tag("p", r["withheld"])
    tag("h2", "Unresolved questions and recommendations")
    for msg in dict.fromkeys(row["recommendations"]):
        tag("p", msg)
    tag("h2", "Investigator conclusions and notes")
    if not row["notes"]:
        tag("p", "No investigator conclusion recorded.")
    for n in row["notes"]:
        tag("p", n["at"] + " · " + n["body"])
    tag("h2", "Technical appendix · reproducibility and limitations")
    for item in row["evaluations"]:
        m = item["inputs"]["model"]
        for block in m.get("blocks", []):
            tag(
                "p",
                block["basis"]
                + " · likelihoods in hypothesis order "
                + str(block["likelihood"]),
            )
        for c in m.get("candidates", []):
            tag(
                "p",
                c["name"]
                + " · "
                + c["basis"]
                + " · "
                + ", ".join(c["outcomes"])
                + " · "
                + str(c["conditional"]),
            )

    tag(
        "p",
        "Use the original local database and frozen run IDs for replay. Figures show the saved estimates. Reported claims are not verified observations. Unknown availability is excluded at chronological cutoffs. No operational forensic validation or protection against administrator rewrites.",
    )
    for e in row["evidence"]:
        tag("p", e["filename"] + " · " + e["id"] + " · SHA-256 " + e["digest"])
    return "".join(parts) + "</body></html>"
