"""Evaluation snapshots, case-scoped drafts and physical results."""

import json
from pathlib import Path

import pyqtgraph as pg
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFormLayout,
    QInputDialog,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QSplitter,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from . import theme as t
from .indicators import bars, plot, route
from .model_editor import Editor
from .tables import Table, button, combo, line


def pretty(data):
    return json.dumps(data, ensure_ascii=False, indent=2)


def note(text):
    p = QPlainTextEdit()
    p.setReadOnly(True)
    p.setPlainText(text)
    return p


def history(ws, kind):
    return [e for e in ws.row["evaluations"] if e["kind"] == kind]


def lines(data):
    return "\n\n".join("  ·  ".join(f"{k}   {v}" for k, v in r.items()) for r in data)


class Thermal(QWidget):
    def __init__(self, ws):
        super().__init__()
        self.ws = ws
        self.setMinimumSize(790, 560)
        v = QVBoxLayout(self)
        self.files = combo([])
        for e in ws.ev:
            if e["kind"] == "temperature" and e["verified"] and e["review"] == "ready":
                self.files.addItem(e["filename"], e["id"])
        self.files.setMinimumWidth(200)
        self.records = history(ws, "thermal")
        self.ambient = QLineEdit(
            str(self.records[0]["inputs"]["model"]["ambient"]) if self.records else ""
        )
        self.ambient.setPlaceholderText("Known ambient °C")
        load = button("Import °C CSV", self.load)
        load.setEnabled(ws.active)
        run = button("Fit thermal model", self.run, True)
        run.setEnabled(ws.active and self.files.count() > 0)
        v.addWidget(line(load, self.files, t.label("Ambient °C"), self.ambient, run))
        self.picker = combo(
            [
                f"#{r['seq']}  {r['created'][:19]}  ·  {r['result']['status']}"
                for r in self.records
            ]
        )
        replay = button(
            "Replay frozen fit",
            lambda: ws.send(
                "assess", kind="thermal", replay=self.records[self.picker.currentIndex()]["seq"]
            ),
        )
        replay.setEnabled(bool(self.records and ws.active))
        v.addWidget(line(t.label("Saved fit"), self.picker, replay))
        v.addWidget(
            t.label(
                "dT/dt = a − b(T − ambient)    ·    a = Q/C    ·    b = h/C    ·    τ = 1/b    ·    Single sensor, constant ambient, independent known Gaussian σ",
                "muted",
                True,
            )
        )
        split = QSplitter()
        plots, l = t.box()
        self.curve = pg.PlotWidget(background="#091523")
        self.residual = pg.PlotWidget(background="#091523")
        for p in (self.curve, self.residual):
            p.getViewBox().unregister()
            p.showGrid(x=True, y=True, alpha=0.2)
            p.setLabel("bottom", "Elapsed seconds")
        self.residual.setXLink(self.curve)
        self.curve.setLabel("left", "Temperature (°C)")
        self.residual.setLabel("left", "Residual (°C)")
        self.cards = t.label("", "code", True)
        v.addWidget(self.cards)
        self.legend = self.curve.addLegend(offset=(12, 10))
        l.addWidget(self.curve, 2)
        self.residual.setMinimumHeight(160)
        self.curve.setMinimumHeight(220)
        self.curve.setMaximumHeight(380)
        self.residual.setMaximumHeight(190)
        l.addWidget(self.residual, 1)
        split.addWidget(plots)
        self.info = note("")
        split.addWidget(self.info)
        split.setSizes([690, 320])
        v.addWidget(split)
        self.picker.currentIndexChanged.connect(self.draw)
        self.draw()

    def draw(self):
        if not self.records:
            self.info.setPlainText(
                "Import a temperature file with header t_s,temperature_C,sigma_C. Omit missing readings. Enter the known ambient temperature."
            )
            return
        item = self.records[self.picker.currentIndex()]
        data, r = item["inputs"], item["result"]
        x, y, _ = zip(*data["rows"], strict=True)
        self.curve.clear()
        self.residual.clear()
        self.legend.clear()
        self.curve.plot(
            list(x),
            list(y),
            pen=None,
            symbol="o",
            symbolPen=t.CYAN,
            symbolBrush=None,
            name="Observed",
        )
        if "curve" in r:
            import numpy as np

            time, mean, h = np.asarray(r["curve"]).T
            lo = self.curve.plot(time, mean - h, pen="#4889ff", name="Pointwise 95% CI")
            hi = self.curve.plot(time, mean + h, pen="#4889ff")
            self.curve.addItem(pg.FillBetweenItem(lo, hi, brush=(50, 128, 255, 75)))
            self.curve.plot(time, mean, pen=pg.mkPen("w", width=2), name="Estimate")
        if "residual_C" in r:
            self.residual.addLine(y=0, pen="#7790ac")
            self.residual.plot(
                list(x), r["residual_C"], pen=None, symbol="o", symbolBrush=t.CYAN
            )
        self.curve.autoRange()
        self.cards.setText(
            "      /      ".join(
                f"{k}   {v[0]:.5g}" for k, v in r.get("parameters", {}).items()
            )
        )
        msg = [
            r["status"].upper(),
            f"Frozen input · {data['source']}\nAmbient {data['model']['ambient']} °C",
            "Estimate  [local 95% CI]",
        ]
        msg.extend(
            f"{k}    {v:.5g}  [{a:.5g}, {b:.5g}]"
            for k, (v, a, b) in r.get("parameters", {}).items()
        )
        msg.extend(f"{k}    {v:.6g}" for k, v in r.items() if isinstance(v, (float, int)))
        self.info.setPlainText(
            "\n\n".join(msg)
            + "\n\nThe transient estimates effective rates. Heat input, cooling changes and sensor bias require baseline or independent measurements. Residuals are measured minus fitted."
        )

    def run(self):
        try:
            ambient = float(self.ambient.text())
        except ValueError:
            QMessageBox.warning(self, "Ambient", "Enter known ambient temperature in °C.")
            return
        self.ws.send(
            "assess",
            kind="thermal",
            model={"file": self.files.currentData(), "ambient": ambient},
        )

    def load(self):
        filename = QFileDialog.getOpenFileName(
            self, "t_s,temperature_C,sigma_C", "", "CSV (*.csv)"
        )[0]
        if not filename:
            return
        source, ok = QInputDialog.getText(
            self, "Temperature acquisition", "Sensor / source identifier"
        )
        if not ok:
            return
        basis, ok = QInputDialog.getText(
            self, "Provenance", "Origin and justification for independent acquisition"
        )
        if ok:
            self.ws.send(
                "register",
                path=Path(filename),
                source=source,
                kind="temperature",
                provenance=basis,
                independent=True,
            )


