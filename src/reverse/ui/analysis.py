"""Published diagnostics and compatible run comparisons."""

from PySide6.QtWidgets import QDialog, QPlainTextEdit, QSplitter, QVBoxLayout

from . import theme as t
from .pages import section
from .plots import Chart
from .tables import Table, button, combo, line

NAMES = ["East₀", "North₀", "Up₀", "v East", "v North", "v Up"]


def context(run, domain):
    settings = run["settings"]
    origin = settings.get("original_domain")
    mode = (
        f"chronological through {settings['cutoff']:g} s"
        if settings.get("mode") == "chronological"
        else "retrospective"
    )
    return (
        (
            "Legacy · domain unknown"
            if not origin
            else ("Previous domain · " if origin != domain else "") + origin
        )
        + " · "
        + mode
        + (" · historical replay" if run["replay_of"] else "")
    )


def parameters(run):
    if "estimate" not in run:
        return []
    e = run["estimate"]
    return [
        [name, e["theta"][i], e["se"][i], *e["ci"][i], "m" if i < 3 else "m/s"]
        for i, name in enumerate(NAMES)
    ]


def stats(run, full=False):
    content, v = t.box(False, 10, 7)
    if not run:
        v.addWidget(t.label("No recorded analysis.", "muted"))
        return t.scroll(content)
    d, s = run["diagnostics"], run["settings"]
    v.addWidget(
        t.label(
            run["status"].replace("_", " ").upper(),
            "good" if "estimate" in run else "error",
            True,
        )
    )
    v.addWidget(t.label(d["message"], "", True))
    for warning in d.get("warnings", []):
        w = t.label(warning, "", True)
        w.setStyleSheet("color:#ffc467")
        v.addWidget(w)
    rows = parameters(run)
    if rows:
        section(v, "INITIAL STATE   /   95% CI")
        if full:
            table = Table("Parameter|Estimate|Std. error|95% low|95% high|Unit", rows)
            table.setMinimumHeight(235)
            v.addWidget(table)
        else:
            for name, y, se, lo, hi, unit in rows:
                v.addWidget(
                    t.label(
                        f"{name}    {y:.6g} {unit}\nSE {se:.4g}    [{lo:.6g}, {hi:.6g}]",
                        "",
                        True,
                    )
                )
    section(v, "MODEL DIAGNOSTICS")
    v.addWidget(
        t.label(
            f"{s['model']}\n{s['frame']} · {s['epoch']}\n" + ", ".join(s["assumptions"]),
            "muted",
            True,
        )
    )
    for label, key in [
        ("Observations", "n"),
        ("Rank", "rank"),
        ("Condition", "condition"),
        ("Degrees of freedom", "dof"),
        ("Chi-square", "chi2"),
        ("Fit p-value", "p"),
    ]:
        x = d.get(key)
        v.addWidget(t.label(label + "    " + ("—" if x is None else f"{x:.7g}"), "", True))
    v.addWidget(
        t.label(
            "Singular values    " + ", ".join(f"{x:.5g}" for x in d.get("singular", [])),
            "muted",
            True,
        )
    )
    section(v, "RELIABILITY")
    a = d.get("acceptance", {})
    for k in [
        "initial_epoch",
        "observed_timestamps",
        "requested_timestamps",
        "entire_interval",
    ]:
        v.addWidget(
            t.label(
                k.replace("_", " ").capitalize()
                + "    "
                + {None: "Unavailable", True: "Pass", False: "Fail"}[a.get(k)],
                "",
                True,
            )
        )
    v.addWidget(
        t.label(
            f"Interval (s)    {a.get('interval_s') or 'Unavailable'}\nPosition half-width limit {s['position_limit_m']} m · velocity {s['velocity_limit_mps']} m/s · α {s['alpha']}",
            "muted",
            True,
        )
    )
    more = button("Model mathematics", lambda: explain.setVisible(explain.isHidden()))
    v.addWidget(more)
    explain = t.label(
        "p(t) = p₀ + v₀ t\nEach local coordinate in metres evolves linearly from the position at zero seconds with constant velocity in m/s. Minimize Σᵢ [(yᵢ − p_axis(tᵢ))/σᵢ]². Smaller known measurement deviations give more weight. The p-value is the upper-tail probability of chi-square under these assumptions.\nResiduals are observed minus fitted positions. Standardized residuals divide by σᵢ√(1 − hᵢᵢ), omitting undefined values. Pointwise intervals describe fitted means. Acceleration, clock bias and correlated errors are outside the model.",
        "muted",
        True,
    )
    v.addWidget(explain)
    explain.hide()
    v.addStretch()
    return t.scroll(content)


