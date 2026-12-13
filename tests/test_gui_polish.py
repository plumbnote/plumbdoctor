"""Fixes from the 1.3.0 hands-on test: a visible Guide, first-run guide, version in the title, AI hint."""

from __future__ import annotations

import json

import pytest
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication, QDialog, QLabel, QMessageBox, QPushButton

from plumbdoctor import __version__
from plumbdoctor.gui import command_palette
from plumbdoctor.gui.main_window import GUIDE_SEEN_KEY, MainWindow


def _window(tmp_path, providers=None):
    app = QApplication.instance() or QApplication([])
    providers_path = tmp_path / "providers.json"
    if providers is not None:
        providers_path.write_text(json.dumps(providers), encoding="utf-8")
    settings = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)
    win = MainWindow(settings=settings, providers_path=providers_path,
                     settings_path=tmp_path / "settings.json")
    win.show()
    app.processEvents()
    return win


@pytest.fixture
def window(tmp_path):
    win = _window(tmp_path)
    yield win
    win.close()


def test_window_title_has_the_version(window):
    assert window.windowTitle() == f"PlumbDoctor {__version__}"


def test_sidebar_guide_button_opens_the_guide(window):
    button = window.findChild(QPushButton, "guide-button")
    assert button is not None and button.isVisible() and button.text() == "Guide"
    button.click()
    assert window.guide is not None and window.guide.isVisible()


def test_sidebar_commands_button_opens_the_palette(window, monkeypatch):
    opened = []
    monkeypatch.setattr(command_palette.CommandPaletteDialog, "exec",
                        lambda self: opened.append(self) or QDialog.DialogCode.Accepted)
    button = window.findChild(QPushButton, "commands-button")
    assert button is not None and button.isVisible()
    button.click()
    assert len(opened) == 1


def test_guide_opens_once_on_first_run_only(tmp_path):
    win = _window(tmp_path)
    assert win.open_guide_on_first_run() is True
    assert win.guide.isVisible()
    win.close()
    again = _window(tmp_path)  # same settings file: a second launch
    assert again.open_guide_on_first_run() is False
    assert again.guide is None
    again.close()


def test_opening_the_guide_by_hand_counts_as_seen(tmp_path):
    win = _window(tmp_path)
    win.open_guide()
    assert str(win._settings.value(GUIDE_SEEN_KEY)).lower() == "true"
    assert win.open_guide_on_first_run() is False
    win.close()


def test_ai_off_links_to_plumbcenter_providers(window, monkeypatch):
    shown = []
    monkeypatch.setattr(QMessageBox, "information", lambda *a: shown.append(a[2]))
    label = window.findChild(QLabel, "provider-status")
    assert "AI: off" in label.text() and 'href="#ai"' in label.text()
    assert "PlumbCenter → Providers" in label.toolTip()
    label.linkActivated.emit("#ai")
    assert len(shown) == 1 and "PlumbCenter → Providers" in shown[0]
    entry = next(e for e in window.command_entries() if e.id == "help.ai")
    entry.callback()
    assert len(shown) == 2


def test_provider_status_is_escaped_in_the_rich_text_label(window):
    # Only known provider ids reach the label today; the escape keeps it plain text if that changes.
    window._on_providers_updated({"configured": True, "provider": "<i>x&y"})
    assert window.findChild(QLabel, "provider-status").text() == "Provider: &lt;i&gt;x&amp;y"
    window._on_providers_updated({"configured": False})
    assert 'href="#ai"' in window.findChild(QLabel, "provider-status").text()

