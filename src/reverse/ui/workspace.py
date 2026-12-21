"""Seven-tab investigation workspace. All store calls go through the database worker."""

import itertools
from math import isfinite

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QFormLayout,
    QLineEdit,
    QMessageBox,
    QSplitter,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from . import theme as t
from .analysis import Comparison, context, history, stats
from .evidence import Evidence, ImportDialog
from .graph import Graph
from .intelligence import Reasoning, Thermal
from .pages import Overview, section
from .plots import Chart
from .reports import Reports
from .tables import button, combo, line
from .timeline import Timeline


def grid(start, end, step, limit):
    if (
        not all(map(isfinite, (start, end, step, limit)))
        or start < 0
        or end < start
        or min(step, limit) <= 0
        or (end - start) / step > 10000
    ):
        raise ValueError(
            "Check start, end, positive step and precision. Maximum 10,000 intervals."
        )
    times = [start + i * step for i in range(int((end - start) / step) + 1)]
    if times[-1] < end:
        times.append(end)
    times[-1] = end
    if any(x >= y for x, y in itertools.pairwise(times)):
        raise ValueError("Step below time resolution")
    return times


# Current-domain editors and immutable result renderers have separate dispatch.
EDITORS = {"aviation": "aviation_panel"}
RENDERERS = {"constant-velocity/wls-v3": (Chart, stats)}


