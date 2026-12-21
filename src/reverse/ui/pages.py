"""Overview and settings use metadata only."""

import platform

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QPlainTextEdit, QSizePolicy, QVBoxLayout, QWidget

from reverse import __version__

from . import theme as t
from .inspector import divider
from .model import date


def field(layout, key, value):
    row, h = t.box(True, gap=15)
    name = t.label(key, "muted", True)
    name.setFixedWidth(145)
    h.addWidget(name)
    v = t.label(str(value), "", True)
    v.setTextInteractionFlags(Qt.TextSelectableByMouse)
    h.addWidget(v, 1)
    layout.addWidget(row)
    return v


def section(layout, title):
    layout.addSpacing(6)
    layout.addWidget(divider())
    layout.addWidget(t.label(title, "caption"))


class Settings(QWidget):
    reset = Signal()

    def __init__(self):
        super().__init__()
        content, v = t.box(False, t.PAD, 17)
        v.addWidget(t.label("Settings", "heading"))
        section(v, "APPLICATION")
        field(v, "REVERSE", __version__)
        field(v, "Python", platform.python_version())
        field(v, "Scientific engine", "Available · Constant velocity, aviation only")
        field(v, "Operating mode", "Offline · Local processing")
        self.location = field(v, "Database", "Connecting…")
        section(v, "APPEARANCE")
        field(v, "Interface theme", "Dark · Cyan / Segoe UI")
        self.defaults = t.button("Restore default window layout")
        self.defaults.clicked.connect(self.reset)
        v.addWidget(self.defaults, 0, Qt.AlignLeft)
        v.addStretch()
        QVBoxLayout(self).addWidget(t.scroll(content))


class Overview(QWidget):
    back = Signal()
    edit = Signal()
    archive = Signal()
    note = Signal(str)

    def __init__(self):
        super().__init__()
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Expanding)
        main = QVBoxLayout(self)
        main.setContentsMargins(t.PAD, 12, t.PAD, 12)
        header, h = t.box(True)
        self.go = t.button(" Investigations", "bare", "back")
        self.go.clicked.connect(self.back)
        self.edit_button = t.button("Edit investigation")
        self.edit_button.clicked.connect(self.edit)
        self.archive_button = t.button("Archive")
        self.archive_button.clicked.connect(self.archive)
        h.addWidget(self.go)
        self.banner = t.label("", "code", True)
        h.addWidget(self.banner, 1)
        h.addWidget(self.archive_button)
        h.addWidget(self.edit_button)
        main.addWidget(header)
        self.scroll = t.scroll(QWidget())
        self.main = main

    def display(self, row):
        active = row["status"] == "open"
        self.go.setText(" Investigations" if active else " Archived")
        self.edit_button.setVisible(active)
        self.archive_button.setText("Archive" if active else "Restore")
        content, v = t.box(False, 6, 11)
        history = row["history"]
        ev = row["evidence"]
        v.addWidget(
            t.label(
                f"{len(ev)} evidence files     /     {sum(e['count'] for e in ev)} measurements     /     {len(history)} completed run{'s' if len(history) != 1 else ''}     /     {sum(e.get('state', e['review']).lower() == 'pending' for e in ev)} pending review",
                "code",
                True,
            )
        )
        if "samples" in row:
            from reverse.application.summary import summary

            for (q, a), idx in zip(summary(row).items(), [1, 2, 5, 7, 7], strict=True):
                go = t.button(q + "   →")
                go.clicked.connect(lambda _, i=idx: self.tabs.setCurrentIndex(i))
                v.addWidget(go)
                v.addWidget(t.label(a, "muted", True))
            if row["evaluations"]:
                e = row["evaluations"][0]
                field(
                    v,
                    "Latest evaluation",
                    f"{e['kind'].title()} · #{e['seq']} · {e['created'][:19]}",
                )
        if history:
            last = history[-1]
            origin = last["origin"]
            field(
                v,
                "Latest result",
                (
                    "Legacy · unknown domain"
                    if not origin
                    else ("Previous domain · " if origin != row["domain"] else "") + origin
                )
                + "   /   "
                + last["status"]
                + (" · historical replay" if last["replay_of"] else ""),
            )
        elif "samples" not in row:
            field(v, "Latest result", "Open a case to inspect analyses")
        v.addWidget(self.actions())
        field(v, "Incident location", row["location"] or "Unknown")
        field(v, "Incident time", date(row["incident_utc"], True))
        field(v, "Last modified", date(row["modified"], True))
        field(v, "Description", row["description"] or "No description recorded.")
        section(v, "INVESTIGATOR NOTES")
        for item in row["notes"]:
            field(v, date(item["at"], True), item["body"])
        if active:
            self.input = QPlainTextEdit()
            self.input.setPlaceholderText("Add a note to the investigation")
            self.input.setFixedHeight(68)
            self.submit = t.button("Add note")
            self.submit.setEnabled(False)
            self.input.textChanged.connect(
                lambda: self.submit.setEnabled(bool(self.input.toPlainText().strip()))
            )
            self.submit.clicked.connect(
                lambda: self.note.emit(self.input.toPlainText().strip())
            )
            v.addWidget(self.input)
            v.addWidget(self.submit, 0, Qt.AlignRight)
        section(v, "LATEST ACTIVITY")
        for item in row["activity"]:
            field(v, date(item["at"], True), item["event"].replace("_", " ").capitalize())
        v.addStretch()
        self.scroll.setWidget(content)
        self.scroll.verticalScrollBar().setValue(0)
