"""Importers, recorded-error diagnosis and the bundled examples, on real fixture files."""

import json
from pathlib import Path

import pytest

from plumbdoctor.cli import main
from plumbdoctor.diagnose import diagnose, format_timeline
from plumbdoctor.importers import convert, detect
from plumbdoctor.repair import load_regressions, verify
from plumbdoctor.trace import load_document, load_trace

EXAMPLES = Path(__file__).resolve().parent.parent / "plumbdoctor" / "examples"
N8N_FAILED = EXAMPLES / "n8n-crm-sync-failed.json"
N8N_OK = EXAMPLES / "n8n-crm-sync-ok.json"
N8N_REGRESSIONS = EXAMPLES / "n8n-crm-sync-regressions.json"


def levels(diagnosis):
    return [finding["level"] for finding in diagnosis["findings"]]


def test_n8n_execution_becomes_steps_in_execution_order():
    run = load_trace(N8N_FAILED)
    assert run["source"] == "n8n"
    assert [s["name"] for s in run["steps"]] == [
        "CRM webhook", "Load CRM record", "Only active contacts", "Add Mailchimp subscriber",
    ]
    last = run["steps"][-1]
    assert last["status"] == "failed"
    assert "valid email address" in last["error"]
    # Required inputs come from the node's own $json expressions...
    assert last["required"] == ["email", "first_name", "last_name", "phone"]
    # ...and inputs from the item the previous node handed over.
    assert "contact_email" in last["inputs"] and "email" not in last["inputs"]
    assert last["duration_ms"] == 409 and last["started_at"].startswith("2026-11-30T02:00:04")


def test_n8n_diagnosis_separates_confirmed_from_inferred():
    diagnosis = diagnose(load_trace(N8N_FAILED), load_trace(N8N_OK))
    assert not diagnosis["ok"]
    assert (diagnosis["step_name"], diagnosis["missing_field"]) == ("Add Mailchimp subscriber", "email")
    # phone is referenced too, but the good run lacked it as well: optional, not a break.
    assert diagnosis["missing_fields"] == ["email"]
    assert diagnosis["candidates"][0]["source"] == "contact_email"
    assert diagnosis["candidates"][0]["reason"] == "baseline_value"
    assert levels(diagnosis) == ["confirmed", "confirmed", "confirmed", "inferred", "inferred"]
    assert diagnosis["error_step_name"] == "Add Mailchimp subscriber"


def test_n8n_without_baseline_picks_the_field_with_evidence():
    diagnosis = diagnose(load_trace(N8N_FAILED))
    assert diagnosis["missing_fields"] == ["email", "phone"]
    assert diagnosis["missing_field"] == "email"


def test_successful_n8n_run_with_an_unused_reference_is_not_broken():
    assert diagnose(load_trace(N8N_OK))["ok"]


def test_repair_simulation_on_the_n8n_example():
    failed, baseline = load_trace(N8N_FAILED), load_trace(N8N_OK)
    regressions = load_regressions(N8N_REGRESSIONS)
    assert len(regressions) == 2
    result = verify(failed, [("contact_email", "email")], regressions, baseline)
    assert result["passed"]
    assert [r["outcome"] for r in result["regressions"]] == [
        "fixed by the mapping", "inputs already satisfied",
    ]
    # A wrong mapping is rejected: the failed run and the first regression still miss email.
    wrong = verify(failed, [("first_name", "name")], regressions, baseline)
    assert not wrong["passed"] and not wrong["regressions"][0]["ok"]


def test_mapping_that_contradicts_a_good_run_is_a_conflict():
    step = {"name": "s", "required": ["email"], "inputs": {"backup_email": "b@example.test"}}
    good = {"steps": [dict(step, inputs={"email": "a@example.test", "backup_email": "b@example.test"})]}
    result = verify({"steps": [step]}, [("backup_email", "email")], [good])
    assert not result["passed"]
    assert result["regressions"][0]["outcome"].startswith("conflict")


def test_airflow_task_instances_give_a_status_timeline():
    run = load_trace(EXAMPLES / "airflow-dag-run-failed.json")
    assert [(s["name"], s["status"]) for s in run["steps"]] == [
        ("extract_orders", "ok"), ("validate_schema", "failed"),
        ("notify_slack", "upstream_failed"), ("load_warehouse", "upstream_failed"),
    ]
    diagnosis = diagnose(run)
    assert (diagnosis["ok"], diagnosis["step_name"]) == (False, "validate_schema")
    assert diagnosis["missing_field"] is None and diagnosis["candidates"] == []
    assert levels(diagnosis) == ["confirmed", "inferred"]
    assert "<- first broken handoff: recorded error" in format_timeline(run, diagnosis)


