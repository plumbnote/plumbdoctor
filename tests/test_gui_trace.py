"""GUI tests for the Trace page and MainWindow shell (offscreen Qt)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from PySide6.QtCore import QMimeData, QPointF, QSettings, Qt, QUrl
from PySide6.QtGui import QDragEnterEvent, QDropEvent
from PySide6.QtWidgets import QApplication, QCheckBox, QComboBox, QLabel, QWidget

from plumbdoctor.gui.main_window import MainWindow
from plumbdoctor.gui.theme import (
    ACCENT,
    ACCENTS,
    get_tokens,
    THEME_KEY,
    build_stylesheet,
)
from plumbdoctor.gui.trace_page import TracePage

REPO_ROOT = Path(__file__).resolve().parent.parent
DEMO_FIXTURE = REPO_ROOT / "demo" / "fixture.json"


@pytest.fixture
def qt_app():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    app.setStyleSheet(build_stylesheet("dark"))
    return app


@pytest.fixture
def trace_page(qt_app):
    page = TracePage()
    page.show()
    qt_app.processEvents()
    yield page
    page.close()


@pytest.fixture
def main_window(qt_app, tmp_path):
    ini_path = str(tmp_path / "settings.ini")
    settings = QSettings(ini_path, QSettings.Format.IniFormat)
    settings.clear()
    settings.setValue(THEME_KEY, "dark")
    window = MainWindow(
        settings=settings,
        providers_path=tmp_path / "providers.json",
        settings_path=tmp_path / "settings.json",
    )
    window.show()
    qt_app.processEvents()
    yield window
    window.close()
    settings.clear()


def test_demo_fixture_broken_step(trace_page, qt_app):
    trace_page.load_file(str(DEMO_FIXTURE))
    qt_app.processEvents()

    broken = trace_page.findChild(QWidget, "broken-step")
    assert broken is not None
    combined = " ".join(lbl.text() for lbl in broken.findChildren(QLabel))
    assert "email" in combined.lower()


def test_redaction_and_show_secrets(trace_page, qt_app, tmp_path):
    secret = "super-secret-password-value"
    envelope = [
        {
            "name": "Login",
            "required": ["user", "token_id"],
            "inputs": {"password": secret, "user": "alice"},
            "aliases": {},
        }
    ]
    path = tmp_path / "secret_trace.json"
    path.write_text(json.dumps(envelope), encoding="utf-8")

    trace_page.load_file(str(path))
    qt_app.processEvents()

    checkbox = trace_page.findChild(QCheckBox, "show-secrets")
    assert checkbox is not None
    assert not checkbox.isChecked()

    inspector_text = trace_page.inspector_text()
    assert "[REDACTED]" in inspector_text
    assert secret not in inspector_text

    checkbox.setChecked(True)
    qt_app.processEvents()

    revealed = trace_page.inspector_text()
    assert secret in revealed

    checkbox.setChecked(False)
    qt_app.processEvents()
    hidden_again = trace_page.inspector_text()
    assert "[REDACTED]" in hidden_again
    assert secret not in hidden_again


def test_multi_run_jsonl_picker(trace_page, qt_app, tmp_path):
    run_ok = {
        "steps": [
            {
                "name": "Healthy step",
                "required": ["x"],
                "inputs": {"x": 1},
                "aliases": {},
            }
        ]
    }
    run_fail = {
        "steps": [
            {
                "name": "Broken step",
                "required": ["missing_key"],
                "inputs": {"other_key": 2},
                "aliases": {},
            }
        ]
    }

    path = tmp_path / "runs.jsonl"
    path.write_text(
        json.dumps(run_ok) + "\n" + json.dumps(run_fail) + "\n",
        encoding="utf-8",
    )

    trace_page.load_file(str(path))
    qt_app.processEvents()

    picker = trace_page.findChild(QComboBox, "run-picker")
    assert picker is not None
    assert picker.isVisible()
    assert picker.count() == 2
    assert trace_page.findChild(QWidget, "broken-step") is None

    picker.setCurrentIndex(1)
    qt_app.processEvents()

    broken = trace_page.findChild(QWidget, "broken-step")
    assert broken is not None
    combined = " ".join(lbl.text() for lbl in broken.findChildren(QLabel))
    assert "missing_key" in combined


def test_drag_and_drop_loads_json(trace_page, qt_app):
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(DEMO_FIXTURE))])

    enter_event = QDragEnterEvent(
        QPointF(10, 10),
        Qt.DropAction.CopyAction,
        mime,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    trace_page.dragEnterEvent(enter_event)
    assert enter_event.isAccepted()

    drop_event = QDropEvent(
        QPointF(10, 10),
        Qt.DropAction.CopyAction,
        mime,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    trace_page.dropEvent(drop_event)
    qt_app.processEvents()

    assert trace_page.findChild(QWidget, "broken-step") is not None


def test_theme_switch_persists_dark_light_and_system(main_window, qt_app):
    assert main_window.current_theme() == "dark"
    dark_qss = build_stylesheet("dark")
    light_qss = build_stylesheet("light")
    assert ACCENT in dark_qss
    assert ACCENTS["light"] in light_qss  # deeper accent: 4.5:1 on white
    assert get_tokens("dark").bg_window in dark_qss
    assert get_tokens("light").bg_window in light_qss

    main_window.findChild(QWidget, "theme-light").click()
    qt_app.processEvents()
    assert main_window.current_theme() == "light"
    assert qt_app.styleSheet() == light_qss
    assert main_window._settings.value(THEME_KEY) == "light"
    assert main_window.findChild(QWidget, "theme-light").property("selected") is True

    main_window.findChild(QWidget, "theme-dark").click()
    qt_app.processEvents()
    assert main_window.current_theme() == "dark"
    assert qt_app.styleSheet() == dark_qss
    assert main_window._settings.value(THEME_KEY) == "dark"

    main_window.findChild(QWidget, "theme-system").click()
    qt_app.processEvents()
    assert main_window.theme_preference() == "system"
    assert main_window._settings.value(THEME_KEY) == "system"
    assert main_window.current_theme() in ("dark", "light")
