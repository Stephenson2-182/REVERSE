"""Graph exploration. Writes are dispatched to the case worker."""

from collections import Counter

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox,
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

from reverse.domain.graph import ENTITIES, KINDS, REVIEWS, TYPES, shortest, walk

from . import theme as t
from .graph_scene import COLORS, SHAPES, Canvas
from .tables import button, combo, line


class GraphEditor(QDialog):
    def __init__(self, page, relation=False, entity=None):
        super().__init__(page)
        self.setWindowTitle("New relationship" if relation else "Entity")
        self.resize(560, 490)
        v = QVBoxLayout(self)
        f = QFormLayout()
        v.addLayout(f)
        self.fields = {}
        e = entity or {}
        self.kind = combo(KINDS if relation else ENTITIES)
        if e:
            self.kind.setCurrentText(e["kind"])
        if relation:
            for name, label, default in [
                ("src", "From", page.start.currentData()),
                ("dst", "To", page.end.currentData()),
            ]:
                c = page.selector()
                c.setCurrentIndex(c.findData(default))
                self.fields[name] = c
                f.addRow(label, c)
        f.addRow("Relationship" if relation else "Entity type", self.kind)
        for key, label in (
            [("reason", "Analyst justification")]
            if relation
            else [
                ("name", "Name"),
                ("description", "Description"),
                ("lo", "Earliest (s)"),
                ("hi", "Latest (s)"),
            ]
        ):
            x = QLineEdit("" if e.get(key) is None else str(e[key]))
            f.addRow(label, x)
            self.fields[key] = x
        v.addWidget(t.label("SUPPORTING REFERENCES", "caption"))
        self.refs = QListWidget()
        v.addWidget(self.refs)
        for file in page.ws.ev:
            item = QListWidgetItem(file["filename"] + "   /   " + file["id"][:8], self.refs)
            item.setData(Qt.UserRole, file["id"])
            item.setCheckState(Qt.Checked if file["id"] in e.get("links", []) else Qt.Unchecked)
        v.addWidget(line(button("Cancel", self.reject), button("Save", self.accept, True)))

    def values(self):
        values = {
            k: v.text().strip() if isinstance(v, QLineEdit) else v.currentData()
            for k, v in self.fields.items()
        }
        return dict(
            values,
            kind=self.kind.currentText(),
            links=[
                self.refs.item(i).data(Qt.UserRole)
                for i in range(self.refs.count())
                if self.refs.item(i).checkState() == Qt.Checked
            ],
        )


