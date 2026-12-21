"""Local scene items for directed, inspectable relationships."""

from collections import defaultdict
from math import cos, hypot, pi, sin

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFontMetrics,
    QPainter,
    QPainterPath,
    QPainterPathStroker,
    QPen,
    QPolygonF,
)
from PySide6.QtWidgets import (
    QGraphicsPathItem,
    QGraphicsPolygonItem,
    QGraphicsRectItem,
    QGraphicsScene,
    QGraphicsSimpleTextItem,
    QGraphicsView,
)

from reverse.domain.graph import TYPES

from . import theme as t

COLORS = dict(
    zip(
        TYPES,
        [
            "#38dcee",
            "#8dabff",
            "#f5b86e",
            "#99d696",
            "#66ddb2",
            "#b9a0fc",
            "#ed98ba",
            "#ff9880",
            "#e5efff",
        ],
        strict=True,
    )
)
SHAPES = "▤●◆■⬟▲⬢✦◎"


def layout(nodes, edges):
    columns = defaultdict(list)
    adj = defaultdict(set)
    for a, b, _ in edges:
        adj[a].add(b)
        adj[b].add(a)
    for key, n in nodes.items():
        col = {
            "Evidence": 1,
            "Event": 2,
            "Device": 0,
            "Person": 0,
            "Organization": 0,
            "Reconstruction": 0,
        }.get(n["kind"], 3)
        if (
            col == 1
            and adj[key]
            and all(nodes[j]["kind"] in ("Object", "Location") for j in adj[key])
        ):
            col = 2
        columns[col].append(key)
    pos = {}
    for col in (2, 1, 0, 3):
        keys = columns[col]

        def center(k):
            ys = [pos[j][1] for j in adj[k] if j in pos]
            return sum(ys) / len(ys) if ys else 9999

        if col == 2:
            keys.sort(
                key=lambda k: (nodes[k]["record"].get("identity") or "", nodes[k]["name"])
            )
        else:
            keys.sort(key=lambda k: (nodes[k]["kind"] == "Reconstruction", center(k)))
        if col == 2:
            extras = [k for k in keys if nodes[k]["kind"] == "Evidence"]
            keys = extras[::2] + [k for k in keys if k not in extras] + extras[1::2]
        if col == 1:
            detached = [k for k in keys if center(k) == 9999]
            keys = [k for k in keys if k not in detached]
            keys = detached[::2] + keys + detached[1::2]
        for i, k in enumerate(keys):
            y = (i - (len(keys) - 1) / 2) * 132
            if col == 0 and nodes[k]["kind"] != "Reconstruction" and center(k) != 9999:
                y = center(k)
            while any(px == col * 370 and abs(py - y) < 101 for px, py in pos.values()):
                y += 108
            pos[k] = (col * 370, y)
    return pos