def blank():
    return {
        "mode": "qualitative",
        "hypotheses": [],
        "exclude": [],
        "exclusive_exhaustive": "",
        "prior_basis": "",
        "independence": "",
        "blocks": [],
        "candidates": [],
    }


class Reasoning(QWidget):
    def __init__(self, ws):
        super().__init__()
        self.setMinimumSize(780, 520)
        self.ws = ws
        self.items = history(ws, "hypotheses")
        self.key = ws.row["id"]
        self.drafts = ws.drafts
        v = QVBoxLayout(self)
        self.tabs = QTabWidget()
        self.picker = combo(
            [
                f"Snapshot {r['seq']}   ·   {r['created'][:19]}   ·   {r['inputs']['model'].get('mode', 'qualitative')}"
                for r in self.items
            ]
        )
        replay = button("Replay frozen inputs", self.replay)
        replay.setEnabled(bool(ws.active and self.items))
        v.addWidget(line(self.picker, replay))
        self.status = t.label("", "code", True)
        v.addWidget(self.status)
        v.addWidget(self.tabs)
        panel, l = t.box()
        self.table = Table("Alternative|Prior|Posterior|Uniform prior test|Compatibility")
        self.details = note("")
        self.table.setMaximumHeight(152)
        l.addWidget(self.table)
        self.compare_plot = plot()
        l.addWidget(self.compare_plot, 2)
        l.addWidget(self.details, 1)
        self.tabs.addTab(panel, "Compare")
        self.model = QPlainTextEdit()
        self.model.setReadOnly(not ws.active)
        self.model.setPlainText(
            self.drafts.get(
                self.key, pretty(self.items[0]["inputs"]["model"] if self.items else blank())
            )
        )
        self.model.textChanged.connect(self.remember)
        self.editor = Editor(self)
        self.tabs.addTab(self.editor, "Model editor")
        gap, l = t.box()
        self.uncertainty = t.label("", "code", True)
        self.ranking = Table("Candidate|Gain (bits)|Remaining (bits)|Gain / cost")
        self.gaps = note("")
        l.addWidget(self.uncertainty)
        self.ranking.setMaximumHeight(126)
        self.order = combo(["Rank by total gain", "Rank per cost"])
        self.order.currentIndexChanged.connect(self.draw)
        l.addWidget(self.order)
        self.gain_plot = plot()
        l.addWidget(self.gain_plot, 2)
        l.addWidget(self.ranking)
        l.addWidget(t.label("QUALITATIVE FOLLOW-UP   /   CASE RECORDS", "caption"))
        l.addWidget(self.gaps)
        self.tabs.addTab(gap, "Evidence Gaps")
        self.tabs.addTab(self.travel(), "Travel feasibility")
        self.picker.currentIndexChanged.connect(self.draw)
        self.draw()
        if not self.items:
            self.tabs.setCurrentIndex(1)
        if (
            ws.host.action == "assess"
            and ws.row["evaluations"]
            and ws.row["evaluations"][0]["kind"] == "travel"
        ):
            self.tabs.setCurrentIndex(3)

    def remember(self):
        self.drafts[self.key] = self.model.toPlainText()

    def replay(self):
        self.ws.send(
            "assess", kind="hypotheses", replay=self.items[self.picker.currentIndex()]["seq"]
        )

    def draw(self):
        self.gain_plot.hide()
        self.compare_plot.hide()
        self.gaps.setPlainText("\n\n".join(self.ws.row["recommendations"]))
        if not self.items:
            self.status.setText(
                "Create alternatives in Model editor. Evidence Gaps shows current case checks."
            )
            return
        item = self.items[self.picker.currentIndex()]
        r = item["result"]
        b = r.get("bayesian")
        self.status.setText(
            ("SYNTHETIC · " if self.ws.host.demo else "")
            + "Frozen evaluation · "
            + (
                "Posterior conditional on supplied assumptions. No proof of responsibility."
                if b
                else "Qualitative only. "
                + r.get("withheld", "No calibrated probabilities asserted.")
            )
        )
        rows = []
        for i, h in enumerate(r["alternatives"]):
            rows.append(
                [
                    h["title"],
                    *[
                        b[k][i] if b else "—"
                        for k in ("prior", "posterior", "uniform prior sensitivity")
                    ],
                    h["compatibility"],
                ]
            )
        self.table.fill(rows)
        notes = lines(r["alternatives"])
        if b:
            self.compare_plot.show()
            labels = [h["title"] for h in r["alternatives"]]
            bars(
                self.compare_plot,
                labels,
                [("#6689ce", b["prior"]), ("#00d6d9", b["posterior"])],
                "Blue · prior    /    Cyan · posterior probability",
            )
            notes = (
                "Changes · "
                + "   /   ".join(
                    f"{name} {(post - pre) * 100:+.2f} pp"
                    + (
                        " (tie)"
                        if sum(abs(post - z) < 1e-10 for z in b["posterior"]) > 1
                        else ""
                    )
                    for name, pre, post in zip(labels, b["prior"], b["posterior"], strict=True)
                )
                + "\nLog likelihoods add to log priors before normalization. "
                + str([c["log likelihood"] for c in b["contributions"]])
                + "\n"
                + notes
            )
        self.details.setPlainText(notes)
        self.details.setMinimumHeight(105)
        cost = self.order.currentIndex()
        metric = "bits_per_cost" if cost else "gain_bits"
        ranking = sorted(
            (c for c in r.get("rankings", []) if c[metric] is not None),
            key=lambda c: -c[metric],
        )
        if ranking:
            self.gain_plot.show()
            bars(
                self.gain_plot,
                [c["candidate"] for c in ranking],
                [("#00d6d9", [c[metric] for c in ranking])],
                "Expected bits per cost unit"
                if cost
                else "Expected reduction in uncertainty (bits)",
            )
        self.ranking.fill(
            [
                [
                    c[k] if c[k] is not None else "—"
                    for k in ("candidate", "gain_bits", "remaining_bits", "bits_per_cost")
                ]
                for c in ranking
            ]
        )
        self.uncertainty.setText(
            (
                f"Entropy {b['bits']:.5g} bits   ·   gain = entropy − expected posterior entropy"
                if b
                else "No quantitative ranking without a justified model."
            )
            + "   "
            + r.get("withheld", "")
        )

    def save(self):
        self.ws.send("assess", kind="hypotheses", model=self.model.toPlainText())

    def travel(self):
        page, l = t.box()
        f = QFormLayout()
        l.addLayout(f)
        items = history(self.ws, "travel")
        model = items[0]["inputs"]["model"] if items else {}
        controls = {}
        for k in ("first", "second"):
            c = combo([])
            for e in self.ws.row["events"]:
                c.addItem(e["title"] + " · " + e["id"][:6], e["id"])
            c.setCurrentIndex(max(0, c.findData(model.get(k))))
            controls[k] = c
            f.addRow(k.title(), c)
        for a, b in [
            ("from_location", "to_location"),
            ("distance_m", "max_speed_mps"),
            ("minimum_s", "maximum_s"),
            ("cutoff", "assumptions"),
        ]:
            for k in (a, b):
                controls[k] = QLineEdit(str(model.get(k) if model.get(k) is not None else ""))
                controls[k].setPlaceholderText(k.replace("_", " "))
            f.addRow(
                (a + " / " + b).replace("_", " ").capitalize(), line(controls[a], controls[b])
            )

        self.controls = controls
        self.route_plot = plot()
        self.route_label = t.label("", "code", True)

        def check(save=False):
            try:
                m = {
                    k: x.currentData()
                    if isinstance(x, QComboBox)
                    else x.text()
                    if k in ("assumptions", "from_location", "to_location")
                    else float(x.text())
                    if x.text()
                    else None
                    for k, x in controls.items()
                }
                if save:
                    self.ws.send("assess", kind="travel", model=m)
                else:
                    route(self.route_plot, self.route_label, self.ws.row, m)
            except (ValueError, OverflowError):
                self.route_plot.hide()
                self.route_label.setText("Check numeric limits and positive speed.")

        for w in controls.values():
            (w.currentIndexChanged if isinstance(w, QComboBox) else w.textChanged).connect(
                lambda *_: check()
            )
        check()
        l.addWidget(self.route_label)
        self.route_plot.setMaximumHeight(175)
        l.addWidget(self.route_plot)
        run = button("Check and save constraints", lambda: check(True), True)
        run.setEnabled(self.ws.active and len(self.ws.row["events"]) > 1)
        l.addWidget(run)
        l.addWidget(
            t.label(
                "Possible elapsed interval = [second earliest − first latest, second latest − first earliest]. A speed limit raises the minimum travel time to at least distance ÷ speed.",
                "muted",
                True,
            )
        )
        l.addWidget(
            note(
                "Conditional route test only. No identity or guilt inference. A camera gap proves no absence.\n\n"
                + "\n\n".join(pretty(r["result"]) + "\n" + pretty(r["inputs"]) for r in items)
            )
        )
        return page
