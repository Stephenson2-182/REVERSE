"""Case time in elapsed seconds. Playback visits recorded instants only."""

import pyqtgraph as pg
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QDialog,
    QFormLayout,
    QInputDialog,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from reverse.domain.temporal import KINDS, findings, seconds

from . import theme as t
from .tables import Table, button, combo, line


def stamp(x):
    return "Unknown" if x is None else f"{x:g}"


class EventEditor(QDialog):
    def __init__(self, ws, event):
        super().__init__(ws)
        self.setWindowTitle("Event · elapsed seconds from case zero")
        self.resize(580, min(735, self.screen().availableGeometry().height() - 60))
        v = QVBoxLayout(self)
        body, l = t.box(False, 5)
        v.addWidget(t.scroll(body))
        f = QFormLayout()
        l.addLayout(f)
        self.fields = {}
        for key, label in [
            ("title", "Title"),
            ("category", "Category"),
            ("description", "Description"),
            ("source", "Source"),
            ("lo", "Occurrence / earliest (s)"),
            ("hi", "Latest (blank for exact)"),
            ("available", "Information available (s)"),
            ("identity", "Same-event key"),
        ]:
            value = event.get(key)
            x = QLineEdit("" if value is None else str(value))
            self.fields[key] = x
            f.addRow(label, x)
        self.kind = combo(KINDS)
        self.kind.setCurrentText(event.get("kind", "reported"))
        self.before = combo(["No ordering claim"])
        for r in ws.row["events"]:
            if r["id"] != event.get("id"):
                self.before.addItem(r["title"] + " · " + r["id"][:6], r["id"])
        self.before.setCurrentIndex(max(0, self.before.findData(event.get("precedes"))))
        f.addRow("Type", self.kind)
        f.addRow("Strictly before", self.before)
        l.addWidget(
            t.label(
                "Leave both occurrence bounds blank if unknown. Use the same key only for accounts of one incident. Availability here refers to this account, independently of file receipt.",
                "muted",
                True,
            )
        )
        l.addWidget(t.label("LINKED EVIDENCE", "caption"))
        self.links = QListWidget()
        self.links.setMinimumHeight(95)
        l.addWidget(self.links)
        for e in ws.ev:
            item = QListWidgetItem(e["filename"] + " · " + e["id"][:8], self.links)
            item.setData(Qt.UserRole, e["id"])
            item.setCheckState(
                Qt.Checked if e["id"] in event.get("links", []) else Qt.Unchecked
            )
        self.error = t.label("", "error", True)
        v.addWidget(self.error)
        v.addWidget(line(button("Cancel", self.reject), button("Save event", self.save, True)))

    def save(self):
        values = {k: x.text().strip() for k, x in self.fields.items()}
        try:
            for k in ("lo", "hi", "available"):
                values[k] = seconds(values[k])
            if not values["title"]:
                raise ValueError("Enter a title")
            a, b = values["lo"], values["hi"]
            if b is not None and (a is None or a > b):
                raise ValueError("Check occurrence bounds")
            if self.kind.currentIndex() == 3 and (b is None or a == b):
                raise ValueError("Specify a period")
        except ValueError as exc:
            self.error.setText(str(exc))
            return
        self.values = dict(
            values,
            kind=self.kind.currentText(),
            precedes=self.before.currentData(),
            links=[
                self.links.item(i).data(Qt.UserRole)
                for i in range(self.links.count())
                if self.links.item(i).checkState() == Qt.Checked
            ],
        )
        self.accept()


