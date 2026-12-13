"""Regression tests for the round-2 strict review (PD-xx IDs in the PR)."""

import json
from pathlib import Path

import pytest

from plumbdoctor.cli import main
from plumbdoctor.diagnose import diagnose, format_duration, format_timeline
from plumbdoctor.importers import _json_refs, convert
from plumbdoctor.repair import format_verify, verify
from plumbdoctor.trace import is_sensitive_key, load_document, redact

EXAMPLES = Path(__file__).resolve().parent.parent / "plumbdoctor" / "examples"
N8N_FAILED = EXAMPLES / "n8n-crm-sync-failed.json"
N8N_OK = EXAMPLES / "n8n-crm-sync-ok.json"


def write(tmp_path, name, value):
    path = tmp_path / name
    path.write_text(value if isinstance(value, str) else json.dumps(value), encoding="utf-8")
    return str(path)


# PD-02: an empty run is not healthy.
@pytest.mark.parametrize("value", [
    [], {"steps": []}, {"messages": [{"role": "user", "content": "hi"}]},
])
def test_empty_trace_exits_2_not_0(tmp_path, capsys, value):
    path = write(tmp_path, "empty.json", value)
    for command in (["diagnose", path], ["timeline", path], ["verify", path, "--map", "a=b"]):
        assert main(command) == 2, command
        err = capsys.readouterr().err
        assert "has no steps" in err and err.count("\n") == 1


def test_empty_regression_run_is_refused_too(tmp_path, capsys):
    path = write(tmp_path, "regs.json", {"runs": [[{"name": "a"}], []]})
    assert main(["verify", "demo/fixture.json", "--map", "contact_email=email",
                 "--regression", path]) == 2
    assert "run 2 of the trace has no steps" in capsys.readouterr().err


# PD-17: help on every subcommand.
@pytest.mark.parametrize("args", [["diagnose", "--help"], ["diagnose", "-h"], ["demo", "--help"],
                                  ["verify", "x.json", "--help"]])
def test_subcommand_help_exits_0(capsys, args):
    assert main(args) == 0
    out = capsys.readouterr().out
    assert out.startswith("usage:") and "exit codes" in out and "2    usage or input error" in out


# PD-18, PD-19, PD-38: errors name the real problem.
def test_cli_error_messages(tmp_path, capsys):
    assert main(["report", "demo/fixture.json", "--out", str(tmp_path / "no" / "r.html")]) == 2
    assert "cannot write" in capsys.readouterr().err
    assert main(["diagnose", str(tmp_path)]) == 2
    assert "is a folder" in capsys.readouterr().err
    assert main(["report", "demo/fixture.json", "--out", str(tmp_path / "r.pdf")]) == 2
    assert ".json, .md, .html or .xml" in capsys.readouterr().err
    assert not (tmp_path / "r.pdf").exists()
    assert main(["diagnose", "demo/fixture.json", "--run", "1", "--run", "2"]) == 2
    assert "given more than once" in capsys.readouterr().err
    assert main(["verify", "demo/fixture.json", "--map", "nope=email"]) == 1
    assert "SOURCE 'nope' does not occur" in capsys.readouterr().err


# PD-32: the baseline run can be picked.
def test_baseline_run_picks_a_run(tmp_path, capsys):
    good = json.loads(N8N_OK.read_text(encoding="utf-8"))
    failed = json.loads(N8N_FAILED.read_text(encoding="utf-8"))
    path = write(tmp_path, "two.json", {"data": [failed, good]})
    assert main(["diagnose", str(N8N_FAILED), "--baseline", path, "--baseline-run", "2"]) == 1
    assert "The baseline run did receive" in capsys.readouterr().out
    assert main(["diagnose", str(N8N_FAILED), "--baseline-run", "2"]) == 2
    assert main(["diagnose", str(N8N_FAILED), "--baseline", path, "--baseline-run", "3"]) == 2


# PD-03: the regression check says what it cannot check, and uses the baseline.
def _emptied(envelope):
    for step in envelope["steps"]:
        step["inputs"] = {}
    return envelope


def test_regression_without_error_or_baseline_is_not_checked():
    failed = load_document(N8N_FAILED)[0]
    empty_ok = _emptied(load_document(N8N_OK)[0])
    result = verify(failed, [("contact_email", "email")], [empty_ok])
    assert result["regressions"][0]["checked"] is False
    text = format_verify(result)
    assert "Regression 1 not checked" in text and "were not checked" in text


def test_unchecked_regressions_do_not_verify_a_repair_and_say_so():
    from plumbdoctor.report import _verify_lines

    failed = {"steps": [{"name": "s", "status": "failed", "required": ["email"],
                         "inputs": {"contact_email": "a@b"}}]}
    unchecked = {"contract": "inferred", "steps": [{"name": "s", "inputs": {"contact_email": "a@b"}}]}
    result = verify(failed, [("contact_email", "email")], [unchecked])
    assert not result["passed"] and result["regressions"][0]["checked"] is False
    assert "Repair not verified (simulated); 1 regression run(s) not checked" in format_verify(result)
    assert _verify_lines(result)[0][1] == "Result: Not verified (simulation; 1 regression run(s) not checked)"
    # and the CLI exits 1, never 0, for it
    import tempfile

    with tempfile.TemporaryDirectory() as d:
        f, r = write(Path(d), "f.json", failed), write(Path(d), "r.json", unchecked)
        assert main(["verify", f, "--map", "contact_email=email", "--regression", r]) == 1


