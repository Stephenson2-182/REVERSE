"""Evidence staging and observation lineage."""

import itertools
from math import isfinite
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QFormLayout,
    QInputDialog,
    QLineEdit,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from . import theme as t
from .tables import Table, button, combo, line

HEAD = "Elapsed (s)|Sensor|Axis|Position (m)|σ (m)|Source|Row|Check"


def cells(r):
    return [r[k] for k in ("t", "sensor", "axis", "value", "sigma", "source", "row_no", "flag")]


class ImportDialog(QDialog):
    def __init__(self, ws, path=""):
        super().__init__(ws)
        self.ws = ws
        self.setWindowTitle("Register evidence")
        self.resize(790, min(570, self.screen().availableGeometry().height() - 65))
        v = QVBoxLayout(self)
        v.addWidget(t.label("Import evidence", "heading"))
        f = QFormLayout()
        v.addLayout(f)
        self.path = QLineEdit(str(path))
        self.kind = combo(["document", "csv", "json", "text"])
        self.source = QLineEdit()
        self.description = QLineEdit()
        self.provenance = QLineEdit()
        self.observed = QLineEdit()
        self.observed.setPlaceholderText("Optional ISO 8601 with UTC offset")
        f.addRow("Original file", line(self.path, button("Browse", self.browse)))
        f.addRow("Format", self.kind)
        for name in ("source", "description", "provenance", "observed"):
            x = getattr(self, name)
            f.addRow("Acquisition ID" if name == "source" else name.title(), x)
            x.textChanged.connect(self.invalidate)
        self.table = Table(HEAD)
        self.message = t.label(
            "Preview required. Documents and text are archived without parsing.", "muted", True
        )
        self.confirm = button("Register evidence", self.accept, True)
        self.confirm.setEnabled(False)
        v.addWidget(self.message)
        v.addWidget(self.table)
        v.addWidget(
            line(button("Cancel", self.reject), button("Preview", self.preview), self.confirm)
        )
        self.path.textChanged.connect(self.detect)
        self.kind.currentIndexChanged.connect(self.invalidate)
        self.detect()

    def invalidate(self):
        self.confirm.setEnabled(False)
        self.table.fill([])
        self.message.setText("Preview required before registration.")

    def detect(self):
        ext = Path(self.path.text()).suffix.lower()[1:]
        self.kind.setCurrentText(ext if ext in ("csv", "json") else "document")
        self.invalidate()

    def browse(self):
        path = QFileDialog.getOpenFileName(self, "Select evidence")[0]
        if path:
            self.path.setText(path)

    def preview(self):
        self.args = {
            "path": Path(self.path.text()),
            "kind": self.kind.currentText(),
            "source": self.source.text().strip(),
            "observed": self.observed.text().strip() or None,
            "description": self.description.text(),
            "provenance": self.provenance.text(),
        }
        self.message.setText("Reading evidence…")
        self.confirm.setEnabled(False)
        self.setEnabled(False)
        self.ws.host.send(
            "preview", self.ws.row["code"], dict(self.args, existing=self.ws.samples)
        )

    def ready(self, result):
        self.setEnabled(True)
        rows, sha = result
        self.args["expected_digest"] = sha
        self.table.fill([cells(r) for r in rows[:200]])
        dup = sum(r["flag"] == "duplicate" for r in rows)
        conflicts = sum(r["flag"] == "conflict" for r in rows)
        match = next((e for e in self.ws.ev if e["digest"] == sha), None)
        self.message.setText(
            "Already registered — " + match["filename"] + ". Use Reclassify if needed."
            if match
            else f"{len(rows)} records · first 200 shown · {dup} duplicates · {conflicts} conflicts"
            if rows
            else "Archive only · no scientific interpretation"
        )
        self.confirm.setEnabled(not conflicts and not match)