class Node(QGraphicsPathItem):
    def __init__(self, canvas, key, n, pos):
        super().__init__()
        self.canvas = canvas
        self.key = key
        self.state = n.get("state")
        self.color = {
            "Compromised": "#ff6273",
            "Excluded": "#939ca9",
            "Pending": "#ffc467",
            "Verified": "#4ade80",
            "Disputed": "#ff9565",
            "Reviewed": "#57d7dd",
        }.get(self.state, COLORS[n["kind"]])
        path = QPainterPath()
        shape = TYPES.index(n["kind"])
        if shape in (0, 3, 5, 6, 7, 8):
            cut = {0: 8, 3: 0, 5: 18, 6: 12, 7: 22, 8: 5}[shape]
            path.addPolygon(
                QPolygonF(
                    [
                        QPointF(x, y)
                        for x, y in [
                            (-96 + cut, -30),
                            (96 - cut, -30),
                            (96, 0 if shape == 7 else -30 + cut),
                            (96, 0 if shape == 7 else 30 - cut),
                            (96 - cut, 30),
                            (-96 + cut, 30),
                            (-96, 30 - cut),
                            (-96, -30 + cut),
                        ]
                    ]
                )
            )
            path.closeSubpath()
        else:
            path.addRoundedRect(
                QRectF(-96, -30, 192, 60), [0, 15, 29, 0, 5][shape], [0, 15, 29, 0, 5][shape]
            )
        self.setPath(path)
        self.setPos(*pos)
        self.setZValue(3)
        self.setFlag(self.GraphicsItemFlag.ItemIsMovable, canvas.page.ws.active)
        self.setFlag(self.GraphicsItemFlag.ItemSendsGeometryChanges)
        self.setCursor(Qt.OpenHandCursor)
        self.mark(False)
        for y, text, color, size in [
            (
                -23,
                SHAPES[TYPES.index(n["kind"])] + "  " + (self.state or n["kind"]).upper(),
                self.color,
                12,
            ),
            (0, n["name"], "#f4f9ff", 15),
        ]:
            f = t.font(size, True)
            label = QGraphicsSimpleTextItem(
                QFontMetrics(f).elidedText(text, Qt.ElideRight, 158), self
            )
            label.setFont(f)
            label.setBrush(QColor(color))
            label.setPos(-79, y)
            label.setAcceptedMouseButtons(Qt.NoButton)

    def mark(self, on):
        self.setPen(
            QPen(
                QColor(self.color if on or self.state == "Compromised" else "#36536d"),
                3 if on else 1.4,
            )
        )
        self.setBrush(QColor("#193954" if on else "#122437"))

    def itemChange(self, change, value):
        if change == self.GraphicsItemChange.ItemPositionHasChanged and self.scene():
            self.canvas.route()
        return super().itemChange(change, value)

    def mousePressEvent(self, event):
        self.start = self.pos()
        self.canvas.page.select(self.key)
        super().mousePressEvent(event)
        event.accept()

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        if self.pos() != self.start:
            page = self.canvas.page
            page.data["positions"][self.key] = (self.x(), self.y())
            page.ws.host.move_node.emit(page.ws.row["code"], self.key, self.x(), self.y())


