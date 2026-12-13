"""GUI regression tests for the round-2 strict review (offscreen Qt, no network)."""

from __future__ import annotations

import json
import subprocess
import sys
import threading
import time
import types
from pathlib import Path

import pytest
from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QApplication, QFrame, QLabel, QPushButton

from plumbdoctor.gui.app import unusable_arguments
from plumbdoctor.gui.main_window import MainWindow
from plumbdoctor.gui.sync_watcher import PlumbnoteSyncWatcher
from plumbdoctor.gui.theme import THEME_KEY, build_stylesheet

ROOT = Path(__file__).resolve().parent.parent
DEMO_FIXTURE = ROOT / "demo" / "fixture.json"
EXAMPLES = ROOT / "plumbdoctor" / "examples"


@pytest.fixture
def qt_app():
    app = QApplication.instance() or QApplication([])
    app.setStyleSheet(build_stylesheet("dark"))
    return app


@pytest.fixture
def window(qt_app, tmp_path):
    settings = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)
    settings.setValue(THEME_KEY, "dark")
    win = MainWindow(settings=settings, providers_path=tmp_path / "providers.json",
                     settings_path=tmp_path / "settings.json")
    win.show()
    qt_app.processEvents()
    yield win
    win.close()


def wait_until(qt_app, condition, timeout=5.0):
    end = time.monotonic() + timeout
    while not condition():
        assert time.monotonic() < end, "timed out"
        qt_app.processEvents()
        time.sleep(0.01)


# PD-01: the example's baseline and regressions do not stick to the user's own trace.
def test_opening_own_trace_after_example_clears_example_runs(window, qt_app):
    window.load_example()
    assert window.evidence_page.baseline_envelope() is not None
    assert window.repair_page._regressions
    window.load_file(str(DEMO_FIXTURE))
    qt_app.processEvents()
    assert window.evidence_page.baseline_envelope() is None
    assert window.repair_page._regressions == []
    assert window.repair_page.replay()["regressions"] == []
    label = window.repair_page.findChild(QLabel, "regressions-label").text()
    assert "none loaded" in label


def test_example_loads_its_baseline_and_regressions(window):
    window.load_example()
    assert window.evidence_page.baseline_envelope() is not None
    assert len(window.repair_page._regressions) == 2
    assert "n8n-crm-sync-regressions.json" in window.repair_page.findChild(
        QLabel, "regressions-label").text()


# PD-10: an export after Simulate mapping shows that result.
def test_export_after_simulate_has_the_verification(window, tmp_path):
    window.load_file(str(DEMO_FIXTURE))
    window.repair_page.apply_selected_mapping()
    assert window.repair_page.findChild(QLabel, "repair-badge").text() == "Pass"
    out = tmp_path / "r.json"
    window.repair_page.export_report(str(out))
    assert json.loads(out.read_text(encoding="utf-8"))["verify"]["passed"] is True


# The badge says what the CLI says: nothing failed, but a run could not be checked.
def test_badge_says_not_verified_for_unchecked_regression_runs(window):
    window.load_file(str(DEMO_FIXTURE))
    window.repair_page._regressions = [
        {"contract": "inferred", "steps": [{"name": "s", "inputs": {"contact_email": "a@b"}}]}]
    result = window.repair_page.replay()
    assert result["passed"] is False and result["regressions"][0]["checked"] is False
    assert window.repair_page.findChild(QLabel, "repair-badge").text() == "Not verified"


# PD-22: a visible control and a palette entry for regression runs.
def test_regression_runs_have_a_visible_chooser(window):
    assert window.repair_page.findChild(QPushButton, "choose-regressions") is not None
    assert "repair.regressions" in [e.id for e in window.command_entries()]


# PD-09: keyboard users see focus and can select timeline rows.
def test_focus_ring_is_visible(window, qt_app):
    button = window.trace_page.findChild(QPushButton, "open-trace")
    window.trace_page.findChild(QPushButton, "open-example").setFocus()
    qt_app.processEvents()
    unfocused = button.grab().toImage()
    button.setFocus(Qt.FocusReason.TabFocusReason)
    qt_app.processEvents()
    assert button.hasFocus()
    assert button.grab().toImage() != unfocused


def test_timeline_rows_are_keyboard_selectable(window, qt_app):
    window.load_file(str(DEMO_FIXTURE))
    qt_app.processEvents()
    rows = [w for w in window.trace_page.findChildren(QFrame)
            if w.objectName() in ("timeline-row", "broken-step")]
    assert len(rows) == 2
    assert all(r.focusPolicy() == Qt.FocusPolicy.StrongFocus for r in rows)
    assert rows[0].accessibleName().startswith("Step 1: Load record")
    rows[0].setFocus()
    QApplication.sendEvent(rows[0], QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Return,
                                              Qt.KeyboardModifier.NoModifier))
    assert window.trace_page._selected_step_index == 0
    assert "Step 1: Load record" in window.trace_page.inspector_text()


# PD-24: n8n status bar wording.
def test_status_says_reads_for_inferred_contracts(window, qt_app):
    window.load_file(str(EXAMPLES / "n8n-crm-sync-failed.json"))
    status = window.trace_page.findChild(QLabel, "trace-status").text()
    assert "missing field it reads" in status and "required" not in status


# PD-05 / PD-06: Ask AI runs off the UI thread and shows what to fix.
def _fake_ai(monkeypatch, describe, answer=None, release=None):
    seen = {}
    fake = types.ModuleType("plumbdoctor.ai")

    def diagnose_with_ai(diagnosis, home=None, request=None):
        seen["thread"] = threading.current_thread()
        seen["request"] = request
        if release is not None:
            release.wait(5)
        return answer

    fake.describe_request = lambda diagnosis, home=None: describe
    fake.diagnose_with_ai = diagnose_with_ai
    monkeypatch.setitem(sys.modules, "plumbdoctor.ai", fake)
    return seen


