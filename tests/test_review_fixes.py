"""Regressions for issues an independent review reproduced."""

import json
import sys
import types
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication, QLabel, QPushButton

from plumbdoctor.cli import main
from plumbdoctor.gui.evidence_page import EvidencePage
from plumbdoctor.diagnose import diagnose, format_diagnosis, format_findings, format_timeline
from plumbdoctor.importers import convert
from plumbdoctor.report import render_report
from plumbdoctor.trace import _normalize_envelope, load_trace, redact, redact_trace, scrub_text

DEMO_FIXTURE = Path(__file__).resolve().parent.parent / "demo" / "fixture.json"


@pytest.fixture
def evidence_page():
    app = QApplication.instance() or QApplication([])
    page = EvidencePage()
    page.show()
    app.processEvents()
    yield page
    page.close()


def n8n(nodes, run_data, **execution):
    """An n8n execution. nodes: {name: parameters}."""
    return dict(
        execution,
        workflowData={"nodes": [{"name": k, "parameters": v} for k, v in nodes.items()]},
        data={"resultData": dict(execution.pop("resultData", {}), runData=run_data)},
    )


def task(start, source=None, json_item=None, error=None):
    entry = {"startTime": start, "source": [{"previousNode": source}] if source else []}
    if json_item is not None:
        entry["data"] = {"main": [[{"json": json_item}]]}
    if error:
        entry["error"] = {"message": error}
    return entry


# 1. A baseline step with another name at the same position proves nothing.

def test_baseline_step_with_a_different_name_is_not_used_as_evidence():
    failed = {"steps": [
        {"name": "Fetch", "required": [], "inputs": {}},
        {"name": "Send invoice", "required": ["email"], "inputs": {"mail": "a@b"},
         "status": "failed", "error": "400"},
    ]}
    baseline = {"steps": [
        {"name": "Fetch", "required": [], "inputs": {}},
        {"name": "Log audit", "required": [], "inputs": {"email": "a@b"}},
    ]}
    diagnosis = diagnose(failed, baseline)
    assert not any("baseline run did receive" in line for line in format_findings(diagnosis))
    # "mail" holds the other step's "email" value: that must not score as baseline_value.
    assert [c["reason"] for c in diagnosis["candidates"]] == ["name_similarity"]


# 2. A failed execution never reads as a clean run.

@pytest.mark.parametrize("execution, step, text", [
    ({"status": "error", "resultData": {"error": {"message": "Workflow timed out"},
                                        "lastNodeExecuted": "Src"}}, "Src", "Workflow timed out"),
    ({"status": "crashed"}, "Next", "n8n marked the execution crashed"),
    ({"resultData": {"error": {"message": "boom"}, "lastNodeExecuted": "gone"}}, "Next", "boom"),
])
def test_n8n_execution_level_failure_marks_a_step_failed(execution, step, text, tmp_path, capsys):
    export = n8n({}, {"Src": [task(1, json_item={"a": 1})], "Next": [task(2, "Src")]}, **execution)
    diagnosis = diagnose(_normalize_envelope(convert(export)))
    assert (diagnosis["ok"], diagnosis["step_name"], diagnosis["error"]) == (False, step, text)

    path = tmp_path / "run.json"
    path.write_text(json.dumps(export), encoding="utf-8")
    assert main(["diagnose", str(path)]) == 1
    assert "No broken handoff" not in capsys.readouterr().out


def test_n8n_failed_execution_with_no_node_runs_still_fails():
    export = n8n({}, {}, status="error", resultData={"error": {"message": "no trigger"}})
    assert diagnose(_normalize_envelope(convert(export)))["error"] == "no trigger"


def test_n8n_node_error_is_not_replaced_by_the_execution_error():
    export = n8n({}, {"Src": [task(1, json_item={})], "Send": [task(2, "Src", error="SMTP down")]},
                 status="error", resultData={"error": {"message": "SMTP down (execution)"},
                                             "lastNodeExecuted": "Send"})
    steps = convert(export)["steps"]
    assert [(s["status"], s.get("error")) for s in steps] == [("ok", None), ("failed", "SMTP down")]


