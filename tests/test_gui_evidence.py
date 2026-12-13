"""GUI tests for the Evidence page (offscreen Qt)."""

from __future__ import annotations

import json
import sys
import types
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication, QLabel, QPushButton, QTableWidget

from plumbdoctor.diagnose import diagnose
from plumbdoctor.gui.evidence_page import EvidencePage
from plumbdoctor.gui.theme import build_stylesheet
from plumbdoctor.trace import load_trace, redact_trace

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
def evidence_page(qt_app):
    page = EvidencePage()
    page.show()
    qt_app.processEvents()
    yield page
    page.close()


def test_baseline_diff_and_candidate_table(evidence_page, qt_app, tmp_path):
    raw = load_trace(str(DEMO_FIXTURE))
    redacted = redact_trace(raw)
    diag = diagnose(raw)

    evidence_page.set_context(raw, redacted, diag, trace_path=str(DEMO_FIXTURE))
    qt_app.processEvents()

    baseline = [
        {
            "name": "Load record",
            "required": ["id"],
            "inputs": {"id": 317},
            "aliases": {},
        },
        {
            "name": "Sync customer",
            "required": ["email"],
            "inputs": {"email": "customer@example.test"},
            "aliases": {},
        },
    ]
    baseline_path = tmp_path / "baseline.json"
    baseline_path.write_text(json.dumps(baseline), encoding="utf-8")

    evidence_page.load_baseline(str(baseline_path))
    qt_app.processEvents()

    table = evidence_page.findChild(QTableWidget, "candidate-table")
    assert table is not None
    assert table.rowCount() >= 1
    assert table.item(0, 0).text() == "contact_email"
    assert table.item(0, 1).text() == "email"
    assert table.item(0, 2).text() == "alias"
    assert table.item(0, 3).text() == "100"
    assert evidence_page.selected_candidate() == ("contact_email", "email")

    assert "contact_email" in evidence_page._failed_pane.toPlainText()
    assert "email" in evidence_page._baseline_pane.toPlainText()


def test_evidence_redacts_secrets_in_panes(evidence_page, qt_app, tmp_path):
    failed_secret = "failed-api-secret-999"
    baseline_secret = "baseline-api-secret-888"

    failed_raw = {
        "steps": [
            {
                "name": "Sync",
                "required": ["email"],
                "inputs": {
                    "contact_email": "a@example.test",
                    "api_key": failed_secret,
                },
                "aliases": {},
            }
        ]
    }
    baseline_raw = [
        {
            "name": "Sync",
            "required": ["email"],
            "inputs": {
                "email": "a@example.test",
                "api_key": baseline_secret,
            },
            "aliases": {},
        }
    ]
    baseline_path = tmp_path / "baseline_secret.json"
    baseline_path.write_text(json.dumps(baseline_raw), encoding="utf-8")

    evidence_page.set_context(
        failed_raw, redact_trace(failed_raw), diagnose(failed_raw)
    )
    evidence_page.load_baseline(str(baseline_path))
    qt_app.processEvents()

    failed_text = evidence_page._failed_pane.toPlainText()
    baseline_text = evidence_page._baseline_pane.toPlainText()
    assert "[REDACTED]" in failed_text
    assert failed_secret not in failed_text
    assert "[REDACTED]" in baseline_text
    assert baseline_secret not in baseline_text


def wait_until(qt_app, condition, timeout=5.0):
    import time

    end = time.monotonic() + timeout
    while not condition():
        assert time.monotonic() < end, "timed out"
        qt_app.processEvents()
        time.sleep(0.01)


def test_ask_ai_not_configured_shows_error_no_crash(
    evidence_page, qt_app, monkeypatch
):
    raw = load_trace(str(DEMO_FIXTURE))
    evidence_page.set_context(raw, redact_trace(raw), diagnose(raw))

    fake_ai = types.ModuleType("plumbdoctor.ai")
    fake_ai.diagnose_with_ai = lambda diagnosis, home=None, request=None: {
        "available": False,
        "provider": None,
        "text": "",
        "error": "not configured",
    }
    fake_ai.describe_request = lambda diagnosis, home=None: None  # nothing would be sent
    monkeypatch.setitem(sys.modules, "plumbdoctor.ai", fake_ai)

    btn = evidence_page.findChild(QPushButton, "ask-ai")
    assert btn is not None
    btn.click()
    qt_app.processEvents()

    output = evidence_page.findChild(QLabel, "ai-output")
    assert output is not None
    assert "not configured" in output.text().lower()


def test_ask_ai_available_displays_response(evidence_page, qt_app, monkeypatch):
    raw = load_trace(str(DEMO_FIXTURE))
    evidence_page.set_context(raw, redact_trace(raw), diagnose(raw))

    fake_ai = types.ModuleType("plumbdoctor.ai")
    fake_ai.diagnose_with_ai = lambda diagnosis, home=None, request=None: {
        "available": True,
        "provider": "openai",
        "text": "Map contact_email to email.",
        "error": None,
    }
    request = {"provider": "openai", "url": "https://api.openai.com/v1/chat/completions",
               "model": "m", "payload": "{}"}
    fake_ai.describe_request = lambda diagnosis, home=None: request
    monkeypatch.setitem(sys.modules, "plumbdoctor.ai", fake_ai)
    shown = []
    monkeypatch.setattr(evidence_page, "_confirm_ai", lambda req: shown.append(req) or True)

    btn = evidence_page.findChild(QPushButton, "ask-ai")
    assert btn is not None
    btn.click()
    wait_until(qt_app, lambda: not evidence_page.is_waiting_for_ai())

    output = evidence_page.findChild(QLabel, "ai-output")
    assert output is not None
    assert shown == [request]  # the user saw what would be sent, and where
    assert "Map contact_email to email." in output.text()
    assert "INFERRED" in output.text()


def test_ask_ai_sends_nothing_when_the_user_declines(evidence_page, qt_app, monkeypatch):
    raw = load_trace(str(DEMO_FIXTURE))
    evidence_page.set_context(raw, redact_trace(raw), diagnose(raw))

    calls = []
    fake_ai = types.ModuleType("plumbdoctor.ai")
    fake_ai.diagnose_with_ai = lambda *args, **kwargs: calls.append(args)
    fake_ai.describe_request = lambda diagnosis, home=None: {
        "provider": "openai", "url": "https://x.example.test", "model": "m", "payload": "{}"}
    monkeypatch.setitem(sys.modules, "plumbdoctor.ai", fake_ai)
    monkeypatch.setattr(evidence_page, "_confirm_ai", lambda req: False)

    evidence_page.findChild(QPushButton, "ask-ai").click()
    qt_app.processEvents()

    assert calls == []
    assert evidence_page.findChild(QLabel, "ai-output").text() == ""


def test_trace_text_is_never_rendered_as_rich_text(evidence_page, qt_app):
    from PySide6.QtCore import Qt

    assert evidence_page.findChild(QLabel, "ai-output").textFormat() == Qt.TextFormat.PlainText
