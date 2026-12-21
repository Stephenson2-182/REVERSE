"""Virtual scientific tables."""

from PySide6.QtCore import QAbstractTableModel, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QComboBox, QTableView

from . import theme as t


def combo(items):
    c = QComboBox()
    c.addItems(list(items))
    c.setMinimumContentsLength(3)
    c.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
    return c


def button(text, fn, primary=False):
    b = t.button(text, "primary" if primary else "")
    b.clicked.connect(lambda: fn())
    return b


def line(*widgets):
    w, l = t.box(True, gap=6)
    for a in widgets:
        l.addWidget(a)
    return w


class Rows(QAbstractTableModel):
    def __init__(self, headers, rows):
        super().__init__()
        self.headers = headers.split("|")
        self.rows = rows

    def rowCount(self, parent=None):
        return len(self.rows)

    def columnCount(self, parent=None):
        return len(self.headers)

    def headerData(self, i, o, role):
        if role == Qt.DisplayRole and o == Qt.Horizontal:
            return self.headers[i]

    def data(self, index, role):
        if index.isValid() and role in (Qt.DisplayRole, Qt.ForegroundRole):
            value = self.rows[index.row()][index.column()]
            if role == Qt.DisplayRole:
                return f"{value:.8g}" if isinstance(value, float) else str(value)
            if value in ("verified", "ready", "success"):
                return QColor(t.GREEN)
            if value in ("failed", "conflict", "inconsistent"):
                return QColor("#ff6878")
            if value in ("pending", "duplicate", "excluded"):
                return QColor("#ffc46b")
        return None


class Table(QTableView):
    def __init__(self, headers, rows=()):
        super().__init__()
        self.grid = Rows(headers, rows)
        self.setModel(self.grid)
        self.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QTableView.SelectionMode.SingleSelection)
        self.verticalHeader().hide()
        self.setShowGrid(False)
        self.setAlternatingRowColors(True)
        self.horizontalHeader().setStretchLastSection(True)
        self.horizontalHeader().setResizeContentsPrecision(40)
        self.setHorizontalScrollMode(QTableView.ScrollMode.ScrollPerPixel)
        self.fill(rows)

    def fill(self, rows):
        self.grid.beginResetModel()
        self.grid.rows = rows
        self.grid.endResetModel()
        self.resizeColumnsToContents()
        for i in range(len(self.grid.headers)):
            self.setColumnWidth(i, self.columnWidth(i) + 15)
        if rows:
            self.selectRow(0)
