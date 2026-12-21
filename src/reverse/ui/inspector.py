"""Display domain diagrams separately from case evidence."""

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QSizePolicy, QStackedWidget, QVBoxLayout, QWidget

from reverse.application.workspace import DOMAINS

from . import theme as t
from .model import date


class Drawing(QWidget):
    def __init__(self):
        super().__init__()
        self.svg = QSvgRenderer(self)
        self.setToolTip("Domain illustration only. Not evidence or a reconstruction.")
        self.setAccessibleName("Decorative domain illustration")
        self.setFixedHeight(192)

    def load(self, name):
        self.svg.load(str(t.ASSETS / f"preview_{name}.svg"))
        self.update()

    def resizeEvent(self, event):
        self.setFixedHeight(max(122, min(245, int(self.width() * 0.49))))

    def paintEvent(self, event):
        p = QPainter(self)
        w, h = self.width(), self.height()
        p.fillRect(self.rect(), QColor("#091a2b"))
        for step, color in [(16, "#102b41"), (80, "#15394f")]:
            p.setPen(QColor(color))
            for x in range(0, w, step):
                p.drawLine(x, 0, x, h)
            for y in range(0, h, step):
                p.drawLine(0, y, w, y)
        p.setRenderHint(QPainter.Antialiasing)
        self.svg.render(p, QRectF(0, 0, w, h))
        p.setPen(QColor("#5291a5"))
        for x, i in [(10, 1), (w - 11, -1)]:
            for y, j in [(10, 1), (h - 11, -1)]:
                p.drawLine(x, y, x + 9 * i, y)
                p.drawLine(x, y, x, y + 9 * j)
        p.end()


def divider():
    line = t.label("", "divider")
    line.setFixedHeight(1)
    return line


class Inspector(QStackedWidget):
    opened = Signal()
    menu = Signal()

    def __init__(self):
        super().__init__()
        self.setMinimumWidth(260)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Expanding)
        blank = t.label("Select an investigation to preview it.", "muted", True)
        blank.setAlignment(Qt.AlignCenter)
        self.addWidget(blank)
        content, l = t.box(False, 18, 13)
        content.setObjectName("inspect")
        header, h = t.box(True)
        h.addWidget(t.label("CASE PREVIEW", "caption"))
        h.addStretch()
        self.more = t.button("", "bare", "more")
        self.more.setAccessibleName("Case actions")
        self.more.clicked.connect(self.menu)
        h.addWidget(self.more)
        l.addWidget(header)
        self.drawing = Drawing()
        l.addWidget(self.drawing)
        identity, b = t.box(True)
        self.code = t.label("", "code")
        self.state = t.label("", "good")
        b.addWidget(self.code)
        b.addStretch()
        b.addWidget(self.state)
        l.addWidget(identity)
        self.title = t.label("", "title", True)
        l.addWidget(self.title)
        l.addWidget(divider())
        self.fields = []
        for glyph, name in [
            ("cases", "Domain"),
            ("pin", "Location"),
            ("date", "Incident"),
            ("file", "Evidence"),
        ]:
            row, r = t.box(True, gap=8)
            image = t.label()
            image.setPixmap(t.icon(glyph).pixmap(17, 17))
            r.addWidget(image)
            key = t.label(name, "muted")
            key.setFixedWidth(61)
            r.addWidget(key)
            value = t.label("", "", True)
            value.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            r.addWidget(value, 1)
            self.fields.append(value)
            l.addWidget(row)
        l.addWidget(divider())
        l.addWidget(t.label("DESCRIPTION", "caption"))
        self.description = t.label("", "muted", True)
        l.addWidget(self.description)
        l.addStretch()
        self.open = t.button("Open case   →", "primary")
        self.open.clicked.connect(self.opened)
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        self.area = t.scroll(content)
        layout.addWidget(self.area, 1)
        footer, f = t.box(True, 18)
        f.addWidget(self.open)
        layout.addWidget(footer)
        self.addWidget(panel)

    def show_row(self, row):
        self.setCurrentIndex(int(bool(row)))
        if not row:
            return
        self.area.verticalScrollBar().setValue(0)
        self.drawing.load(row["domain"])
        self.title.setText(row["title"])
        self.code.setText(row["code"])
        active = row["status"] == "open"
        self.state.setText("●   Open" if active else "●   Archived")
        self.state.setStyleSheet("color:" + (t.GREEN if active else t.MUTED))
        self.description.setText(row["description"] or "No description recorded.")
        for label, text in zip(
            self.fields,
            [
                DOMAINS[row["domain"]],
                row["location"] or "Unknown",
                date(row["incident_utc"]),
                str(len(row["evidence"])),
            ],
            strict=True,
        ):
            label.setText(text)