class Evidence(QWidget):
    def __init__(self, ws):
        super().__init__()
        self.ws = ws
        self.setAcceptDrops(True)
        v = QVBoxLayout(self)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search")
        self.setMinimumHeight(380)
        self.kind = combo(["All types", *sorted({e["kind"] for e in ws.ev})])
        self.review = combo(
            [
                "All reviews",
                "Pending",
                "Verified",
                "Excluded",
                "Reviewed",
                "Disputed",
                "Compromised",
            ]
        )
        self.kind.setMinimumWidth(125)
        self.review.setMinimumWidth(135)
        self.add = button("Import evidence", ws.add, True)
        self.add.setEnabled(ws.active)
        v.addWidget(
            line(
                self.search,
                self.kind,
                self.review,
                self.add,
                button("Verify integrity", lambda: ws.send("verify")),
            )
        )
        self.info = t.label("", "muted", True)
        v.addWidget(self.info)
        self.table = Table("ID|File|Type|Source|Imported UTC|Count|Integrity|Review|Next run")
        self.detail = t.label("", "", True)
        self.detail.setTextInteractionFlags(Qt.TextSelectableByMouse)
        split = QSplitter(Qt.Vertical)
        split.addWidget(self.table)
        split.addWidget(t.scroll(self.detail))
        split.setSizes([280, 155])
        v.addWidget(split)
        self.toggle = button("Toggle selection", self.flip)
        self.approve = button("Review provenance", self.decide)
        self.parse = button("Reclassify", self.reclass)
        v.addWidget(
            line(button("Measurements", self.explore), self.toggle, self.approve, self.parse)
        )
        self.table.selectionModel().currentRowChanged.connect(self.inspect)
        self.search.textChanged.connect(self.refresh)
        for c in (self.kind, self.review):
            c.currentIndexChanged.connect(self.refresh)
        self.refresh()

    def dragEnterEvent(self, event):
        if (
            self.ws.active
            and event.mimeData().hasUrls()
            and len(event.mimeData().urls()) == 1
            and event.mimeData().urls()[0].isLocalFile()
        ):
            event.acceptProposedAction()

    def dropEvent(self, event):
        path = event.mimeData().urls()[0].toLocalFile()
        event.acceptProposedAction()
        QTimer.singleShot(0, lambda: self.ws.add(path))

    def refresh(self):
        self.filtered = [
            e
            for e in self.ws.ev
            if self.search.text().casefold() in " ".join(str(x) for x in e.values()).casefold()
            and all(
                not c.currentIndex() or c.currentText() == e[k]
                for c, k in [(self.kind, "kind"), (self.review, "state")]
            )
        ]
        self.table.fill(
            [
                [
                    e["id"][:8],
                    e["filename"],
                    e["kind"],
                    e["source"],
                    e["imported"][:19],
                    e["count"],
                    "verified" if e["verified"] else "failed",
                    e["state"],
                    "Yes" if e["id"] in self.ws.selected else "No",
                ]
                for e in self.filtered
            ]
        )
        self.info.setText(
            (
                f"{len(self.filtered)} files   /   Drop a local file to import. Selection applies to the next run only."
                if self.filtered
                else "No matching evidence. Import a file or adjust filters."
            )
            + self.ws.checks
        )
        self.inspect()

    def inspect(self, *_):
        i = self.table.currentIndex().row()
        e = self.item = self.filtered[i] if 0 <= i < len(self.filtered) else None
        self.toggle.setEnabled(bool(e and e["id"] in self.ws.boxes and self.ws.active))
        self.approve.setEnabled(bool(e and self.ws.active))
        self.parse.setEnabled(bool(e and self.ws.active and e["kind"] not in ("csv", "json")))
        if not e:
            self.detail.clear()
            return
        flags = [r["flag"] for r in self.ws.samples if r["evidence_id"] == e["id"]]
        self.detail.setText(
            f"{e['filename']}    /    {e['id']}    /    {e['size']} bytes\n{e['description'] or 'No description'}\nProvenance    {e['provenance'] or 'Unknown'}    ·    Observed    {e['observed'] or 'Unknown'}\nSHA-256    {e['digest']}\n{flags.count('duplicate')} duplicate rows   ·   {flags.count('conflict')} conflicts   ·   {sum(a['digest'] == e['digest'] for a in self.ws.ev) - 1} other identical files"
        )

    def flip(self):
        eid = self.item["id"]
        self.ws.boxes[eid].toggle()
        self.table.selectRow(next(i for i, e in enumerate(self.filtered) if e["id"] == eid))

    def review_form(self):
        e = self.item
        dlg = QDialog(self)
        dlg.setWindowTitle("Document review · " + e["filename"])
        dlg.resize(600, 420)
        v = QVBoxLayout(dlg)
        v.addWidget(
            t.label(
                e["source"]
                + "   /   "
                + e["state"]
                + "   /   "
                + ("Bytes verified" if e["verified"] else "Integrity failure"),
                "code",
                True,
            )
        )
        v.addWidget(
            t.label(
                "Review the account separately from its file integrity. This cannot authorize a physical measurement. Record Supports or Contradicts links in Evidence Graph.",
                "muted",
                True,
            )
        )
        f = QFormLayout()
        v.addLayout(f)
        state = combo(["Pending", "Reviewed", "Disputed", "Excluded"])
        state.setCurrentText(e["state"])
        f.addRow("Decision", state)
        fields = {}
        for key, label in zip(
            ("reason", "reliability", "observations", "limitations"),
            ("Justification *", "Source reliability *", "Observations", "Limitations"),
            strict=True,
        ):
            fields[key] = QLineEdit()
            f.addRow(label, fields[key])
        from PySide6.QtWidgets import QPlainTextEdit

        log = QPlainTextEdit(
            "\n".join(" · ".join(str(x) for x in a.values()) for a in e["reviews"])
            or "No previous documentary reviews."
        )
        log.setReadOnly(True)
        v.addWidget(log)
        save = button("Record review", dlg.accept, True)

        def validate():
            save.setEnabled(
                all(fields[k].text().strip() for k in ("reason", "reliability"))
                and (state.currentText() != "Reviewed" or e["verified"])
            )

        for x in fields.values():
            x.textChanged.connect(validate)
        state.currentIndexChanged.connect(validate)
        validate()
        v.addWidget(save)
        dlg.values = fields
        dlg.decision = state
        return dlg

    def decide(self):
        if self.item["kind"] not in ("csv", "json", "temperature"):
            dlg = self.review_form()
            if dlg.exec():
                self.ws.send(
                    "document_review",
                    eid=self.item["id"],
                    status=dlg.decision.currentText(),
                    **{k: x.text() for k, x in dlg.values.items()},
                )
            return
        value, ok = QInputDialog.getItem(
            self,
            "Review provenance",
            "Investigation-wide decision",
            ["Exclude", "Confirm independent acquisition"],
            0,
            False,
        )
        if ok:
            why, ok = QInputDialog.getText(self, "Record decision", "Reason")
            if ok:
                self.ws.send(
                    "review", eid=self.item["id"], reason=why, exclude=value == "Exclude"
                )

    def reclass(self):
        kind, ok = QInputDialog.getItem(
            self, "Parse archived bytes", "Format", ["csv", "json"], 0, False
        )
        if ok:
            why, ok = QInputDialog.getText(self, "Reclassify", "Reason")
            if ok:
                self.ws.send("reclassify", eid=self.item["id"], reason=why, kind=kind)

    def explore(self):
        dlg = Explorer(self)
        if dlg.exec():
            self.search.clear()
            self.kind.setCurrentIndex(0)
            self.review.setCurrentIndex(0)
            self.table.selectRow(
                next(i for i, e in enumerate(self.filtered) if e["id"] == dlg.eid)
            )