def test_regression_with_baseline_is_compared_against_it():
    failed = load_document(N8N_FAILED)[0]
    baseline = load_document(N8N_OK)[0]
    empty_ok = _emptied(load_document(N8N_OK)[0])
    result = verify(failed, [("contact_email", "email")], [empty_ok], baseline)
    reg = result["regressions"][0]
    assert reg["checked"] and not reg["ok"] and reg["outcome"] == "still missing an input"
    assert not result["passed"]


# PD-33: whether an n8n field is needed is inferred, not confirmed.
def test_inferred_contract_without_baseline_says_field_may_be_optional():
    result = verify(load_document(N8N_FAILED)[0], [("contact_email", "email")], [])
    levels = {f["text"].split(":")[0]: f["level"] for f in result["diagnosis"]["findings"]}
    assert levels["This tool does not declare required inputs"] == "inferred"


# PD-13: None/True/"" in the baseline is no evidence.
def test_baseline_value_ignores_non_specific_values():
    failed = {"steps": [{"name": "s", "required": ["email"],
                         "inputs": {"opt_in": True, "notes": None, "flag": 1, "x": "a@b"}}]}
    for value in (None, True, ""):
        baseline = {"steps": [{"name": "s", "inputs": {"email": value}}]}
        reasons = {c["reason"] for c in diagnose(failed, baseline)["candidates"]}
        assert "baseline_value" not in reasons, value
    baseline = {"steps": [{"name": "s", "inputs": {"email": "a@b"}}]}
    assert diagnose(failed, baseline)["candidates"][0]["source"] == "x"


# PD-14: no scientific notation.
@pytest.mark.parametrize("ms,text", [(1, "1 ms"), (412, "412 ms"), (12300, "12.3 s"),
                                     (245000, "4 min 5 s"), (3723000, "1 h 2 min"),
                                     (86400000, "24 h 0 min")])
def test_format_duration(ms, text):
    assert format_duration(ms) == text


def test_timeline_has_no_scientific_notation():
    line = format_timeline({"steps": [{"name": "t", "duration_ms": 3723000}]})
    assert "e+" not in line and "1 h 2 min" in line


# PD-11: $input forms are this node's input; another node's output is not checked.
def test_n8n_input_references():
    found = _json_refs('={{ $input.item.json.email }} {{ $input.first().json["name"] }} '
                       '{{ $("A").item.json.other }} {{ $json.id }}', {})
    assert list(found) == ["email", "name", "id"]


# PD-12: plain-text tool errors and is_error count as failures.
@pytest.mark.parametrize("result", [
    {"role": "tool", "tool_call_id": "1", "content": "Error: upstream 500"},
    {"role": "tool", "tool_call_id": "1", "content": "Traceback (most recent call last)"},
    {"role": "tool", "tool_call_id": "1", "content": "boom", "is_error": True},
])
def test_chat_plain_text_tool_errors(result):
    data = {"messages": [{"role": "assistant", "tool_calls": [
        {"id": "1", "function": {"name": "f", "arguments": "{}"}}]}, result]}
    assert convert(data)["steps"][0]["status"] == "failed"


def test_chat_is_error_content_blocks_keep_their_text():
    data = {"messages": [{"role": "assistant", "tool_calls": [
        {"id": "1", "function": {"name": "f", "arguments": "{}"}}]},
        {"role": "tool", "tool_call_id": "1", "is_error": True,
         "content": [{"type": "text", "text": "quota exceeded"}]}]}
    step = convert(data)["steps"][0]
    assert step["status"] == "failed" and step["error"] == "quota exceeded"


def test_chat_ordinary_text_result_is_not_an_error():
    data = {"messages": [{"role": "assistant", "tool_calls": [
        {"id": "1", "function": {"name": "f", "arguments": "{}"}}]},
        {"role": "tool", "tool_call_id": "1", "content": "Errors found: 0"}]}
    assert convert(data)["steps"][0]["status"] == "ok"


# PD-15: common secret shapes and key names.
@pytest.mark.parametrize("key", ["session_id", "sessionId", "Ocp-Apim-Subscription-Key",
                                 "passcode", "otp", "dsn", "connectionString", "AccountKey"])
def test_more_sensitive_keys(key):
    assert is_sensitive_key(key)


@pytest.mark.parametrize("text,secret", [
    ("DefaultEndpointsProtocol=https;AccountKey=abc123def456==;", "abc123def456"),
    ("-----BEGIN RSA PRIVATE KEY-----MIIEowIBAAKCAQEA\n-----END RSA PRIVATE KEY-----", "MIIEow"),
    ("key sk-" + "a" * 40, "a" * 40),
])
def test_more_secret_values(text, secret):
    assert secret not in redact(text)


def test_ordinary_keys_stay_readable():
    for key in ("session", "account", "email", "pk_customer_account_id"):
        assert not is_sensitive_key(key)