class Arrow(QGraphicsPathItem):
    def __init__(self, canvas, key, index):
        super().__init__()
        self.canvas = canvas
        self.key = key
        self.index = index
        self.head = QGraphicsPolygonItem(self)
        self.box = QGraphicsRectItem(self)
        self.box.setPen(QPen(Qt.NoPen))
        self.box.setBrush(QColor("#0a1524"))
        self.text = QGraphicsSimpleTextItem(key[2], self.box)
        self.text.setFont(t.font(13, True))
        self.box.setRect(self.text.boundingRect().adjusted(-4, -2, 4, 2))
        for child in (self.head, self.box, self.text):
            child.setAcceptedMouseButtons(Qt.NoButton)
        self.setCursor(Qt.PointingHandCursor)
        self.mark(False)

    def mark(self, on):
        color = QColor(
            "#ff777e" if self.key[2] == "Contradicts" else "#46e6ff" if on else "#7290ae"
        )
        state = self.canvas.page.data["edges"][self.key].get("state")
        if self.key[2] == "Supports" and state == "Pending":
            color = QColor("#ffbf58")
        if state in (
            "Compromised",
            "Excluded",
            "Disputed",
            "Verified support",
            "Reviewed documentary support",
        ):
            color = QColor(
                {
                    "Compromised": "#ff6273",
                    "Excluded": "#858f9f",
                    "Disputed": "#ff9565",
                    "Verified support": "#4ade80",
                    "Reviewed documentary support": "#57d7dd",
                }[state]
            )
        self.setZValue(2 if on else 1)
        pen = QPen(color, 2.7 if on else 1.6)
        if "Analyst" in self.canvas.page.data["edges"][self.key]["origin"]:
            pen.setStyle(Qt.DashLine)
        self.setPen(pen)
        self.head.setPen(QPen(Qt.NoPen))
        self.head.setBrush(color)
        self.text.setBrush(color if on or self.key[2] == "Contradicts" else QColor("#b4c7de"))

    def mousePressEvent(self, event):
        self.canvas.page.select(self.key)
        event.accept()

    def shape(self):
        stroke = QPainterPathStroker()
        stroke.setWidth(13)
        result = stroke.createStroke(self.path())
        if hasattr(self, "box"):
            result.addRect(self.box.rect().translated(self.box.pos()))
        return result

    def route(self, occupied):
        a, b = (self.canvas.items_by_id[k].pos() for k in self.key[:2])
        d = b - a
        if hypot(d.x(), d.y()) < 1:
            return
        mid = (a + b) * 0.5
        offset = self.index * 58
        if abs(d.x()) < 110:
            side = 1 if a.x() > 850 else -1
            offset = (312 + self.index * 118) * side * (-1 if d.y() > 0 else 1)
        if abs(d.x()) > 480:
            offset += 180 if a.y() >= b.y() else -180
        control = mid + QPointF(-d.y(), d.x()) * (offset / max(1, hypot(d.x(), d.y())))

        def boundary(p):
            v = control - p
            return p + v / max(1, abs(v.x()) / 98, abs(v.y()) / 32)

        end = boundary(b)
        path = QPainterPath(boundary(a))
        path.quadTo(control, end)
        self.setPath(path)
        angle = -path.angleAtPercent(1) * pi / 180
        self.head.setPolygon(
            QPolygonF(
                [
                    end,
                    *[
                        end - QPointF(cos(angle + s), sin(angle + s)) * 12
                        for s in (-0.43, 0.43)
                    ],
                ]
            )
        )
        rect = self.box.rect()
        for f in (0.5, 0.34, 0.66, 0.21, 0.79, 0.12, 0.88):
            p = path.pointAtPercent(f) - rect.center()
            candidate = rect.translated(p)
            if not any(candidate.intersects(other) for other in occupied):
                break
        else:
            p = path.pointAtPercent(0.5) - rect.center()
            for i in range(1, 13):
                candidate = rect.translated(p + QPointF(0, (-1) ** i * ((i + 1) // 2) * 23))
                if not any(candidate.intersects(other) for other in occupied):
                    p = candidate.topLeft() - rect.topLeft()
                    break
        self.box.setPos(p)
        occupied.append(candidate)


class Canvas(QGraphicsView):
    def __init__(self, page):
        super().__init__()
        self.page = page
        self.setScene(QGraphicsScene(self))
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setBackgroundBrush(QBrush(QColor("#091421")))
        self.setRenderHint(QPainter.Antialiasing)
        self.setDragMode(QGraphicsView.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.items_by_id = {}
        self.arrows = {}

    def wheelEvent(self, event):
        ratio = 1.16 if event.angleDelta().y() > 0 else 1 / 1.16
        self.scale(ratio, ratio)

    def draw_graph(self, nodes, edges):
        self.scene().clear()
        self.items_by_id = {}
        self.arrows = {}
        pos = layout(nodes, edges)
        pos.update(self.page.data["positions"])
        for k, n in nodes.items():
            item = Node(self, k, n, pos[k])
            self.items_by_id[k] = item
            self.scene().addItem(item)
        counts = defaultdict(int)
        for k in edges:
            pair = frozenset(k[:2])
            item = Arrow(self, k, counts[pair])
            counts[pair] += 1
            self.arrows[k] = item
            self.scene().addItem(item)
        self.route()
        self.fit()

    def route(self):
        occupied = [n.sceneBoundingRect() for n in self.items_by_id.values()]
        for arrow in self.arrows.values():
            arrow.route(occupied)

    def fit(self):
        if self.items_by_id:
            rect = self.scene().itemsBoundingRect().adjusted(-26, -35, 26, 35)
            self.setSceneRect(rect.adjusted(-500, -500, 500, 500))
            self.fitInView(rect, Qt.KeepAspectRatio)
            if self.transform().m11() > 1.3:
                self.resetTransform()

    def showEvent(self, event):
        super().showEvent(event)
        self.fit()

    def highlight(self, nodes, edges):
        for k, item in self.items_by_id.items():
            item.mark(k in nodes)
        for k, item in self.arrows.items():
            item.mark(k in edges)