REQUEST = {"provider": "openai", "url": "https://api.openai.com/v1/chat/completions",
           "model": "m", "payload": "{}", "error": None}
ANSWER = {"available": True, "provider": "openai", "text": "Map it.", "error": None}


def test_ask_ai_runs_on_a_worker_thread(window, qt_app, monkeypatch):
    window.load_file(str(DEMO_FIXTURE))
    page = window.evidence_page
    release = threading.Event()
    seen = _fake_ai(monkeypatch, REQUEST, ANSWER, release)
    monkeypatch.setattr(page, "_confirm_ai", lambda req: True)
    page.findChild(QPushButton, "ask-ai").click()
    assert page.is_waiting_for_ai()  # returned at once: the UI thread is free
    assert "Waiting for openai" in page.findChild(QLabel, "ai-output").text()
    assert page._spinner.is_spinning()  # the loading state
    release.set()
    wait_until(qt_app, lambda: not page.is_waiting_for_ai())
    assert not page._spinner.is_spinning()
    assert seen["thread"] is not threading.main_thread()
    assert seen["request"] is REQUEST  # exactly what the user confirmed
    assert "Map it." in page.findChild(QLabel, "ai-output").text()


def test_stop_waiting_drops_the_answer(window, qt_app, monkeypatch):
    window.load_file(str(DEMO_FIXTURE))
    page = window.evidence_page
    release = threading.Event()
    _fake_ai(monkeypatch, REQUEST, ANSWER, release)
    monkeypatch.setattr(page, "_confirm_ai", lambda req: True)
    page.findChild(QPushButton, "ask-ai").click()
    page.stop_waiting_for_ai()
    release.set()
    time.sleep(0.1)
    qt_app.processEvents()
    assert "Stopped waiting" in page.findChild(QLabel, "ai-output").text()
    assert page.findChild(QPushButton, "ask-ai").isEnabled()
    assert not page._spinner.is_spinning()


def test_ask_ai_shows_the_real_reason(window, qt_app, monkeypatch):
    window.load_file(str(DEMO_FIXTURE))
    reason = "no key for openai in the OS keyring"
    seen = _fake_ai(monkeypatch, {"available": False, "provider": "openai", "text": "",
                                  "error": reason})
    window.evidence_page.findChild(QPushButton, "ask-ai").click()
    assert reason in window.evidence_page.findChild(QLabel, "ai-output").text()
    assert "thread" not in seen  # nothing was sent


# PD-32: a run of a multi-run baseline file can be used.
def test_baseline_run_can_be_chosen(window, tmp_path):
    good = json.loads((EXAMPLES / "n8n-crm-sync-ok.json").read_text(encoding="utf-8"))
    failed = json.loads((EXAMPLES / "n8n-crm-sync-failed.json").read_text(encoding="utf-8"))
    path = tmp_path / "two.json"
    path.write_text(json.dumps({"data": [failed, good]}), encoding="utf-8")
    window.load_file(str(EXAMPLES / "n8n-crm-sync-failed.json"))
    window.evidence_page.load_baseline(str(path), 1)
    assert window.evidence_page.baseline_envelope()["steps"][3]["status"] == "ok"
    assert "(run 2 of 2)" in window.evidence_page._baseline_label.text()


# PD-21: a trace argument that cannot be opened is reported.
def test_unusable_trace_arguments(tmp_path):
    good = tmp_path / "t.json"
    good.write_text("[]", encoding="utf-8")
    other = tmp_path / "t.txt"
    other.write_text("x", encoding="utf-8")
    problems = unusable_arguments(["prog", str(tmp_path / "missing.json"), str(other),
                                   "-platform", str(good)])
    assert problems == [f"{tmp_path / 'missing.json'}: file not found",
                        f"{other}: not a .json or .jsonl file"]


# PD-20: plumbdoctor-gui without PySide6 says what to install.
def test_gui_entry_point_without_pyside6_explains(tmp_path):
    code = ("import sys, builtins\n"
            "real = builtins.__import__\n"
            "def fake(name, *a, **k):\n"
            "    if name.startswith('PySide6'):\n"
            "        raise ImportError('blocked', name=name)\n"
            "    return real(name, *a, **k)\n"
            "builtins.__import__ = fake\n"
            "from plumbdoctor.gui import main\n"
            "sys.exit(main([]))\n")
    result = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True,
                            text=True, timeout=60)
    assert result.returncode == 3  # a missing dependency
    assert "plumbdoctor[gui]" in result.stderr and "Traceback" not in result.stderr


# PD-23: a ~/.plumbnote created after start is noticed.
def test_watcher_notices_a_folder_created_later(qt_app, tmp_path):
    home = tmp_path / "home" / ".plumbnote"
    watcher = PlumbnoteSyncWatcher(home / "providers.json", home / "settings.json",
                                   debounce_ms=10)
    updates = []
    watcher.providersUpdated.connect(updates.append)
    watcher.refresh_now()
    assert str(tmp_path) in watcher._watcher.directories()  # nearest existing ancestor
    home.mkdir(parents=True)
    (home / "providers.json").write_text(json.dumps({"providers": {"openai": {
        "enabled": True, "base_url": "https://api.openai.com/v1", "default_model": "m"}}}),
        encoding="utf-8")
    wait_until(qt_app, lambda: any(u.get("configured") for u in updates))
    assert str(home) in watcher._watcher.directories()
    watcher.stop()