def history(ws):
    page, v = t.box(False, 10)
    runs = ws.runs[::-1]
    if not runs:
        v.addWidget(t.label("No reconstruction history.", "muted"))
        return page

    def label(r):
        return r["id"][:8] + "  /  " + r["started"][11:19]

    table = Table(
        "Run|UTC|Model|Domain|Count|Sources|Status|Version",
        [
            [
                r["id"][:8],
                r["started"][:19],
                r["settings"]["model"],
                context(r, ws.row["domain"]),
                len(r["inputs"]),
                ", ".join(sorted({x["source"] for x in r["inputs"]})),
                r["status"],
                r["version"],
            ]
            for r in runs
        ],
    )
    v.addWidget(table)
    detail = t.label("", "muted", True)
    v.addWidget(detail)
    a, b = combo(map(label, runs)), combo(map(label, runs))
    for c in (a, b):
        c.setMinimumWidth(190)
    if len(runs) > 1:
        b.setCurrentIndex(1)

    def selected():
        return runs[max(0, table.currentIndex().row())]

    def update():
        r = selected()
        detail.setText(
            "Run   "
            + r["id"]
            + "   /   "
            + context(r, ws.row["domain"])
            + "\nEvidence   "
            + ", ".join(
                sorted(r["settings"].get("selection", {x["evidence_id"] for x in r["inputs"]}))
            )
        )
        a.setCurrentIndex(runs.index(r))

    table.selectionModel().currentRowChanged.connect(update)
    update()
    table.doubleClicked.connect(lambda: ws.choose(selected()))
    replay = button("Reproduce frozen inputs", lambda: ws.replay(selected()))
    replay.setEnabled(ws.active)
    v.addWidget(line(button("Open analysis", lambda: ws.choose(selected())), replay))
    section(v, "COMPARE TWO RUNS")
    v.addWidget(
        line(
            t.label("A"),
            a,
            t.label("B"),
            b,
            button(
                "Compare",
                lambda: ws.compare(runs[a.currentIndex()], runs[b.currentIndex()]),
                True,
            ),
        )
    )
    return page


class Comparison(QDialog):
    def __init__(self, parent, a, b, result):
        super().__init__(parent)
        self.setWindowTitle("Evidence impact  /  B minus A")
        size = self.screen().availableGeometry()
        self.resize(min(1320, size.width() - 30), min(720, size.height() - 60))
        v = QVBoxLayout(self)
        for prefix, r in zip("AB", [a, b], strict=True):
            v.addWidget(
                t.label(
                    f"{prefix}   /   {r['id'][:8]}    ·    {context(r, parent.row['domain'])}    ·    {r['status']}    ·    {len(r['inputs'])} observations",
                    "code",
                    True,
                )
            )
        split = QSplitter()
        left, l = t.box(False, 6)
        split.addWidget(left)
        if result["parameter_delta"] is not None:
            rows = []
            for x, y, delta in zip(
                parameters(a), parameters(b), result["parameter_delta"], strict=True
            ):
                rows.append(
                    [
                        x[0],
                        x[-1],
                        x[1],
                        y[1],
                        delta,
                        x[4] - x[3],
                        y[4] - y[3],
                        y[4] - y[3] - x[4] + x[3],
                    ]
                )
            l.addWidget(Table("Initial|Unit|A|B|Δ|Width A|Width B|Δ width", rows))
        else:
            l.addWidget(
                t.label(
                    "At least one rejected fit. Trajectory comparison unavailable.",
                    "error",
                    True,
                )
            )
        split.addWidget(Chart(a, 1, b))
        text = QPlainTextEdit()
        text.setReadOnly(True)
        lines = [
            f"{k.replace('_', ' ').capitalize()}    {x if x is not None else 'Unavailable'}"
            for k, x in result.items()
            if k.endswith("equivalence") or k == "exact_record_equality"
        ]
        for k in result["changed_settings"]:
            lines.append(f"{k}    {a['settings'].get(k)} → {b['settings'].get(k)}")
        for key, r in [("added", b), ("removed", a)]:
            ids = set(result[key])
            lines.append(f"{len(ids)} measurements {key}")
            lines.extend(
                f"{x['source']} row {x['row_no']}   {x['t']} s   {x['axis']} {x['value']} m   {x['id']}"
                for x in r["inputs"]
                if x["id"] in ids
            )
        text.setPlainText("\n".join(lines))
        l.addWidget(text)
        split.setSizes([620, 580])
        v.addWidget(split)
        v.addWidget(
            t.label(
                "Widths are marginal 95% intervals. Influence alone establishes neither reliability nor causality.",
                "muted",
                True,
            )
        )
