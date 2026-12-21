"""Exercise actual Qt controls against temporary SQLite catalogs only."""

import json
import os
from pathlib import Path

import pytest
from PySide6.QtCore import QDateTime, QSettings, Qt, QTimer
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from experiments.screenshots import settle
from experiments.workspace_demo import populate
from reverse.application.investigations import Investigations
from reverse.application.workspace import DOMAINS
from reverse.ui.app import application
from reverse.ui.dialog import Editor
from reverse.ui.main_window import Window
from reverse.ui.theme import ASSETS


@pytest.fixture(scope="module")
def app():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    instance = application()
    instance.setQuitOnLastWindowClosed(False)
    return instance


@pytest.fixture
def windows(app, tmp_path):
    opened = []

    def start(demo=False):
        prefs = QSettings(str(tmp_path / "layout.ini"), QSettings.IniFormat)
        w = Window(tmp_path / "regular.db", demo, prefs)
        opened.append(w)
        w.show()
        settle(w)
        return w

    yield start
    for w in opened:
        if w.thread_db.isRunning():
            w.close()
            settle(w)
        assert not w.thread_db.isRunning()


def test_empty_and_validation(windows):
    w = windows()
    assert w.model.rowCount() == 0 and w.empty.isVisible()
    assert not w.inspector.open.isVisible()
    d = Editor(w)
    d.title.setText("   ")
    d.save.click()
    assert d.error.text() and not d.result()
    assert d.values()["incident_utc"] is None
    d.title.setText("Test")
    d.known.setChecked(True)
    d.date.setDateTime(QDateTime.fromString("2025-01-02T14:30:00Z", Qt.ISODate))
    d.zone.setCurrentIndex(d.zone.findData(330))
    assert d.values()["incident_utc"] == "2025-01-02T14:30:00+05:30"
    d.reject()
    assert not w.rows


def test_create_edit_notes_and_restart(windows, tmp_path):
    w = windows()

    def create():
        d = QApplication.activeModalWidget()
        d.title.setText("Marine sample")
        d.domain.setCurrentIndex(d.domain.findData("maritime"))
        d.location.setText("North harbor")
        d.description.setPlainText("Synthetic case")
        d.notes.setPlainText("Initial note")
        d.save.click()
        d.save.click()

    QTimer.singleShot(50, create)
    w.new.click()
    settle(w)
    assert len(w.rows) == 1 and w.current["domain"] == "maritime"
    assert w.current["notes"][0]["body"] == "Initial note"
    assert w.inspector.title.text() == "Marine sample"
    w.inspector.open.click()
    assert w.stack.currentWidget() == w.details

    def edit():
        d = QApplication.activeModalWidget()
        d.title.setText("Marine update")
        d.description.setPlainText("Updated")
        d.save.click()

    QTimer.singleShot(50, edit)
    w.details.edit_button.click()
    settle(w)
    assert w.current["description"] == "Updated"
    w.details.input.setPlainText("Follow-up")
    w.details.submit.click()
    settle(w)
    w.details.go.click()
    assert w.stack.currentWidget() == w.panes
    w.close()
    settle(w)
    again = windows()
    assert again.current["title"] == "Marine update"
    assert again.current["notes"][0]["body"] == "Follow-up"
    assert set(again.prefs.allKeys()) == {"geometry", "columns", "panes"}
    with (
        Investigations(tmp_path / "regular.db") as store,
        pytest.raises(ValueError, match="No reconstruction"),
    ):
        store.reconstruct("RV-001")


def test_demo_navigation_and_isolation(windows, tmp_path):
    w = windows(True)
    assert len(w.rows) == 5 and not (tmp_path / "regular.db").exists()
    assert [len(r["history"]) for r in w.rows] == [0, 0, 1, 0, 0]
    assert w.rows[2]["history"][0]["status"] == "success"
    assert w.inspector.code.text() == "RV-001"
    w.search.setText("CoMpReSsOr")
    assert w.model.rowCount() == 1 and w.inspector.code.text() == "RV-005"
    w.domain.setCurrentIndex(w.domain.findData("road"))
    assert not w.current
    w.search.clear()
    assert w.current["code"] == "RV-002"
    w.domain.setCurrentIndex(0)
    w.order = "Title"
    w.refresh()
    assert w.model.rows[0]["title"] == "Compressor shutdown"
    w.view.setCurrentIndex(w.model.index(0))
    assert w.inspector.title.text() == "Compressor shutdown"
    rect = w.view.visualRect(w.model.index(0))
    QTest.mouseClick(w.view.viewport(), Qt.LeftButton, pos=rect.center())
    QTest.mouseDClick(w.view.viewport(), Qt.LeftButton, pos=rect.center())
    assert w.stack.currentWidget() == w.details
    w.details.archive_button.click()
    settle(w)
    assert w.model.rowCount() == 4
    w.nav[1].click()
    assert w.model.rowCount() == 1 and w.current["status"] == "archived"
    w.archive()
    settle(w)
    assert w.model.rowCount() == 0
    w.nav[0].click()
    assert w.model.rowCount() == 5
    w.nav[2].click()
    assert w.stack.currentWidget() == w.settings
    w.settings.defaults.click()
    path = Path(w.settings.location.text())
    assert path.exists()
    w.close()
    settle(w)
    assert not path.exists() and not (tmp_path / "regular.db").exists()


def test_assets_and_scaling(windows):
    w = windows(True)
    assert len(DOMAINS) == 8
    for key in DOMAINS:
        assert QSvgRenderer(str(ASSETS / f"preview_{key}.svg")).isValid()
    for width, height in [(1366, 768), (1920, 1080)]:
        for scale in [1, 1.25, 1.5]:
            w.resize(int(width / scale), int(height / scale) - 40)
            settle(w)
            assert w.width() <= int(width / scale)
            assert w.search.width() > 70
            assert w.inspector.open.isVisible()
            assert w.inspector.open.width() > 160
            assert w.view.viewport().height() > 160
            assert not w.grab().isNull()


def test_compare_historical_metadata(tmp_path):
    with Investigations(tmp_path / "old.db") as store:
        populate(store)
        code = "RV-003"
        run = store.history(code)[0]["id"]
        data = store.result(code, run)["diagnostics"]
        del data["acceptance"]
        with store.db:
            store.db.execute(
                "UPDATE diagnostics SET record=? WHERE rid=?", (json.dumps(data), run)
            )
        replay = store.reproduce(code, run)
        result = store.compare(code, run, replay)
        assert result["input_equivalence"] and result["configuration_equivalence"]
        assert result["numerical_equivalence"]
        assert not result["diagnostic_metadata_equivalence"]
        assert not result["exact_record_equality"]
        assert store.compare(code, run, run)["exact_record_equality"]
        assert store.result(code, run)["diagnostics"] == data
        changed = store.reconstruct(code, times=[1.0, 2.0])
        assert not store.compare(code, run, changed)["configuration_equivalence"]
        assert not store.compare(code, run, changed)["numerical_equivalence"]
