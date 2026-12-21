"""Native three-pane investigation browser."""

from PySide6.QtCore import QSettings, QSize, Qt, QThread, Signal, Slot
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QLineEdit,
    QListView,
    QMainWindow,
    QMenu,
    QMessageBox,
    QProgressBar,
    QSizePolicy,
    QSplitter,
    QStackedWidget,
)

from reverse import __version__
from reverse.application.workspace import DOMAINS

from . import theme as t
from .controller import Worker
from .dialog import Editor
from .inspector import Inspector, divider
from .model import Cases, Delegate
from .pages import Settings
from .workspace import Workspace


class Window(QMainWindow):
    move_node = Signal(str, str, float, float)
    request = Signal(str, str, object)
    shutdown = Signal()

    def __init__(self, path=None, demo=False, prefs=None):
        super().__init__()
        self.demo = demo
        self.prefs = (
            prefs
            if prefs is not None
            else QSettings("REVERSE", "Demo" if demo else "Workspace")
        )
        self.setWindowTitle(
            "REVERSE   /   Investigation workspace" + ("   —   DEMO MODE" if demo else "")
        )
        from PySide6.QtGui import QIcon

        self.setWindowIcon(QIcon(str(t.ASSETS / "reverse.ico")))
        self.setMinimumSize(840, 430)
        self.rows = []
        self.current = None
        self.archived = False
        self.busy = False
        self.closing = False
        self.root = QSplitter()
        self.root.setChildrenCollapsible(False)
        self.root.setHandleWidth(1)
        self.setCentralWidget(self.root)
        self.build_rail()
        self.stack = QStackedWidget()
        self.stack.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Expanding)
        self.stack.setMinimumWidth(620)
        self.root.addWidget(self.stack)
        self.build_browser()
        self.details = Workspace(self)
        self.after_save = None
        self.progress = QProgressBar(self)
        self.progress.setRange(0, 0)
        self.progress.setFixedHeight(4)
        self.progress.hide()
        self.settings = Settings()
        self.stack.addWidget(self.details)
        self.stack.addWidget(self.settings)
        self.details.back.connect(self.home)
        self.details.edit.connect(lambda: self.editor(True))
        self.details.archive.connect(self.archive)
        self.details.note.connect(
            lambda body: self.send("note", self.current["code"], {"body": body})
        )
        self.settings.reset.connect(self.defaults)
        self.defaults()
        for key, restore in [
            ("geometry", self.restoreGeometry),
            ("columns", self.root.restoreState),
            ("panes", self.panes.restoreState),
        ]:
            value = self.prefs.value(key)
            if value:
                restore(value)
        self.thread_db = QThread(self)
        self.worker = Worker(path, demo)
        self.worker.moveToThread(self.thread_db)
        self.move_node.connect(self.worker.move_node)
        self.worker.move_failed.connect(
            lambda msg: QMessageBox.warning(self, "Position not saved", msg)
        )
        self.request.connect(self.worker.perform)
        self.shutdown.connect(self.worker.finish)
        self.worker.completed.connect(self.loaded)
        self.worker.failed.connect(self.failed)
        self.worker.previewed.connect(self.previewed)
        self.thread_db.finished.connect(self.worker.deleteLater)
        self.thread_db.finished.connect(self.close)
        self.thread_db.start()
        self.navigate(0)
        self.send("load")

    def build_rail(self):
        rail, v = t.box(False, 12, 8)
        rail.setObjectName("rail")
        rail.setMinimumWidth(163)
        rail.setMaximumWidth(355)
        brand, h = t.box(True, 3, 8)
        logo = t.label()
        logo.setPixmap(t.icon("logo", t.CYAN).pixmap(34, 34))
        h.addWidget(logo)
        h.addWidget(t.label("REVERSE", "brand"), 1)
        v.addSpacing(6)
        v.addWidget(brand)
        if self.demo:
            demo = t.label("DEMO MODE", "demo")
            demo.setAlignment(Qt.AlignCenter)
            v.addWidget(demo)
        v.addSpacing(16)
        v.addWidget(t.label("  WORKSPACE", "caption"))
        self.nav = []
        for i, (text, glyph) in enumerate(
            [("Investigations", "cases"), ("Archived", "archive"), ("Settings", "settings")]
        ):
            b = t.button("  " + text, "", glyph)
            b.setIconSize(QSize(18, 18))
            b.setCheckable(True)
            b.clicked.connect(lambda _, k=i: self.navigate(k))
            self.nav.append(b)
            v.addWidget(b)
        v.addStretch()
        self.connected = t.label("  Connecting…", "muted")
        v.addWidget(divider())
        v.addSpacing(6)
        v.addWidget(self.connected)
        v.addWidget(t.label("  Offline mode", "muted"))
        v.addSpacing(5)
        v.addWidget(t.label("  REVERSE   v" + __version__, "muted"))
        self.root.addWidget(rail)

    def build_browser(self):
        self.panes = QSplitter()
        self.panes.setChildrenCollapsible(False)
        self.panes.setHandleWidth(1)
        self.stack.addWidget(self.panes)
        center, l = t.box(False, 20, 13)
        center.setMinimumWidth(321)
        center.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Expanding)
        self.panes.addWidget(center)
        header, h = t.box(True)
        self.heading = t.label("Investigations", "heading")
        h.addWidget(self.heading, 1)
        self.new = t.button(" New case", "primary", "plus")
        self.new.clicked.connect(lambda: self.editor(False))
        h.addWidget(self.new)
        l.addWidget(header)
        self.tools, r = t.box(True, gap=8)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search cases")
        self.search.setClearButtonEnabled(True)
        self.search.addAction(t.icon("search"), QLineEdit.LeadingPosition)
        self.search.textChanged.connect(self.refresh)
        self.search.setMinimumWidth(70)
        r.addWidget(self.search, 1)
        self.domain = QComboBox()
        self.domain.addItem("All domains", "")
        for k, name in DOMAINS.items():
            self.domain.addItem(name, k)
        self.domain.setAccessibleName("Domain filter")
        self.domain.setMinimumContentsLength(8)
        self.domain.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.domain.currentIndexChanged.connect(self.refresh)
        r.addWidget(self.domain)
        l.addWidget(self.tools)
        bar, b = t.box(True)
        self.count = t.label("", "caption")
        b.addWidget(self.count, 1)
        self.sort = t.button(" Case ID", "bare", "sort")
        self.order = "Case ID"
        self.sort.clicked.connect(self.sort_menu)
        b.addWidget(self.sort)
        l.addWidget(bar)
        self.view = QListView()
        self.view.setMouseTracking(True)
        self.view.setUniformItemSizes(True)
        self.view.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.view.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.model = Cases(self.view)
        self.view.setModel(self.model)
        self.view.setItemDelegate(Delegate(self.view))
        self.view.selectionModel().currentChanged.connect(self.selected)
        self.view.doubleClicked.connect(self.open_current)
        self.view.activated.connect(self.open_current)
        self.view.setContextMenuPolicy(Qt.CustomContextMenu)
        self.view.customContextMenuRequested.connect(self.context)
        self.empty = t.label("Loading investigations…", "muted", True)
        self.empty.setAlignment(Qt.AlignCenter)
        l.addWidget(self.view, 1)
        l.addWidget(self.empty, 1)
        self.inspector = Inspector()
        self.inspector.opened.connect(self.open_current)
        self.inspector.menu.connect(
            lambda: self.actions(
                self.inspector.more.mapToGlobal(self.inspector.more.rect().bottomLeft())
            )
        )
        self.panes.addWidget(self.inspector)
        self.panes.splitterMoved.connect(self.adapt)

    def adapt(self, *_):
        w = self.tools.width()
        self.domain.setFixedWidth(200 if w > 490 else 148)
        self.heading.setStyleSheet("font-size:20px;font-weight:600" if w < 375 else "")
        self.new.setText(" New" if w < 355 else " New case")

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "tools"):
            self.adapt()

    def defaults(self):
        if self.isMaximized():
            self.showNormal()
        rect = self.screen().availableGeometry()
        self.resize(min(1500, int(rect.width() * 0.94)), min(940, int(rect.height() * 0.91)))
        self.move(rect.center() - self.rect().center())
        self.root.setSizes([int(0.16 * self.width()), int(0.84 * self.width())])
        self.panes.setSizes([int(0.52 * self.width()), int(0.32 * self.width())])

    def send(self, action, code="", data=None):
        if self.busy:
            return
        self.action = action
        self.progress.setGeometry(0, 0, self.width(), 4)
        self.progress.show()
        self.progress.raise_()
        self.busy = True
        self.root.setEnabled(False)
        self.request.emit(action, code, data or {})

    @Slot(object, str, str)
    def loaded(self, rows, target, path):
        self.busy = False
        self.progress.hide()
        self.root.setEnabled(True)
        self.rows = rows
        self.settings.location.setText(path)
        self.connected.setText("  ●   Local database")
        self.connected.setStyleSheet("color:" + t.GREEN)
        self.refresh(target)
        if self.stack.currentWidget() == self.details:
            if self.current and self.current["code"] == target:
                if self.action == "assess" and self.current.get("evaluations"):
                    last = self.current["evaluations"][0]
                    if last["kind"] == "hypotheses" and not last["inputs"].get("replay_of"):
                        self.details.drafts.pop(self.current["id"], None)
                self.details.display(self.current)
            else:
                self.home()

        if self.after_save:
            callback, self.after_save = self.after_save, None
            callback()

    @Slot(object)
    def previewed(self, result):
        self.busy = False
        self.progress.hide()
        self.root.setEnabled(True)
        if self.details.dialog:
            self.details.dialog.ready(result)

    def guard(self, callback):
        if self.stack.currentWidget() != self.details or not self.details.draft().strip():
            return True
        choice = QMessageBox.question(
            self,
            "Unsaved investigator note",
            "Save your note before continuing?",
            QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel,
            QMessageBox.Cancel,
        )
        if choice == QMessageBox.Discard:
            self.details.input.clear()
            return True
        if choice == QMessageBox.Save:
            self.after_save = callback
            self.details.submit.click()
        return False

    @Slot(str)
    def failed(self, message):
        self.busy = False
        self.progress.hide()
        self.root.setEnabled(True)
        self.after_save = None
        self.details.pending_add = False
        if self.action == "preview" and self.details.dialog:
            self.details.dialog.setEnabled(True)
            self.details.dialog.message.setText(message)
            return
        if not self.settings.location.text() or self.settings.location.text() == "Connecting…":
            import os
            import time
            from pathlib import Path

            try:
                directory = Path(os.environ["LOCALAPPDATA"]) / "REVERSE"
                with (directory / "startup.log").open("a", encoding="utf8") as log:
                    print(
                        time.strftime("%Y-%m-%d %H:%M:%S"),
                        "Catalog initialization failed",
                        file=log,
                    )
            except (OSError, KeyError):
                pass
            message = (
                "Could not open the catalog. Check the data folder, permissions and database version. Keep the original database intact.\n"
                + message
            )
            self.connected.setText("  Database unavailable")
            self.root.setEnabled(False)
        if not self.closing:
            QMessageBox.warning(self, "Investigation workspace", message)

    def navigate(self, index):
        if not self.guard(lambda: self.navigate(index)):
            for i, b in enumerate(self.nav):
                b.setChecked(i == int(self.archived))
            return
        for i, b in enumerate(self.nav):
            b.setChecked(index == i)
            b.setIcon(
                t.icon(["cases", "archive", "settings"][i], t.CYAN if i == index else t.MUTED)
            )
        if index == 2:
            self.stack.setCurrentWidget(self.settings)
            return
        self.archived = index == 1
        self.new.setVisible(not self.archived)
        self.heading.setText("Archived" if self.archived else "Investigations")
        self.search.clear()
        self.domain.setCurrentIndex(0)
        self.home()
        self.refresh()

    def home(self):
        if not self.guard(self.home):
            return
        self.stack.setCurrentWidget(self.panes)
        self.adapt()

    def refresh(self, target=None):
        keep = (
            target
            if isinstance(target, str) and target
            else self.current["code"]
            if self.current
            else None
        )
        query = self.search.text().strip().casefold()
        rows = [
            r
            for r in self.rows
            if (r["status"] == "archived") == self.archived
            and self.domain.currentData() in ("", r["domain"])
            and query
            in " ".join(
                [r["title"], r["code"], r["location"], r["description"], DOMAINS[r["domain"]]]
            ).casefold()
        ]
        rows.sort(
            key=lambda r: (
                r["modified"]
                if self.order == "Last modified"
                else r["title"].casefold()
                if self.order == "Title"
                else int(r["code"].split("-")[-1])
            ),
            reverse=self.order == "Last modified",
        )
        self.model.reset(rows)
        self.count.setText(f"{len(rows)} CASE" + ("S" if len(rows) != 1 else ""))
        self.empty.setVisible(not rows)
        self.view.setVisible(bool(rows))
        if rows:
            index = next((i for i, r in enumerate(rows) if r["code"] == keep), 0)
            self.view.setCurrentIndex(self.model.index(index))
        else:
            self.empty.setText(
                "No matching cases.\nChange the search or domain filter."
                if query or self.domain.currentIndex()
                else (
                    "No archived investigations."
                    if self.archived
                    else "No investigations yet.\nChoose New case to begin."
                )
            )
            self.current = None
            self.inspector.show_row(None)

    def selected(self, index, *_):
        self.current = index.data(Qt.UserRole)
        self.inspector.show_row(self.current)

    def sort_menu(self):
        menu = QMenu(self)
        for name in ("Case ID", "Last modified", "Title"):
            action = menu.addAction(name)
            action.setCheckable(True)
            action.setChecked(self.order == name)
        choice = menu.exec(self.sort.mapToGlobal(self.sort.rect().bottomLeft()))
        if choice:
            self.order = choice.text()
            self.sort.setText(" " + self.order)
            self.refresh()

    def context(self, pos):
        index = self.view.indexAt(pos)
        if index.isValid():
            self.view.setCurrentIndex(index)
            self.actions(self.view.viewport().mapToGlobal(pos))

    def actions(self, pos):
        if not self.current:
            return
        menu = QMenu(self)
        menu.addAction("Open case", self.open_current)
        if not self.archived:
            menu.addAction("Edit investigation", lambda: self.editor(True))
        menu.addAction("Restore" if self.archived else "Archive", self.archive)
        menu.exec(pos)

    def open_current(self, *_):
        if self.current and self.stack.currentWidget() != self.details:
            self.details.display(self.current, opening=True)
            self.stack.setCurrentWidget(self.details)
            from PySide6.QtCore import QTimer
            from PySide6.QtWidgets import QApplication

            QTimer.singleShot(
                0,
                lambda: (
                    self.details.send("inspect")
                    if not self.busy
                    and QApplication.activeModalWidget() is None
                    and not self.closing
                    and self.stack.currentWidget() == self.details
                    and "samples" not in self.details.row
                    else None
                ),
            )

    def archive(self):
        if not self.guard(self.archive):
            return
        if self.current:
            self.send("restore" if self.archived else "archive", self.current["code"])

    def editor(self, editing):
        if not self.guard(lambda: self.editor(editing)):
            return
        row = self.current if editing else None
        dialog = Editor(self, row)
        if dialog.exec():
            values = dialog.values()
            if row and row["history"] and values["category"] != row["category"]:
                if (
                    QMessageBox.question(
                        self,
                        "Change domain",
                        "Preserve existing results as historical records and change domain?",
                        QMessageBox.Yes | QMessageBox.No,
                        QMessageBox.No,
                    )
                    != QMessageBox.Yes
                ):
                    return
                values["confirm_domain_change"] = True
            self.search.clear()
            self.domain.setCurrentIndex(0)
            self.send("edit" if editing else "create", row["code"] if row else "", values)

    def closeEvent(self, event):
        if self.thread_db.isRunning():
            event.ignore()
            if not self.closing:
                if self.busy:
                    self.after_save = self.close
                    return
                if not self.guard(self.close):
                    return
                if (
                    self.details.drafts
                    and QMessageBox.question(
                        self,
                        "Unsaved alternatives",
                        "Discard unsaved hypothesis drafts and close?",
                        QMessageBox.Yes | QMessageBox.No,
                        QMessageBox.No,
                    )
                    != QMessageBox.Yes
                ):
                    return
                self.closing = True
                self.prefs.setValue("geometry", self.saveGeometry())
                self.prefs.setValue("columns", self.root.saveState())
                self.prefs.setValue("panes", self.panes.saveState())
                self.prefs.sync()
                self.shutdown.emit()
        else:
            event.accept()
