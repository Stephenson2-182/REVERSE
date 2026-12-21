"""Shared desktop design tokens, SVG loading and layout helpers."""

from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QFont, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

BASE = Path(__file__).parent
ASSETS = BASE / "assets"
BG = "#0b1120"
NAV = "#0d1520"
PANEL = "#131d2e"
ACTIVE = "#12384b"
CYAN = "#00ddf5"
WHITE = "#f1f5f9"
MUTED = "#a8b7cb"
LINE = "#29394b"
GREEN = "#4ade80"
AMBER = "#f59e0b"
RED = "#ef4444"
FONT = "Segoe UI"
PAD = 24
ROW = 87


def sheet():
    text = (BASE / "dark.qss").read_text()
    for name in (
        "BG",
        "NAV",
        "PANEL",
        "ACTIVE",
        "CYAN",
        "WHITE",
        "MUTED",
        "LINE",
        "GREEN",
        "AMBER",
        "RED",
        "FONT",
        "ASSETS",
    ):
        text = text.replace("@" + name, str(globals()[name]).replace(chr(92), "/"))
    return text


def font(size=14, bold=False):
    f = QFont(FONT)
    f.setPixelSize(size)
    if bold:
        f.setWeight(QFont.Weight.DemiBold)
    return f


@lru_cache(maxsize=96)
def icon(name, color=MUTED):
    raw = (ASSETS / (name + ".svg")).read_text().replace("#a8b7cb", color)
    pix = QPixmap(72, 72)
    pix.fill(Qt.transparent)
    painter = QPainter(pix)
    QSvgRenderer(raw.encode()).render(painter, QRectF(0, 0, 72, 72))
    painter.end()
    return QIcon(pix)


def label(text="", role="", wrap=False):
    w = QLabel()
    w.setTextFormat(Qt.PlainText)
    w.setText(text)
    w.setWordWrap(wrap)
    w.setObjectName(role)
    return w


def button(text, role="", glyph=None):
    w = QPushButton(text)
    w.setObjectName(role)
    w.setCursor(Qt.PointingHandCursor)
    if glyph:
        w.setIcon(icon(glyph, BG if role == "primary" else MUTED))
    return w


def box(horizontal=False, pad=0, gap=10):
    w = QWidget()
    layout = (QHBoxLayout if horizontal else QVBoxLayout)(w)
    layout.setContentsMargins(pad, pad, pad, pad)
    layout.setSpacing(gap)
    return w, layout


def scroll(widget):
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setWidget(widget)
    area.setFrameShape(QScrollArea.NoFrame)
    return area