class ObservationCells:
    """Format visible rows only. Keep one reference per matching observation."""

    def __init__(self, rows):
        self.rows = rows

    def __len__(self):
        return len(self.rows)

    def __getitem__(self, i):
        r = self.rows[i]
        return [*cells(r), r["evidence_id"]]


class Explorer(QDialog):
    def __init__(self, page):
        super().__init__(page)
        self.setWindowTitle("Measurement explorer")
        self.resize(
            min(1000, self.screen().availableGeometry().width() - 35),
            min(560, self.screen().availableGeometry().height() - 65),
        )
        self.page = page
        v = QVBoxLayout(self)
        v.addWidget(t.label("Normalized observations", "heading"))
        self.axis = combo(["All axes", "E", "N", "U"])
        self.sensor = combo(["All sensors", *sorted({r["sensor"] for r in page.ws.samples})])
        self.source = combo(["All files"])
        for e in page.ws.ev:
            self.source.addItem(e["source"] + " / " + e["id"][:6], e["id"])
        if page.item:
            self.source.setCurrentIndex(self.source.findData(page.item["id"]))
        self.sensor.setMinimumWidth(130)
        self.axis.setMinimumWidth(110)
        self.source.setMinimumWidth(178)
        self.lo, self.hi = QLineEdit(), QLineEdit()
        for x, name in [(self.lo, "From (s)"), (self.hi, "To (s)")]:
            x.setPlaceholderText(name)
            x.editingFinished.connect(self.refresh)
        v.addWidget(
            line(
                self.axis,
                self.sensor,
                self.source,
                self.lo,
                self.hi,
                button("Apply", self.refresh),
            )
        )
        self.summary = t.label("", "muted", True)
        v.addWidget(self.summary)
        self.table = Table(HEAD + "|Evidence")
        v.addWidget(self.table)
        v.addWidget(line(button("Locate evidence", self.locate), button("Close", self.reject)))
        for c in (self.axis, self.sensor, self.source):
            c.currentIndexChanged.connect(self.refresh)
        self.refresh()

    def locate(self):
        i = self.table.currentIndex().row()
        if i >= 0:
            self.eid = self.rows[i]["evidence_id"]
            self.accept()

    def refresh(self):
        ws = self.page.ws
        verified = {e["id"] for e in ws.ev if e["verified"]}
        try:
            a, b = float(self.lo.text() or 0), float(self.hi.text() or "1e308")
            if not isfinite(a) or not isfinite(b) or a > b or a < 0:
                raise ValueError
        except ValueError:
            self.table.fill([])
            self.summary.setText("Enter an ordered interval in elapsed seconds.")
            return
        eid = self.source.currentData()
        rows = self.rows = [
            r
            for r in ws.samples
            if r["evidence_id"] in verified
            and (not eid or eid == r["evidence_id"])
            and a <= r["t"] <= b
            and (not self.axis.currentIndex() or self.axis.currentText() == r["axis"])
            and (not self.sensor.currentIndex() or self.sensor.currentText() == r["sensor"])
        ]
        times = sorted({r["t"] for r in rows})
        gaps = [y - x for x, y in itertools.pairwise(times)]
        span = f"{times[0]:g} – {times[-1]:g} s" if times else "No verified observations"
        if gaps:
            span += f"   ·   distinct time gaps {min(gaps):g} – {max(gaps):g} s"
        missing = "Schedule unknown"
        if (
            ws.host.demo
            and eid
            and ws.row["code"] == "RV-003"
            and eid in verified
            and eid in [e["id"] for e in ws.ev[:3]]
            and self.sensor.currentText() in ("All sensors", "S1")
        ):
            schedule = range(1 if eid == ws.ev[2]["id"] else 121)
            missing = f"{sum(a <= x <= b for x in schedule) * (1 if self.axis.currentIndex() else 3) - len(rows)} scheduled samples missing"
        self.summary.setText(
            f"{len(rows)} verified rows   ·   {''.join(sorted({r['axis'] for r in rows}))}   ·   {span}\n{sum(r['flag'] == 'duplicate' for r in rows)} duplicates   ·   {missing}   ·   Failed integrity files omitted"
        )
        self.table.fill(ObservationCells(rows))
