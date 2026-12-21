"""Case editor with explicit UTC offset and unknown-date support."""

from datetime import timedelta, timezone

from PySide6.QtCore import QDateTime, QLocale, Qt, QTimeZone
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDateTimeEdit,
    QDialog,
    QLineEdit,
    QPlainTextEdit,
    QVBoxLayout,
)

from reverse.application.workspace import DOMAINS

from . import theme as t


class Editor(QDialog):
    def __init__(self, parent, row=None):
        super().__init__(parent)
        self.row = row or {}
        title = "Edit investigation" if row else "New investigation"
        self.setWindowTitle(title)
        self.setMinimumWidth(360)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 15, 18, 17)
        layout.addWidget(t.label(title, "title"))
        content, l = t.box(gap=6)
        self.title = QLineEdit(self.row.get("title", ""))
        self.title.setPlaceholderText("Enter a concise title")
        self.domain = QComboBox()
        for k, v in DOMAINS.items():
            self.domain.addItem(v, k)
        self.domain.setCurrentIndex(self.domain.findData(self.row.get("domain", "custom")))
        self.location = QLineEdit(self.row.get("location", ""))
        self.description = QPlainTextEdit(self.row.get("description", ""))
        self.description.setFixedHeight(78)
        self.notes = QPlainTextEdit()
        self.notes.setFixedHeight(63)
        for name, w in [
            ("Investigation title *", self.title),
            ("Domain", self.domain),
            ("Location", self.location),
            ("Description", self.description),
        ]:
            l.addWidget(t.label(name, "muted"))
            l.addWidget(w)
        self.known = QCheckBox("Incident date and time known")
        l.addWidget(self.known)
        time, r = t.box(True)
        self.date = QDateTimeEdit()
        self.date.setTimeZone(QTimeZone.utc())
        self.date.setLocale(QLocale(QLocale.English))
        self.date.setDisplayFormat("dd MMM yyyy  HH:mm:ss")
        original = self.row.get("incident_utc")
        self.date.setDateTime(
            QDateTime.fromString(original, Qt.ISODateWithMs)
            if original
            else QDateTime.currentDateTimeUtc()
        )
        self.zone = QComboBox()
        self.zone.setAccessibleName("Time zone offset")
        for m in range(-720, 841, 15):
            self.zone.addItem(
                f"UTC{'+' if m >= 0 else '-'}{abs(m) // 60:02}:{abs(m) % 60:02}", m
            )
        self.zone.setCurrentIndex(self.zone.findData(0))
        r.addWidget(self.date, 1)
        r.addWidget(self.zone)
        time.setEnabled(False)
        self.known.toggled.connect(time.setEnabled)
        self.known.setChecked(bool(original))
        self.initial = self.date.dateTime()
        l.addWidget(time)
        if not row:
            l.addWidget(t.label("Investigator notes (optional)", "muted"))
            l.addWidget(self.notes)
        l.addStretch()
        layout.addWidget(t.scroll(content), 1)
        self.error = t.label("", "error", True)
        layout.addWidget(self.error)
        footer, f = t.box(True)
        f.addStretch()
        cancel = t.button("Cancel")
        cancel.clicked.connect(self.reject)
        self.save = t.button("Save changes" if row else "Create", "primary")
        self.save.setDefault(True)
        self.save.clicked.connect(self.accept)
        f.addWidget(cancel)
        f.addWidget(self.save)
        layout.addWidget(footer)
        self.resize(510, min(545 if row else 625, parent.height() - 30))

    def accept(self):
        if not self.title.text().strip():
            self.error.setText("Enter an investigation title.")
            self.title.setFocus()
            return
        self.save.setEnabled(False)
        super().accept()

    def values(self):
        stamp = None
        if self.known.isChecked():
            dt = (
                self.date.dateTime()
                .toPython()
                .replace(tzinfo=timezone(timedelta(minutes=self.zone.currentData())))
            )
            stamp = dt.isoformat()
            if (
                self.row.get("incident_utc")
                and self.initial == self.date.dateTime()
                and not self.zone.currentData()
            ):
                stamp = self.row["incident_utc"]
        category = self.domain.currentData()
        if category == self.row.get("domain"):
            category = self.row["category"]
        fields = {
            "title": self.title.text().strip(),
            "description": self.description.toPlainText(),
            "location": self.location.text(),
            "category": category,
            "incident_utc": stamp,
        }
        if not self.row:
            fields["initial_note"] = self.notes.toPlainText()
        return fields