# 3. Fields behind a fallback or a guard are optional.

@pytest.mark.parametrize("expression", [
    "={{ $json.email || $json.mail }}",
    "={{ $json.email ?? $json.mail }}",
    "={{ $json.email ? $json.email : 'none' }}",
    "={{ $json.contact?.email }}",
    "={{ $json['email'] || 'x' }}",
])
def test_fallback_expressions_do_not_make_fields_required(expression):
    export = n8n({"Send": {"to": expression}}, {
        "Src": [task(1, json_item={"mail": "e@x"})],
        "Send": [task(2, "Src", error="SMTP timeout")],
    })
    run = _normalize_envelope(convert(export))
    assert run["steps"][1]["required"] == []
    diagnosis = diagnose(run)
    assert (diagnosis["missing_field"], diagnosis["candidates"]) == (None, [])
    assert diagnosis["step_name"] == "Send"


def test_plain_reference_next_to_a_fallback_is_still_required():
    export = n8n({"Send": {"to": "={{ $json.email || $json.mail }}", "id": "={{ $json.id }}",
                           "text": "=Hi {{ $json.name }} ({{ $json.nick ?? '' }})"}},
                 {"Send": [task(1)]})
    assert convert(export)["steps"][0]["required"] == ["id", "name"]


# 4 and 5. Redaction: no leaks, and names and prose stay readable.

@pytest.mark.parametrize("text, leak", [
    ("Authorization: Basic dXNlcjpwYXNz", "dXNlcjpwYXNz"),
    ("authorization: basic YWRtaW46c2VjcmV0", "YWRtaW46c2VjcmV0"),
    ("aws_secret_access_key=wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY", "wJalr"),
    ("Server=db;User Id=sa;Password=Hunter2!;Timeout=3", "Hunter2"),
    ('upstream said {"api_key": "3f9a8b7c6d5e4f3a2b1c"}', "3f9a8b7c"),
    ("upstream said {'client_secret': 'abcdefgh'}", "abcdefgh"),
    ("X-Api-Key: 3f9a8b7c6d5e4f3a2b1c", "3f9a8b7c"),
    ("retry with token=abcd1234efgh please", "abcd1234efgh"),
    ("postgres://bob:p@ss@db.local/x", "ss@db"),
    ("https://bob:ab/cd@host.example.test/x", "ab/cd"),
    ("key sk_live_" + "abcdefgh12345678 used", "abcdefgh12345678"),
])
def test_secrets_inside_text_are_masked(text, leak):
    assert leak not in scrub_text(text)
    assert "[REDACTED]" in scrub_text(text)


def test_header_lists_are_redacted_by_header_name():
    shown = redact({"headers": [
        {"name": "X-API-Key", "value": "3f9a8b7c6d5e4f3a2b1c"},
        {"key": "Authorization", "value": "opaque-credential"},
        {"name": "Accept", "value": "application/json"},
    ]})
    assert [h["value"] for h in shown["headers"]] == ["[REDACTED]", "[REDACTED]", "application/json"]


@pytest.mark.parametrize("text", [
    'Step 2 "Send" requires input "pk_customer_account_id", which it did not receive.',
    "Candidate mapping: sk_customer_reference_code -> pk_customer_account_id",
    "Basic authentication_failed_for_user",
    "Bearer authorization missing; Basic authentication required",
    "Fields it received: token, api_key, password.",
    "see http://localhost:8080/a?user=a@example.test and https://example.test:443/x",
    "Server=db;User Id=sa;Timeout=3",
])
def test_names_and_prose_are_not_masked(text):
    assert scrub_text(text) == text