class Graph(QWidget):
    def __init__(self, ws):
        super().__init__()
        self.ws = ws
        self.data = ws.row["graph"]
        self.nodes = self.data["nodes"]
        self.edges = self.data["edges"]
        self.current = None
        self.setMinimumSize(890, 570)
        v = QVBoxLayout(self)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Find node · Enter")
        self.search.returnPressed.connect(self.find)
        self.nt = combo(["All nodes", *TYPES])
        self.rt = combo(["All links", *sorted({k[2] for k in self.edges})])
        for c in (self.nt, self.rt):
            c.setMinimumWidth(158)
        self.add = button("New entity", self.entity, True)
        self.link = button("Add relationship", self.relate)
        self.add.setEnabled(ws.active)
        self.link.setEnabled(ws.active and len(self.nodes) > 1)
        self.canvas = Canvas(self)
        v.addWidget(
            line(
                self.search,
                button("Find", self.find),
                self.nt,
                self.rt,
                button("Fit", self.canvas.fit),
                self.add,
                self.link,
            )
        )
        counts = Counter(k for k, *_ in self.data["findings"])
        v.addWidget(
            t.label(
                f"Nodes {len(self.nodes)}   /   Relationships {len(self.edges)}   /   Components {self.data['components']}   /   {counts['Isolated']} isolated   /   {counts['Unreferenced']} unreferenced events   /   {counts['Temporal conflict']} temporal conflicts   /   {counts['Shared origin']} shared origins   /   {counts['Pending']} pending",
                "code",
                True,
            )
        )
        split = QSplitter()
        split.addWidget(self.canvas)
        side, l = t.box(False, 6, 6)
        l.addWidget(t.label("CASE FINDINGS   /   SELECT TO TRACE", "caption"))
        self.list = QListWidget()
        self.list.setMinimumHeight(84)
        self.order = sorted(
            self.data["findings"],
            key=lambda r: (
                0
                if r[0]
                in ("Temporal conflict", "Conflict", "Dispute", "Compromised", "Disputed")
                else 1
            ),
        )
        for kind, reason, ids, keys in self.order:
            title = kind + "   ·   " + self.name(ids[0])
            if kind == "Pending" and keys:
                a, b, rel = keys[0]
                title = f"Pending · {rel} · {self.name(a)} → {self.name(b)}"
            if kind == "Shared origin":
                title = kind + "   ·   " + reason.split(" · ")[0]
            item = QListWidgetItem(title, self.list)
            if kind in ("Temporal conflict", "Conflict", "Dispute", "Compromised", "Disputed"):
                item.setForeground(QColor("#ff848d"))
        self.list.currentRowChanged.connect(self.finding)
        self.list.itemClicked.connect(lambda item: self.finding(self.list.row(item)))
        l.addWidget(self.list, 2)
        l.addWidget(t.label("INSPECTOR", "caption"))
        self.info = QPlainTextEdit()
        self.info.setReadOnly(True)
        l.addWidget(self.info, 3)
        self.edit = button("Edit entity", lambda: self.entity(True))
        self.review = button("Review link", self.review_edge)
        self.open = button("Open record", self.navigate)
        self.files = button("Evidence", self.support)
        l.addWidget(line(self.edit, self.review))
        l.addWidget(line(self.open, self.files))
        split.addWidget(side)
        split.setSizes([900, 330])
        v.addWidget(split, 1)
        legend, row = t.box(True, gap=5)
        for sym, (kind, color) in zip(SHAPES, COLORS.items(), strict=True):
            if any(n["kind"] == kind for n in self.nodes.values()):
                label = t.label(sym + " " + kind)
                label.setStyleSheet("font-size:12px;color:" + color)
                row.addWidget(label)
        row.addStretch()
        row.addWidget(t.label("Dashed · analyst    Red · contradiction", "muted"))
        v.addWidget(legend)
        self.start, self.end = self.selector(), self.selector()
        if len(self.nodes) > 1:
            self.end.setCurrentIndex(1)
        self.directed = QCheckBox("Directed")
        v.addWidget(
            line(
                t.label("From"),
                self.start,
                t.label("To"),
                self.end,
                self.directed,
                button("Shortest path", self.path),
            )
        )
        v.addWidget(
            t.label(
                "Paths show connections only. Neither proximity nor link counts establish cause, guilt or reliability.",
                "muted",
                True,
            )
        )
        for c in (self.nt, self.rt):
            c.currentIndexChanged.connect(self.refresh)
        self.refresh()

    def name(self, key):
        return self.nodes[key]["name"]

    def selector(self):
        c = combo([])
        for k, n in self.nodes.items():
            c.addItem(n["name"] + " · " + k[:6], k)
        c.setMinimumWidth(210)
        return c

    def refresh(self):
        nodes = {
            k: n
            for k, n in self.nodes.items()
            if not self.nt.currentIndex() or n["kind"] == self.nt.currentText()
        }
        edges = {
            k: r
            for k, r in self.edges.items()
            if (not self.rt.currentIndex() or k[2] == self.rt.currentText())
            and k[0] in nodes
            and k[1] in nodes
        }
        if self.rt.currentIndex():
            endpoints = {x for k in edges for x in k[:2]}
            nodes = {k: n for k, n in nodes.items() if k in endpoints}
        self.canvas.draw_graph(nodes, edges)
        self.show_info(
            "Click a node or arrow to inspect. Drag nodes to arrange. Scroll to zoom."
            if nodes
            else "No matching nodes. Check filters or create an entity."
        )

    def show_info(self, text, key=None, links=()):
        self.current = key
        self.refs = list(links)
        node = self.nodes.get(key, {})
        self.edit.setEnabled(self.ws.active and node.get("kind") in ENTITIES)
        self.review.setEnabled(self.ws.active and "id" in self.edges.get(key, {}))
        self.open.setEnabled(node.get("kind") in ("Evidence", "Event", "Reconstruction"))
        self.files.setEnabled(bool(links))
        if key in self.nodes and self.nodes[key]["kind"] == "Event":
            for r in self.ws.row["evaluations"]:
                if r["kind"] == "travel" and key in (
                    r["inputs"]["first"]["id"],
                    r["inputs"]["second"]["id"],
                ):
                    text += (
                        "\nTravel snapshot "
                        + str(r["seq"])
                        + " · "
                        + r["result"]["status"]
                        + " · "
                        + r["result"]["reason"]
                    )
        self.info.setPlainText(text)

    def explain(self, k):
        a, b, kind = k
        e = self.edges[k]
        return f"{self.name(a)} → {kind} → {self.name(b)}\n{e['origin']} · {e['review']} · {e.get('state', '')}\n{e['reason']}\n{a} → {b}\nRecorded {e['created'] or 'time unavailable'}\nReferences   {', '.join(e['links']) or 'None'}"

    def select(self, key):
        if key in self.edges:
            self.canvas.highlight(key[:2], [key])
            self.show_info(self.explain(key), key, self.edges[key]["links"])
            return
        self.start.setCurrentIndex(self.start.findData(key))
        n = self.nodes[key]
        keys = [k for k in self.canvas.arrows if key in k[:2]]
        neighbors = {x for k in keys for x in k[:2]} - {key}
        self.canvas.highlight(neighbors | {key}, keys)
        reach = set(walk(key, self.canvas.arrows)) - neighbors - {key}
        fields = (n.get("support", "") + "\n" if "support" in n else "") + "\n".join(
            f"{k}    {v}"
            for k, v in n["record"].items()
            if v is not None and v != "" and k not in ("cid", "archive_location")
        )
        self.show_info(
            f"{n.get('support', n.get('state', ''))}   {n['kind']}   /   {n['name']}\nDirect   {', '.join(sorted(map(self.name, neighbors))) or 'None'}\nIndirect   {', '.join(sorted(map(self.name, reach))) or 'None'}\n\n"
            + fields,
            key,
            n["links"],
        )

    def find(self):
        term = self.search.text().casefold().strip()
        matches = [
            k for k in self.canvas.items_by_id if term in (self.name(k) + " " + k).casefold()
        ]
        if not matches:
            self.show_info("No matching visible nodes.")
            return
        key = (
            matches[(matches.index(self.current) + 1) % len(matches)]
            if self.current in matches
            else matches[0]
        )
        self.select(key)
        self.canvas.centerOn(self.canvas.items_by_id[key])

    def finding(self, i):
        if i < 0:
            return
        self.nt.setCurrentIndex(0)
        self.rt.setCurrentIndex(0)
        kind, reason, ids, keys = self.order[i]
        if not keys:
            keys = [k for k in self.edges if k[0] in ids and k[1] in ids]
        self.canvas.highlight(ids, keys)
        self.canvas.fit()
        links = sorted(
            {eid for k in ids for eid in self.nodes[k]["links"]}
            | {eid for k in keys for eid in self.edges[k]["links"]}
        )
        self.show_info(
            kind.upper()
            + "\n"
            + reason
            + "\n"
            + " · ".join(self.name(k) for k in ids)
            + "\n\n"
            + "\n\n".join(self.explain(k) for k in keys),
            links=links,
        )

    def path(self):
        a, b = self.start.currentData(), self.end.currentData()
        if not a or not b:
            return
        self.nt.setCurrentIndex(0)
        self.rt.setCurrentIndex(0)
        keys = shortest(a, b, self.edges, self.directed.isChecked())
        ids = {a, b} | {x for k in keys or [] for x in k[:2]}
        self.canvas.highlight(ids, keys or [])
        self.canvas.fit()
        self.show_info(
            "No path under selected direction."
            if keys is None
            else f"{len(keys)} hops · arrows show stored direction\n\n"
            + "\n\n".join(self.explain(k) for k in keys),
            links=sorted({eid for k in keys or [] for eid in self.edges[k]["links"]}),
        )

    def entity(self, editing=False):
        dlg = GraphEditor(self, entity=self.nodes[self.current]["record"] if editing else None)
        if dlg.exec():
            self.ws.send("save_entity", id=self.current if editing else None, **dlg.values())
        dlg.deleteLater()

    def relate(self):
        dlg = GraphEditor(self, True)
        if dlg.exec():
            self.ws.send("relate", **dlg.values())
        dlg.deleteLater()

    def review_edge(self):
        r = self.edges[self.current]
        state, ok = QInputDialog.getItem(
            self,
            "Review relationship",
            "Review state",
            list(REVIEWS),
            REVIEWS.index(r["review"]),
            False,
        )
        if ok:
            self.ws.send("review_relation", id=r["id"], review=state)

    def support(self):
        names = [self.name(k) + " · " + k for k in self.refs]
        name, ok = QInputDialog.getItem(self, "Supporting files", "Evidence", names, 0, False)
        if ok:
            self.navigate(self.refs[names.index(name)])

    def navigate(self, key=None):
        key = key or self.current
        kind = self.nodes[key]["kind"]
        if kind == "Reconstruction":
            self.ws.choose(next(r for r in self.ws.runs if r["id"] == key))
            return
        if kind == "Event":
            page = self.ws.timeline
            page.reset()
            rows = page.rows
            self.ws.tabs.setCurrentIndex(5)
        else:
            page = self.ws.evidence
            page.search.clear()
            page.kind.setCurrentIndex(0)
            page.review.setCurrentIndex(0)
            rows = page.filtered
            self.ws.tabs.setCurrentIndex(1)
        page.table.selectRow(next(i for i, r in enumerate(rows) if r["id"] == key))
        page.inspect()