class Workspace(Overview):
    row = None
    dialog = None
    run = None
    active = False
    pending_add = False

    def __init__(self, host):
        super().__init__()
        self.host = host
        self.drafts = {}
        self.tabs = QTabWidget()
        self.main.addWidget(self.tabs)
        self.tabs.addTab(self.scroll, "Overview")
        self.panels = []
        for name in (
            "Evidence",
            "Reconstruction",
            "Analysis",
            "History",
            "Timeline",
            "Evidence Graph",
            "Hypotheses",
            "Reports",
        ):
            w = QWidget()
            self.panels.append(QVBoxLayout(w))
            self.tabs.addTab(w, name)
        self.tabs.currentChanged.connect(self.load)

    def send(self, action, **data):
        self.host.send(action, self.row["code"], data)

    def load(self, index):
        if index and "samples" not in self.row:
            self.send("inspect")
        elif index == 6 and not self.panels[5].count():
            self.build_graph()

    def build_graph(self):
        self.graph = Graph(self)
        self.panels[5].addWidget(t.scroll(self.graph))

    def actions(self):
        add = button("Add evidence", self.add)
        add.setEnabled(self.active)
        latest = button("Open latest analysis", self.latest)
        latest.setEnabled(bool(self.row["history"]))
        return line(add, latest)

    def latest(self):
        if "runs" in self.row:
            self.choose(self.runs[-1])
        else:
            self.tabs.setCurrentIndex(3)

    def draft(self):
        return self.input.toPlainText() if self.active else ""

    def display(self, row, opening=False):
        same = not opening and self.row and row["id"] == self.row["id"]
        draft = self.draft() if same and self.host.action != "note" else ""
        if opening:
            row = {
                k: v
                for k, v in row.items()
                if k not in ("samples", "runs", "checks", "comparison")
            }
        self.row = row
        self.active = row["status"] == "open"
        if not same:
            self.tabs.setCurrentIndex(0)
            self.selected = set()
            self.available = set()
            self.run = None
            self.settings_values = None
            self.clock = 0.0
            self.policy = ("retrospective", "")
            self.pending_add = False
        super().display(row)
        if draft:
            self.input.setPlainText(draft)
        if "samples" in row:
            self.ev, self.samples, self.runs = row["evidence"], row["samples"], row["runs"]
            self.checks = (
                (
                    "   Integrity passed"
                    if all(row["checks"].values())
                    else "   Integrity FAILED"
                )
                if "checks" in row
                else ""
            )
            new = {
                e["id"]
                for e in self.ev
                if e["verified"] and e["review"] == "ready" and e["kind"] in ("csv", "json")
            }
            self.selected = (
                (self.selected | (new - self.available)) & new
                if row["domain"] == "aviation"
                else set()
            )
            self.available = new
            if self.runs:
                self.run = next(
                    (
                        r
                        for r in self.runs
                        if self.run
                        and r["id"] == self.run["id"]
                        and self.host.action not in ("reconstruct", "reproduce")
                    ),
                    self.runs[-1],
                )
            self.build()
            if self.host.action == "reproduce":
                self.tabs.setCurrentIndex(3)
            if self.pending_add:
                self.pending_add = False
                self.add()
            if "comparison" in row:
                Comparison(self, *self.comparing, row["comparison"]).exec()
        else:
            self.tabs.setCurrentIndex(0)
            self.clear()
        self.heading()

    def heading(self):
        r = self.row
        label = (
            self.run["id"][:8] + " · " + context(self.run, r["domain"])
            if self.run
            else "No run selected"
        )
        self.banner.setText(
            ("DEMO   /   " if self.host.demo else "")
            + r["code"]
            + "   "
            + r["title"]
            + "\n"
            + r["domain"].title()
            + "   /   "
            + r["status"]
            + "   /   "
            + label
        )

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.arrange()

    def arrange(self):
        if self.panels[1].count():
            split = self.panels[1].itemAt(0).widget().widget()
            if isinstance(split, QSplitter):
                compact = self.width() < 970
                desired = Qt.Vertical if compact else Qt.Horizontal
                if split.orientation() != desired:
                    split.setOrientation(desired)
                    split.setMinimumSize(470, 1270) if compact else split.setMinimumSize(
                        850, 420
                    )
                    split.setSizes([510, 420, 340] if compact else [266, 540, 285])

    def clear(self):
        if getattr(self, "timeline", None):
            self.timeline.pause()
            self.timeline = None
        for panel in self.panels:
            if panel.count():
                old = panel.takeAt(0).widget()
                # A detached layout item remains a visible child until the event loop runs.
                old.hide()
                old.deleteLater()

    def build(self):
        self.clear()
        self.heading()
        self.chart = None
        self.boxes = {}
        self.evidence = Evidence(self)
        self.panels[0].addWidget(t.scroll(self.evidence))
        analysis = QSplitter()
        self.diagnostic = None
        renderer = RENDERERS.get(self.run["settings"]["model"]) if self.run else None
        if renderer:
            chart, diagnostics = renderer
            self.diagnostic = chart(self.run, 4)
            analysis.addWidget(self.diagnostic)
            analysis.addWidget(diagnostics(self.run, True))
        else:
            analysis.addWidget(t.label("No compatible analysis available.", "muted", True))
        analysis.setSizes([500, 600])
        analysis.setMinimumSize(720, 395)
        config = self.config()
        self.timeline = Timeline(self)
        for layout, page in zip(
            self.panels[1:5], [config, analysis, history(self), self.timeline], strict=True
        ):
            layout.addWidget(t.scroll(page))
        if self.tabs.currentIndex() == 6:
            self.build_graph()
        self.reasoning = Reasoning(self)
        self.panels[6].addWidget(t.scroll(self.reasoning))
        self.reports = Reports(self)
        self.panels[7].addWidget(self.reports)
        self.arrange()

    def add(self, path=""):
        if "samples" not in self.row:
            self.pending_add = True
            self.tabs.setCurrentIndex(1)
            return
        self.tabs.setCurrentIndex(1)
        self.dialog = ImportDialog(self, path)
        if self.dialog.exec():
            self.send("register", **self.dialog.args)
        self.dialog.deleteLater()
        self.dialog = None

    def choose(self, run):
        self.run = run
        self.build()
        self.tabs.setCurrentIndex(3)

    def replay(self, r):
        if (
            QMessageBox.question(
                self,
                "Historical reproduction",
                context(r, self.row["domain"])
                + "\nReproduce the frozen model and inputs as a separate historical run?",
            )
            == QMessageBox.Yes
        ):
            self.send("reproduce", rid=r["id"])

    def compare(self, a, b):
        self.comparing = (a, b)
        self.send("compare", first=a["id"], second=b["id"])

    def config(self):
        if self.row["domain"] == "industrial":
            return Thermal(self)
        editor = EDITORS.get(self.row["domain"])
        if not editor:
            return t.label(
                "No specialized physical model for this domain. Frozen historical results remain available in History.",
                "muted",
                True,
            )
        return getattr(self, editor)()

    def aviation_panel(self):
        split = QSplitter()
        split.setMinimumSize(850, 420)
        left, v = t.box(False, 6, 8)
        left.setMinimumWidth(234)
        options = t.scroll(left)
        options.setMinimumWidth(246)
        split.addWidget(options)
        model = combo(["Constant velocity · WLS"])
        v.addWidget(model)
        section(v, "NEXT RUN   /   INPUTS")
        for e in self.ev:
            if e["id"] in self.available:
                check = QCheckBox(e["source"] + "  ·  " + e["id"][:6])
                check.setChecked(e["id"] in self.selected)
                check.toggled.connect(self.selection)
                self.boxes[e["id"]] = check
                v.addWidget(check)
        self.span = t.label("", "muted", True)
        v.addWidget(self.span)
        times = [r["t"] for r in self.samples if r["evidence_id"] in self.selected]
        self.fields = []
        form = QFormLayout()
        v.addLayout(form)
        for label, value in zip(
            ["Start (s)", "End (s)", "Step (s)", "95% limit (m)"],
            self.settings_values or [min(times, default=0), max(times, default=120), 1, 15],
            strict=True,
        ):
            field = QLineEdit(str(value))
            self.fields.append(field)
            form.addRow(label, field)
        self.mode = combo(["retrospective", "chronological"])
        self.mode.setCurrentText(self.policy[0])
        self.cutoff = QLineEdit(self.policy[1])
        self.cutoff.setPlaceholderText("Case seconds")
        form.addRow("Mode", self.mode)
        form.addRow("Cutoff (s)", self.cutoff)
        self.mode.currentIndexChanged.connect(self.selection)
        self.cutoff.textChanged.connect(self.selection)
        v.addWidget(
            t.label(
                "Retrospective uses all selected observations. Chronological requires both file receipt and measurement by cutoff. Unknown receipt is excluded.",
                "muted",
                True,
            )
        )
        self.execute = button("RUN RECONSTRUCTION", self.execute_run, True)
        v.addWidget(self.execute)
        v.addWidget(
            t.label(
                "Case-local ENU · m, s, m/s\nExact time, constant velocity and independent Gaussian errors with known σ. The last step may be shorter.",
                "muted",
                True,
            )
        )
        v.addStretch()
        self.selection()
        if (
            self.run
            and self.run["settings"].get("original_domain") == "aviation"
            and self.run["settings"]["model"] == "constant-velocity/wls-v3"
            and not self.run["replay_of"]
        ):
            used = set(
                self.run["settings"].get(
                    "selection", {r["evidence_id"] for r in self.run["inputs"]}
                )
            )
            excluded = [
                r
                for r in self.samples
                if r["evidence_id"] in self.available - used and not r["flag"]
            ]
            self.chart = Chart(
                self.run,
                excluded=[]
                if self.run["settings"].get("mode") == "chronological"
                else excluded,
            )
            self.chart.peer = self.diagnostic
            self.diagnostic.peer = self.chart
            split.addWidget(self.chart)
            split.addWidget(stats(self.run))
        else:
            split.addWidget(
                t.label(
                    "Run a new analysis. Historical reproductions and legacy results are available in Analysis.",
                    "muted",
                    True,
                )
            )
        split.setSizes([266, 540, 285])
        split.setChildrenCollapsible(False)
        return split

    def selection(self):
        self.selected = {k for k, c in self.boxes.items() if c.isChecked()}
        times = [r["t"] for r in self.samples if r["evidence_id"] in self.selected]
        self.span.setText(
            f"{len(times)} rows · {min(times):g} – {max(times):g} s\nPlots show the saved run."
            if times
            else "Select verified, approved evidence."
        )
        self.policy = (self.mode.currentText(), self.cutoff.text())
        self.cutoff.setEnabled(bool(self.mode.currentIndex()))
        if self.mode.currentIndex():
            try:
                limit = float(self.cutoff.text())
                arrivals = self.row["availability"]
                n = sum(
                    r["t"] <= limit
                    for r in self.samples
                    if r["evidence_id"] in self.selected
                    and r["evidence_id"] in arrivals
                    and arrivals[r["evidence_id"]] <= limit
                )
                self.span.setText(
                    f"{n} of {len(times)} rows by cutoff before deduplication. Plots show saved run."
                )
            except ValueError:
                self.span.setText("Enter cutoff in case seconds.")
        self.execute.setEnabled(bool(times and self.active))
        self.evidence.refresh()

    def execute_run(self):
        try:
            self.settings_values = [x.text() for x in self.fields]
            values = list(map(float, self.settings_values))
            self.send(
                "reconstruct",
                mode=self.mode.currentText(),
                cutoff=self.cutoff.text() if self.mode.currentIndex() else None,
                selection=sorted(self.selected),
                times=grid(*values),
                position_limit_m=values[-1],
            )
        except ValueError as exc:
            QMessageBox.warning(self, "Invalid configuration", str(exc))