def test_field_names_survive_redaction_so_the_suggested_mapping_is_usable():
    diagnosis = diagnose({"steps": [{
        "name": "Send", "required": ["pk_customer_account_id"],
        "inputs": {"pk_customer_account_ident": 7, "api_key": "live-secret-value"},
    }]})
    shown = redact(diagnosis)
    assert shown["missing_field"] == "pk_customer_account_id"
    assert shown["observed_keys"] == ["pk_customer_account_ident", "api_key"]
    assert shown["candidates"][0]["source"] == "pk_customer_account_ident"
    assert "Candidate mapping: pk_customer_account_ident -> pk_customer_account_id" in (
        format_diagnosis(shown))


# 6. No consent dialog, no request.

def test_ask_ai_sends_nothing_when_no_request_can_be_described(evidence_page, monkeypatch):
    raw = load_trace(str(DEMO_FIXTURE))
    evidence_page.set_context(raw, redact_trace(raw), diagnose(raw))

    calls = []
    fake_ai = types.ModuleType("plumbdoctor.ai")
    fake_ai.diagnose_with_ai = lambda *args, **kwargs: calls.append(args) or {
        "available": True, "provider": "openai", "text": "sent anyway", "error": None}
    fake_ai.describe_request = lambda diagnosis, home=None: None
    monkeypatch.setitem(sys.modules, "plumbdoctor.ai", fake_ai)

    evidence_page.findChild(QPushButton, "ask-ai").click()
    QApplication.processEvents()

    assert calls == []
    assert "not configured" in evidence_page.findChild(QLabel, "ai-output").text()


# 7. Output files.

def test_report_and_import_refuse_to_overwrite_their_input(tmp_path, capsys):
    trace = tmp_path / "run.json"
    trace.write_text(DEMO_FIXTURE.read_text(encoding="utf-8"), encoding="utf-8")
    before = trace.read_bytes()
    other = tmp_path / "sub" / ".." / "run.json"  # the same file under another spelling
    (tmp_path / "sub").mkdir()

    for args in (["report", str(trace), "--out", str(trace)],
                 ["report", str(trace), "--out", str(other)],
                 ["report", str(DEMO_FIXTURE), "--baseline", str(trace), "--out", str(trace)],
                 ["import", str(trace), "--out", str(other)]):
        assert main(args) == 2, args
        assert "would overwrite the input file" in capsys.readouterr().err
        assert trace.read_bytes() == before


def test_demo_default_report_is_a_fresh_file_each_run(capsys):
    paths = []
    for _ in range(2):
        assert main(["demo"]) == 0
        line = next(x for x in capsys.readouterr().out.splitlines() if x.startswith("Written to "))
        paths.append(Path(line[len("Written to "):]))
    try:
        assert paths[0] != paths[1]
        assert all(p.name != "plumbdoctor-demo-report.html" and p.stat().st_size for p in paths)
    finally:
        for path in paths:
            path.unlink()


# Airflow: a page of a longer task list is not a clean run.

def test_partial_airflow_export_warns_everywhere(tmp_path, capsys):
    export = {"total_entries": 3, "task_instances": [
        {"task_id": "extract", "state": "success", "start_date": "2026-01-01T00:00:00+00:00"},
    ]}
    path = tmp_path / "dag.json"
    path.write_text(json.dumps(export), encoding="utf-8")
    run = load_trace(path)
    diagnosis = diagnose(run)

    assert "Partial export: 1 of 3 task instances" in diagnosis["warnings"][0]
    assert "Warning: Partial export" in format_diagnosis(diagnosis)
    assert "Warning: Partial export" in format_timeline(run, diagnosis)
    for fmt in ("markdown", "html"):
        assert "Warning: Partial export" in render_report({"diagnosis": diagnosis}, fmt)
    main(["diagnose", str(path)])
    main(["timeline", str(path)])
    assert capsys.readouterr().out.count("Warning: Partial export") == 2

    export["total_entries"] = 1
    assert diagnose(_normalize_envelope(convert(export)))["warnings"] == []