class Timeline(QWidget):
    def __init__(self, ws):
        super().__init__()
        self.ws = ws
        self.setMinimumSize(670, 540)
        v = QVBoxLayout(self)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.advance)
        self.lo, self.hi = QLineEdit(), QLineEdit()
        self.lo.setPlaceholderText("From (s)")
        self.hi.setPlaceholderText("Through (s)")
        self.kind = combo(["All types", *KINDS])
        self.kind.setMinimumWidth(155)
        add = button("New event", lambda: self.edit(False), True)
        self.edit_btn = button("Edit event", lambda: self.edit(True))
        add.setEnabled(ws.active)
        v.addWidget(
            line(
                self.lo,
                self.hi,
                self.kind,
                button("Filter", self.refresh),
                button("Reset", self.reset),
                button("Revisions", self.revisions),
                self.edit_btn,
                add,
            )
        )
        self.plot = pg.PlotWidget(background="#091523", enableMenu=False)
        self.plot.getViewBox().unregister()
        self.plot.setMinimumHeight(165)
        self.plot.setMouseEnabled(y=False)
        self.plot.hideButtons()
        self.plot.setLabel(
            "bottom", "Case seconds · full catalog · diamond markers are estimates"
        )
        self.plot.showGrid(x=True, alpha=0.23)
        self.plot.scene().sigMouseClicked.connect(self.clicked)
        v.addWidget(self.plot, 3)
        self.time = QLineEdit()
        self.time.returnPressed.connect(self.jump)
        self.play = button("Play", self.toggle)
        self.cut = button("Use as cutoff", self.cutoff)
        self.cut.setVisible(ws.row["domain"] == "aviation")
        v.addWidget(
            line(
                button("Previous", lambda: self.step(-1)),
                self.play,
                button("Next", self.advance),
                self.time,
                button("Go (s)", self.jump),
                self.cut,
            )
        )
        self.read = t.label("", "code", True)
        v.addWidget(self.read)
        self.files = combo([])
        self.files.setMinimumWidth(240)
        for e in ws.ev:
            self.files.addItem(
                f"{e['filename']}   ·   available {stamp(ws.row['availability'].get(e['id']))} s",
                e["id"],
            )
        receive = button("Set file availability", self.receipt)
        receive.setEnabled(bool(ws.ev and ws.active))
        v.addWidget(
            line(
                self.files,
                receive,
                t.label("Unknown receipt excludes file at cutoff", "muted", True),
            )
        )
        split = QSplitter()
        self.table = Table("Event|Type|Earliest (s)|Latest (s)|Available (s)|Source|Category")
        split.addWidget(self.table)
        self.table.selectionModel().currentRowChanged.connect(self.inspect)
        self.table.doubleClicked.connect(lambda: self.edit(True))
        self.notes = QPlainTextEdit()
        self.notes.setReadOnly(True)
        split.addWidget(self.notes)
        split.setSizes([740, 360])
        v.addWidget(split, 3)
        self.samples = {}
        for e in ws.ev:
            if e["verified"]:
                self.samples[e["id"]] = set()
        for r in ws.samples:
            if r["evidence_id"] in self.samples:
                self.samples[r["evidence_id"]].add(r["t"])
        self.path = (
            {x: y for x, y, _ in (ws.run or {}).get("path", [])}
            if ws.row["domain"] == "aviation"
            else {}
        )
        self.report = "CASE CHECKS   /   ALL EVENTS\n" + "\n".join(
            findings(ws.row["events"]) or ["No rule flags."]
        )
        self.refresh()

    def receipt(self):
        eid = self.files.currentData()
        old = self.ws.row["availability"].get(eid)
        x, ok = QInputDialog.getText(
            self,
            "Evidence availability",
            "First available to investigator (case seconds). Blank means unknown.",
            text="" if old is None else str(old),
        )
        if ok:
            self.ws.send("set_available", eid=eid, available=x.strip())

    def edit(self, editing):
        if not self.ws.active:
            return
        row = self.table.currentIndex().row()
        if editing and row < 0:
            return
        e = self.rows[row] if editing else {}
        dlg = EventEditor(self.ws, e)
        if dlg.exec():
            self.ws.send("save_event", id=e.get("id"), **dlg.values)
        dlg.deleteLater()

    def reset(self):
        self.lo.clear()
        self.hi.clear()
        self.kind.setCurrentIndex(0)
        self.refresh()

    def refresh(self):
        self.pause()
        try:
            a = seconds(self.lo.text()) if self.lo.text() else -float("inf")
            b = seconds(self.hi.text()) if self.hi.text() else float("inf")
            if a > b:
                raise ValueError
        except ValueError:
            self.read.setText("Enter ordered finite bounds.")
            return
        self.rows = [
            r
            for r in self.ws.row["events"]
            if (not self.kind.currentIndex() or r["kind"] == self.kind.currentText())
            and (
                (r["lo"] is None and not self.lo.text() and not self.hi.text())
                or (r["lo"] is not None and r["lo"] <= b and r["hi"] >= a)
            )
        ]
        self.plot.clear()
        lanes = [k.title() for k in KINDS]
        instants = set()
        for e in self.rows:
            if e["lo"] is None:
                continue
            y = KINDS.index(e["kind"])
            color = [t.CYAN, "#ffd177", "#ae9fff", "#8895ad"][y]
            start, end = max(a, e["lo"]), min(b, e["hi"])
            self.plot.plot(
                [start, end],
                [y, y],
                pen=pg.mkPen(color, width=5),
                symbol="o",
                symbolSize=8,
                symbolBrush=color,
            )
            instants.update(x for x in (e["lo"], e["hi"]) if a <= x <= b)
        if not self.kind.currentIndex() or self.kind.currentText() == "observed":
            for e in self.ws.ev:
                times = sorted(x for x in self.samples.get(e["id"], []) if a <= x <= b)
                if times:
                    self.plot.plot(
                        times,
                        [len(lanes)] * len(times),
                        pen=None,
                        symbol="o",
                        symbolSize=5,
                        symbolPen=t.CYAN,
                        symbolBrush=None,
                    )
                    lanes.append(e["source"][:20])
                    instants.update(times)
        path = sorted(x for x in self.path if a <= x <= b)
        if path and not self.kind.currentIndex():
            self.plot.plot(
                path,
                [len(lanes)] * len(path),
                pen=None,
                symbol="d",
                symbolSize=4,
                symbolBrush="#f3f8ff",
            )
            lanes.append("Estimate")
            instants.update(path)
        self.plot.getAxis("left").setTicks([list(enumerate(lanes))])
        self.plot.setYRange(-0.5, len(lanes) - 0.5, padding=0)
        self.times = sorted(instants)
        lo = (
            a
            if self.lo.text()
            else min(
                instants,
                default=min([r["lo"] for r in self.rows if r["lo"] is not None], default=0),
            )
        )
        hi = b if self.hi.text() else max(instants, default=lo + 1)
        self.bounds = (a, b)
        self.plot.setXRange(lo, hi if hi > lo else lo + 1, padding=0.04)
        self.cursor = pg.InfiniteLine(angle=90, pen=pg.mkPen("#ffae51", width=2), movable=True)
        self.plot.addItem(self.cursor, ignoreBounds=True)
        self.cursor.sigPositionChangeFinished.connect(lambda: self.seek(self.cursor.value()))
        previous = self.ws.clock
        self.table.fill(
            [
                [
                    r["title"],
                    r["kind"],
                    stamp(r["lo"]),
                    stamp(r["hi"]),
                    stamp(r["available"]),
                    r["source"],
                    r["category"],
                ]
                for r in self.rows
            ]
        )
        self.inspect()
        self.play.setEnabled(bool(self.times))
        self.seek(previous if lo <= previous <= hi else lo)

    def inspect(self, *_):
        i = self.table.currentIndex().row()
        self.edit_btn.setEnabled(self.ws.active and i >= 0)
        text = "No matching events."
        if i >= 0:
            r = self.rows[i]
            text = f"{r['title']}   /   {r['category']}\n{r['description']}\nEvidence   {', '.join(r['links']) or 'None'}"
            if r["lo"] is not None:
                self.seek(max(self.bounds[0], r["lo"]))
        if i >= 0:
            for entry in self.ws.row["evaluations"]:
                if entry["kind"] == "travel" and r["id"] in (
                    entry["inputs"]["first"]["id"],
                    entry["inputs"]["second"]["id"],
                ):
                    text += (
                        "\nTravel snapshot "
                        + str(entry["seq"])
                        + " · "
                        + entry["result"]["status"]
                    )
        self.notes.setPlainText(text + "\n\n" + self.report)

    def clicked(self, event):
        view = self.plot.getViewBox()
        if view.sceneBoundingRect().contains(event.scenePos()):
            value = view.mapSceneToView(event.scenePos()).x()
            self.seek(min(self.times, key=lambda x: abs(x - value), default=value))

    def jump(self):
        try:
            value = seconds(self.time.text())
            if value is not None:
                self.seek(value)
        except ValueError:
            self.read.setText("Enter finite seconds.")

    def seek(self, x):
        self.ws.clock = x
        self.cursor.setValue(x)
        self.time.setText(str(x))
        pos = self.path.get(x)
        msg = (
            "Estimated ENU (m)   " + "   ".join(f"{n:.2f}" for n in pos)
            if pos
            else "No stored estimate at cursor"
            if self.path
            else "Event chronology"
        )
        self.read.setText(f"{x:g} s   /   {msg}")
        for chart in (self.ws.chart, self.ws.diagnostic):
            if chart:
                chart.seek(x)

    def hideEvent(self, event):
        if not self.ws.isVisible():
            self.pause()
        super().hideEvent(event)

    def pause(self):
        self.timer.stop()
        self.play.setText("Play")

    def toggle(self):
        if self.timer.isActive():
            self.pause()
        elif self.times:
            if self.ws.clock >= self.times[-1]:
                self.seek(self.times[0])
            self.timer.start(450)
            self.play.setText("Pause")

    def step(self, d):
        seq = self.times if d == 1 else reversed(self.times)
        x = next((s for s in seq if d * (s - self.ws.clock) > 0), None)
        if x is None:
            self.pause()
        else:
            self.seek(x)

    def advance(self):
        self.step(1)

    def revisions(self):
        import json

        index = self.table.currentIndex().row()
        if index < 0:
            return
        event = self.rows[index]
        dlg = QDialog(self)
        dlg.setWindowTitle("Event revisions · " + event["title"])
        dlg.resize(720, 540)
        text = QPlainTextEdit()
        text.setReadOnly(True)
        lines = []
        for revision in self.ws.row["revisions"]:
            if revision["event"] == event["id"]:
                lines.append(revision["at"])
                for key in ("previous", "current"):
                    raw = revision[key]
                    lines.extend(
                        [
                            key.upper(),
                            json.dumps(json.loads(raw), indent=2, ensure_ascii=False)
                            if raw
                            else "New event",
                        ]
                    )
        text.setPlainText(
            "\n".join(lines) or "No recorded revisions. Earlier history is unavailable."
        )
        QVBoxLayout(dlg).addWidget(text)
        dlg.exec()
        dlg.deleteLater()

    def cutoff(self):
        self.pause()
        try:
            value = seconds(self.time.text().strip())
            if value is None:
                raise ValueError
        except ValueError:
            self.read.setText("Enter a finite cutoff in case seconds. No cutoff applied.")
            self.time.setFocus()
            return
        self.seek(value)
        self.ws.mode.setCurrentIndex(1)
        self.ws.cutoff.setText(str(self.ws.clock))
        self.ws.tabs.setCurrentIndex(2)
