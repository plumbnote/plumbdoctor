"""The redesign on the shared Plumbnote design system (offscreen Qt, no network)."""

from __future__ import annotations

import re

import pytest
from plumbnote_common import design
from PySide6.QtCore import QSettings, Qt
from PySide6.QtWidgets import QApplication, QLabel, QWidget

from plumbdoctor.gui.main_window import MainWindow
from plumbdoctor.gui.theme import ACCENTS, build_stylesheet, get_tokens

@pytest.fixture
def window(tmp_path, monkeypatch):
    monkeypatch.setenv("PLUMBDOCTOR_NO_UPDATE_CHECK", "1")
    app = QApplication.instance() or QApplication([])
    settings = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)
    win = MainWindow(settings=settings, providers_path=tmp_path / "providers.json",
                     settings_path=tmp_path / "settings.json")
    win.show()
    app.processEvents()
    yield win
    win.close()


@pytest.mark.parametrize("theme", ["dark", "light"])
def test_emerald_accent_meets_wcag_aa(theme):
    t = get_tokens(theme)
    assert t.accent == ACCENTS[theme]
    for surface in (t.bg_window, t.bg_surface, t.bg_sidebar, t.text_on_accent):
        assert design.contrast(t.accent, surface) >= 4.5, surface


@pytest.mark.parametrize("theme", ["dark", "light"])
def test_stylesheet_names_one_font_family_never_a_fallback_list(theme):
    # A fallback list makes Qt scan every installed font at startup (~0.8 s on Windows).
    families = re.findall(r"font-family:\s*([^;]+);", build_stylesheet(theme))
    assert families
    assert all("," not in value for value in families), families


def test_pages_show_empty_states_until_a_trace_is_open(window):
    for page, name in ((window.trace_page, "trace-empty"), (window.evidence_page, "evidence-empty"),
                       (window.repair_page, "repair-empty")):
        assert page.findChild(QWidget, name).isVisibleTo(page), name
    window.load_example()
    for page, name in ((window.trace_page, "trace-empty"), (window.evidence_page, "evidence-empty"),
                       (window.repair_page, "repair-empty")):
        assert not page.findChild(QWidget, name).isVisibleTo(page), name


def test_empty_state_actions_lead_to_the_trace_page(window):
    window.show_page(2)
    window.repair_page.findChild(QWidget, "repair-empty").action.click()
    assert window._stack.currentIndex() == 0
    window.trace_page.findChild(QWidget, "trace-empty").action.click()  # opens the example
    assert window.findChild(QWidget, "broken-step") is not None


def test_bad_baseline_and_regression_files_show_inline_errors(window, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QFileDialog

    window.load_example()
    bad = tmp_path / "bad.json"
    bad.write_text("{", encoding="utf-8")
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a, **k: (str(bad), ""))
    window.evidence_page._open_baseline_dialog()
    error = window.evidence_page.findChild(QWidget, "evidence-error")
    assert error.isVisibleTo(window.evidence_page) and "bad.json" in error.label.text()
    assert window.repair_page.choose_regressions() is False
    assert "bad.json" in window.repair_page.findChild(QWidget, "repair-error").label.text()


def test_error_banners_never_render_rich_text(window, tmp_path):
    window.trace_page.open_path(str(tmp_path / "<b>x.json"))  # cannot be opened: an OSError
    assert "<b>x" in window.trace_page.error_text()
    for name in ("trace-error", "evidence-error", "repair-error", "trace-status-banner"):
        label = window.findChild(QWidget, name).findChild(QLabel)
        assert label.textFormat() == Qt.TextFormat.PlainText, name


def test_nav_marks_the_current_page_and_badges_use_shared_tones(window):
    window.load_example()
    window.show_page(1)
    assert [b.property("active") for b in window._nav_buttons] == [False, True, False]
    chips = [w for w in window.trace_page.findChildren(QLabel) if w.objectName() == "step-status"]
    assert {c.property("badgeTone") for c in chips} == {"success", "danger"}
    window.repair_page.replay()
    badge = window.repair_page.findChild(QLabel, "repair-badge")
    assert badge.property("badge") is True and badge.property("badgeTone") == "success"


def test_guide_highlight_uses_the_theme_accent(window):
    guide = window.open_guide("start")
    assert window._palette.accent in guide.highlighted().styleSheet()
    window.set_theme("light")
    guide.go(0)
    assert ACCENTS["light"] in guide.highlighted().styleSheet()
    guide.close()