def test_openai_tool_call_transcript():
    run = load_trace(EXAMPLES / "agent-tool-calls-failed.json")
    assert [s["name"] for s in run["steps"]] == ["lookup_customer", "create_refund"]
    diagnosis = diagnose(run)
    assert (diagnosis["step_name"], diagnosis["missing_field"]) == ("create_refund", "order_id")
    assert diagnosis["candidates"][0]["source"] == "order"
    assert "missing required argument" in diagnosis["error"]


def test_tool_call_with_unparseable_arguments_is_a_failed_step():
    run = convert({"messages": [{"role": "assistant", "tool_calls": [
        {"id": "c1", "function": {"name": "f", "arguments": "{not json"}}]}]})
    assert run["steps"][0]["status"] == "failed"


def test_native_and_unknown_shapes_are_not_claimed():
    assert detect([{"name": "s"}]) is None
    assert detect({"steps": [], "messages": []}) is None
    assert detect({"scenario": {"modules": []}}) is None  # e.g. a Make blueprint


@pytest.mark.parametrize("bad", [
    {"data": {"resultData": {"runData": {"A": [{"source": 5, "startTime": "x"}]}}}, "workflowData": 3},
    {"task_instances": [{"task_id": 7, "duration": "long"}, 4]},
    {"messages": [{"role": "tool", "tool_call_id": ["unhashable"]}, 3]},
    {"messages": [], "tools": [{"function": {"name": "f", "parameters": {"required": "abc"}}}]},
])
def test_malformed_exports_never_raise_anything_but_value_error(bad, tmp_path):
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(bad), encoding="utf-8")
    try:
        load_document(path)
    except ValueError:
        pass


def test_recorded_error_before_a_missing_input_wins():
    run = {"steps": [
        {"name": "a", "status": "failed", "error": "boom"},
        {"name": "b", "required": ["x"], "inputs": {}},
    ]}
    diagnosis = diagnose(load_document_from(run))
    assert (diagnosis["step_name"], diagnosis["missing_field"]) == ("a", None)


def test_missing_input_before_the_recorded_error_is_the_first_broken_handoff():
    run = {"steps": [
        {"name": "map", "required": ["email"], "inputs": {"contact_email": "a@example.test"}, "status": "ok"},
        {"name": "send", "required": [], "inputs": {}, "status": "failed", "error": "400"},
    ]}
    diagnosis = diagnose(load_document_from(run))
    assert (diagnosis["step_name"], diagnosis["error_step_name"]) == ("map", "send")
    assert any("Step 2" in f["text"] and f["level"] == "inferred" for f in diagnosis["findings"])


def load_document_from(run):
    from plumbdoctor.trace import _normalize_envelope

    return _normalize_envelope(run)


def test_list_of_runs_and_api_list_wrapper_load_as_many_runs(tmp_path):
    execution = json.loads(N8N_OK.read_text(encoding="utf-8"))
    path = tmp_path / "list.json"
    path.write_text(json.dumps({"data": [execution, execution], "nextCursor": None}), encoding="utf-8")
    assert len(load_document(path)) == 2
    path.write_text(json.dumps([{"steps": [{"name": "t"}]}, [{"name": "s"}]]), encoding="utf-8")
    assert len(load_document(path)) == 2


def test_demo_command_runs_the_whole_journey(tmp_path, capsys):
    out = tmp_path / "report.html"
    assert main(["demo", "--out", str(out)]) == 0
    text = capsys.readouterr().out
    for expected in ("Recognized as: n8n execution", "[CONFIRMED]", "[INFERRED]",
                     "Map contact_email -> email", "Repair verified (simulated)",
                     "Regression 1 passed: fixed by the mapping", "No workflow was re-run"):
        assert expected in text
    report = out.read_text(encoding="utf-8")
    assert "CONFIRMED: Step 4" in report and "Result: Pass (simulation)" in report


def test_report_command_writes_markdown(tmp_path, capsys):
    out = tmp_path / "r.md"
    code = main(["report", str(N8N_FAILED), "--baseline", str(N8N_OK), "--map", "contact_email=email",
                 "--regression", str(N8N_REGRESSIONS), "--out", str(out)])
    assert code == 0
    text = out.read_text(encoding="utf-8")
    assert "- INFERRED:" in text and "- Regression 1: passed (fixed by the mapping)" in text


def test_run_option_selects_a_run(capsys):
    assert main(["diagnose", str(N8N_REGRESSIONS)]) == 1
    assert main(["diagnose", str(N8N_REGRESSIONS), "--run", "2"]) == 0
    assert main(["diagnose", str(N8N_REGRESSIONS), "--run", "3"]) == 2
    assert "--run must be between 1 and 2" in capsys.readouterr().err


def test_baseline_with_other_step_names_does_not_hide_a_missing_field():
    failed = load_trace(N8N_FAILED)
    renamed = load_trace(N8N_OK)
    for step in renamed["steps"]:
        step["name"] = "old " + step["name"]
        step["inputs"] = {}
    assert diagnose(failed, renamed)["missing_fields"] == ["email", "phone"]
