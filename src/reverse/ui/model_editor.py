"""Case-scoped form editing with probability arrays indexed by alternative."""

import json

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QFormLayout,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from reverse.science.inference import evaluate
from reverse.storage.evaluations import context

from . import theme as t
from .tables import button, combo, line


def number(s):
    try:
        return float(s) if s else None
    except ValueError:
        return s


class Editor(QWidget):
    def __init__(self, owner):
        super().__init__()
        self.owner = owner
        self.m = json.loads(owner.model.toPlainText())
        row = owner.ws.row
        self.ctx = context(row["graph"], row["events"])
        self.nodes = row["graph"]["nodes"]
        v = QVBoxLayout(self)
        self.mode = combo(["qualitative", "bayesian"])
        self.mode.setCurrentText(self.m["mode"])
        self.mode.currentTextChanged.connect(lambda val: self.set(self.m, "mode", val))
        self.save = button("Evaluate and save", owner.save, True)
        v.addWidget(
            line(
                t.label("Evaluation"),
                self.mode,
                button("Advanced JSON", self.advanced),
                self.save,
            )
        )
        self.feedback = t.label("", "code", True)
        v.addWidget(self.feedback)
        self.tabs = QTabWidget()
        v.addWidget(self.tabs)
        self.setEnabled(owner.ws.active)
        self.build()

    def set(self, d, k, value):
        d[k] = value
        if k == "title":
            titles = [
                h["title"] or f"Alternative {i + 1}" for i, h in enumerate(self.m["hypotheses"])
            ]
            for idx in (2, 3):
                for matrix in self.tabs.widget(idx).findChildren(QTableWidget):
                    if idx == 2:
                        matrix.setHorizontalHeaderLabels(titles)
                    else:
                        matrix.setVerticalHeaderLabels(titles)
        self.validate(True)

    def validate(self, dirty=False):
        if dirty:
            self.owner.model.setPlainText(json.dumps(self.m, ensure_ascii=False, indent=2))
        try:
            result = evaluate(self.m, self.ctx)
            for h in self.m["hypotheses"]:
                if h.get("prior") is not None and (
                    type(h["prior"]) not in (int, float) or not 0 <= h["prior"] <= 1
                ):
                    raise ValueError("A supplied prior must be between 0 and 1.")

            if result.get("withheld"):
                raise ValueError(result["withheld"])
            if self.m["mode"] == "bayesian" and any(
                not c["name"].strip() or not all(o.strip() for o in c["outcomes"])
                for c in self.m["candidates"]
            ):
                raise ValueError("Name each candidate and outcome.")
            blocked = any(h["withheld"] for h in result["alternatives"])
            self.feedback.setText(
                "Some cited files will be withheld. Check review and origin."
                if blocked
                else "Inputs valid · check assumptions before saving"
            )
            self.save.setEnabled(True)
        except (ValueError, LookupError, TypeError, AttributeError) as exc:
            self.feedback.setText("Check inputs · " + str(exc))
            self.save.setEnabled(False)

    def advanced(self):
        dlg = QDialog(self)
        dlg.resize(750, 540)
        v = QVBoxLayout(dlg)
        src = QPlainTextEdit(self.owner.model.toPlainText())
        v.addWidget(src)

        def apply():
            try:
                m = json.loads(src.toPlainText())
                result = evaluate(m, self.ctx)
                if "withheld" in result:
                    raise ValueError(result["withheld"])
                for key in ("blocks", "candidates", "exclude"):
                    m.setdefault(key, [])
                if m["mode"] == "qualitative" and (m["blocks"] or m["candidates"]):
                    raise ValueError("Switch to Bayesian mode to import probability blocks.")
                self.m = m
                self.mode.setCurrentText(m["mode"])
                self.build(0, True)
                dlg.accept()
            except (ValueError, LookupError, TypeError, AttributeError) as e:
                QMessageBox.warning(dlg, "Invalid model", str(e))

        v.addWidget(button("Apply to draft", apply))
        dlg.exec()

    def field(self, f, key, d, label=None):
        val = d.get(key)
        w = QLineEdit("" if val is None else str(val))
        w.textChanged.connect(
            lambda s: self.set(d, key, number(s) if key in ("cost", "prior") else s)
        )
        f.addRow(label or key.title(), w)

    def refs(self, f, d, key, label):
        w = QListWidget()
        w.setFixedHeight(88)
        for uid, n in self.nodes.items():
            if key != "links" and n["kind"] != "Evidence":
                continue
            a = QListWidgetItem(
                n["name"] + " · " + n.get("state", n["kind"]) + " · " + uid[:7], w
            )
            a.setData(Qt.UserRole, uid)
            a.setCheckState(Qt.Checked if uid in d[key] else Qt.Unchecked)
        w.itemChanged.connect(
            lambda: self.set(
                d,
                key,
                [
                    w.item(i).data(Qt.UserRole)
                    for i in range(w.count())
                    if w.item(i).checkState() == Qt.Checked
                ],
            )
        )
        f.addRow(label, w)

    def matrix(self, f, rows, columns, data):
        w = QTableWidget(len(rows), len(columns))
        w.setHorizontalHeaderLabels(columns)
        w.setVerticalHeaderLabels(rows)
        w.resizeColumnsToContents()
        w.horizontalHeader().setMinimumSectionSize(98)
        w.setMinimumHeight(min(245, 70 + len(rows) * 32))
        for i, row in enumerate(data):
            for j, x in enumerate(row):
                w.setItem(i, j, QTableWidgetItem("" if x is None else str(x)))
        w.cellChanged.connect(lambda i, j: self.set(data[i], j, number(w.item(i, j).text())))
        f.addRow(w)

    def resize_cases(self, index=None):
        m = self.m

        def change(a, value):
            if index is None:
                a.append(value)
            else:
                a.pop(index)

        change(
            m["hypotheses"],
            {
                "title": "",
                "description": "",
                "assumptions": "",
                "justification": "",
                "missing": "",
                "support": [],
                "against": [],
                "links": [],
                "prior": None,
            },
        )
        for b in m["blocks"]:
            change(b["likelihood"], None)
        for c in m["candidates"]:
            change(c["conditional"], [None] * len(c["outcomes"]))
        self.build(0, True)

    def build(self, index=0, dirty=False):
        while self.tabs.count():
            w = self.tabs.widget(0)
            w.hide()
            self.tabs.removeTab(0)
            w.deleteLater()

        def page(title):
            box, v = t.box()
            self.tabs.addTab(t.scroll(box), title)
            return v

        def form(v):
            f = QFormLayout()
            v.addLayout(f)
            return f

        m = self.m
        titles = [h["title"] or f"Alternative {i + 1}" for i, h in enumerate(m["hypotheses"])]
        v = page("Alternatives")
        v.addWidget(button("+ New alternative", self.resize_cases))
        for i, h in enumerate(m["hypotheses"]):
            f = form(v)
            f.addRow(
                t.label(f"ALTERNATIVE  {i + 1}", "code"),
                button("Remove", lambda i=i: self.resize_cases(i)),
            )
            for key in (
                "title",
                "description",
                "assumptions",
                "justification",
                "missing",
                "prior",
            ):
                self.field(f, key, h)
            for k, label in (
                ("support", "Supports"),
                ("against", "Contradicts"),
                ("links", "Events and entities"),
            ):
                self.refs(f, h, k, label)
        v.addStretch()
        f = form(page("Assumptions"))
        for k, label in (
            ("prior_basis", "Prior justification"),
            ("exclusive_exhaustive", "Why exclusive and exhaustive?"),
            ("independence", "Conditional independence basis"),
        ):
            self.field(f, k, m, label)
        self.refs(f, m, "exclude", "Exclude from evaluation")
        for idx, (key, label) in enumerate(
            (("blocks", "Joint likelihoods"), ("candidates", "Candidate outcomes")), 2
        ):
            v = page(label)

            def modify(i=None, key=key, idx=idx):
                if i is not None:
                    m[key].pop(i)
                elif idx == 2:
                    m[key].append(
                        {"evidence": [], "basis": "", "likelihood": [None] * len(titles)}
                    )
                else:
                    m[key].append(
                        {
                            "name": "",
                            "basis": "",
                            "cost": None,
                            "outcomes": ["", ""],
                            "conditional": [[None, None] for _ in titles],
                        }
                    )
                self.build(idx, True)

            v.addWidget(button("+ Add block" if idx == 2 else "+ Add candidate", modify))
            for i, d in enumerate(m[key]):
                f = form(v)
                f.addRow(
                    t.label(f"{label}   /   {i + 1}", "code"),
                    button("Remove", lambda i=i, fn=modify: fn(i)),
                )
                self.field(f, "basis", d, "Probability basis")
                if idx == 2:
                    self.refs(f, d, "evidence", "Joint evidence")
                    self.matrix(f, ["Likelihood"], titles, [d["likelihood"]])
                else:
                    self.field(f, "name", d)
                    self.field(f, "cost", d, "Cost (optional)")

                    def outcome(add, d=d):
                        if not add and len(d["outcomes"]) <= 2:
                            return
                        for row in [d["outcomes"], *d["conditional"]]:
                            if add:
                                row.append("" if row is d["outcomes"] else None)
                            else:
                                row.pop()
                        self.build(3, True)

                    f.addRow(
                        line(
                            button("+ Outcome", lambda fn=outcome: fn(True)),
                            button("Remove last outcome", lambda fn=outcome: fn(False)),
                        )
                    )
                    for j, name in enumerate(d["outcomes"]):
                        edit = QLineEdit(name)
                        edit.textChanged.connect(
                            lambda s, j=j, d=d: self.set(d["outcomes"], j, s)
                        )
                        f.addRow(f"Outcome {j + 1}", edit)
                    self.matrix(
                        f,
                        titles,
                        [f"Outcome {n + 1}" for n in range(len(d["outcomes"]))],
                        d["conditional"],
                    )
            v.addStretch()
        self.tabs.setCurrentIndex(index)
        self.validate(dirty)
