"""Case list model and adaptive delegate."""

from datetime import datetime

from PySide6.QtCore import QAbstractListModel, QRect, QSize, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QStyle, QStyledItemDelegate

from reverse.application.workspace import DOMAINS

from . import theme as t


def date(value, clock=False):
    if not value:
        return "Unknown"
    return datetime.fromisoformat(value).strftime(
        "%d %b %Y   %H:%M UTC" if clock else "%d %b %Y"
    )


class Cases(QAbstractListModel):
    def __init__(self, parent):
        super().__init__(parent)
        self.rows = []

    def rowCount(self, parent=None):
        return 0 if parent is not None and parent.isValid() else len(self.rows)

    def data(self, index, role=Qt.DisplayRole):
        if index.isValid() and 0 <= index.row() < len(self.rows):
            row = self.rows[index.row()]
            if role == Qt.UserRole:
                return row
            if role in (Qt.DisplayRole, Qt.AccessibleTextRole):
                return f"{row['code']}   {row['title']}   {DOMAINS[row['domain']]}   {date(row['modified'])}"
        return None

    def reset(self, rows):
        self.beginResetModel()
        self.rows = rows
        self.endResetModel()


class Delegate(QStyledItemDelegate):
    def sizeHint(self, option, index):
        return QSize(160, t.ROW if option.widget.width() > 490 else 88)

    def paint(self, p, o, index):
        row = index.data(Qt.UserRole)
        selected = bool(o.state & QStyle.State_Selected)
        hover = bool(o.state & QStyle.State_MouseOver)
        p.save()
        p.setRenderHint(p.RenderHint.Antialiasing)
        rect = o.rect.adjusted(0, 3, -2, -3)
        p.setClipRect(o.rect)
        p.setPen(QColor("#168492" if selected else t.LINE))
        p.setBrush(QColor(t.ACTIVE if selected else "#172638" if hover else t.PANEL))
        p.drawRoundedRect(rect.adjusted(1, 1, -1, -1), 6, 6)
        x = rect.x() + 16
        y = rect.center().y()
        if selected:
            p.fillRect(rect.x() + 1, y - 22, 3, 44, QColor(t.CYAN))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#114859" if selected else "#1c3042"))
        p.drawRoundedRect(QRect(x, y - 21, 42, 42), 6, 6)
        t.icon(row["domain"], t.CYAN if selected else "#87cadd").paint(
            p, QRect(x + 9, y - 12, 24, 24)
        )
        x += 56
        compact = rect.width() < 430
        end = rect.right() - 14
        if compact:
            y -= 9

        def write(x, y, w, text, color, size=13, bold=False, align=Qt.AlignLeft):
            p.setFont(t.font(size, bold))
            p.setPen(QColor(color))
            p.drawText(
                QRect(x, y, w, 24),
                align | Qt.AlignVCenter,
                p.fontMetrics().elidedText(text, Qt.ElideRight, max(0, w)),
            )

        write(x, y - 24, end - x - (0 if compact else 120), row["title"], t.WHITE, 16, True)
        write(x, y + 1, 64, row["code"], t.CYAN if selected else t.MUTED, 12, True)
        write(x + 62, y + 1, end - x - 62, "·   " + DOMAINS[row["domain"]], t.MUTED, 12)
        if not compact:
            write(
                end - 118, y - 23, 118, date(row["modified"]), t.MUTED, 12, False, Qt.AlignRight
            )
            t.icon("right", t.CYAN if selected else t.MUTED).paint(
                p, QRect(end - 14, y + 5, 15, 15)
            )
        else:
            write(x, y + 20, end - x, "Modified " + date(row["modified"]), t.MUTED, 11)
        p.restore()
