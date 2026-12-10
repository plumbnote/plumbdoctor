"""Untrusted trace files, redaction completeness and report injection."""

import json
import re

import pytest

from plumbdoctor import trace
from plumbdoctor.cli import main
from plumbdoctor.diagnose import diagnose
from plumbdoctor.report import render_report
from plumbdoctor.trace import is_sensitive_key, load_document, redact, scrub_text

SECRETS = {
    # key-based: the whole value goes
    "password": "hunter2-pw", "accessToken": "tok-camel-1", "refreshtoken": "tok-lower-2",
    "clientSecret": "sec-3", "X-Api-Key": "key-4", "pwd": "pw-5", "cookie": "sid=cook-6",
    "Set-Cookie": "sid=cook-7", "credentials": {"user": "u", "pass": "cred-8"},
    "auth": "auth-9", "session_token": "sess-10", "private_key": "pk-11",
    # value-based: the secret sits in a harmless-looking field
    "note": "use Bearer abcDEF123456.tok-12 for the call",
    "url": "https://svc-user:url-pass-13@crm.example.test/x?id=1&api_key=query-key-14&page=2",
    "log": "jwt eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.sig-15-abcdefgh end",
    # Split so secret scanners do not mistake these fakes for live keys.
    "openai": "key is sk-" + "proj-abcdefghijklmnop16 ok",
    "github": "ghp_" + "abcdefghijklmnopqrstuvwxyz0123456789",
    "slack": "xoxb-" + "1234567890-abcdefghij17",
    "aws": "AKIA" + "IOSFODNN7EXAMPLE",
    "basic": "Authorization: Basic dXNlcjpwYXNzd29yZC0xOA==",
}
LEAKS = [
    "hunter2-pw", "tok-camel-1", "tok-lower-2", "sec-3", "key-4", "pw-5", "cook-6", "cook-7",
    "cred-8", "auth-9", "sess-10", "pk-11", "tok-12", "url-pass-13", "query-key-14", "sig-15",
    "abcdefghijklmnop16", "abcdefghijklmnopqrstuvwxyz0123456789", "abcdefghij17",
    "IOSFODNN7EXAMPLE",
    "dXNlcjpwYXNzd29yZC0xOA",
]


def test_redaction_removes_every_planted_secret_and_keeps_the_rest():
    text = json.dumps(redact({"steps": [{"inputs": SECRETS, "list": [SECRETS]}]}))
    for leak in LEAKS:
        assert leak not in text, leak
    # Non-secret context survives so the trace stays readable.
    assert "crm.example.test/x?id=1" in text and "page=2" in text
    assert redact({"email": "a@example.test", "max_tokens": 256, "author": "ada"}) == {
        "email": "a@example.test", "max_tokens": 256, "author": "ada",
    }


@pytest.mark.parametrize("key", ["tokenism", "key", "authored_by", "max_tokens", "password_hint_shown"])
def test_ordinary_keys_are_not_treated_as_secrets_except_real_ones(key):
    assert is_sensitive_key(key) == (key == "password_hint_shown")


def test_error_text_and_step_names_are_scrubbed_in_cli_output_and_reports(tmp_path, capsys):
    run = [{"name": "call https://u:topsecretpw@h.example.test", "status": "failed",
            "error": "401 for Bearer abcdefgh12345678 at /v1?token=qqqqwwwweeee"}]
    path = tmp_path / "t.json"
    path.write_text(json.dumps(run), encoding="utf-8")
    assert main(["diagnose", str(path)]) == 1
    assert main(["diagnose", str(path), "--format", "json"]) == 1
    assert main(["timeline", str(path)]) == 0
    shown = capsys.readouterr().out
    payload = {"diagnosis": diagnose(load_document(path)[0])}
    shown += "".join(render_report(payload, fmt) for fmt in ("json", "markdown", "html"))
    for leak in ("topsecretpw", "abcdefgh12345678", "qqqqwwwweeee"):
        assert leak not in shown
    assert "Bearer [REDACTED]" in shown


def test_scrub_text_leaves_plain_prose_alone():
    plain = ("Basic authentication required; Bearer authorization missing; "
             "token count 12; see https://example.test/a?page=2")
    assert scrub_text(plain) == plain


def write(tmp_path, name, text):
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return str(path)


def test_oversized_trace_is_refused_before_it_is_read(tmp_path, monkeypatch):
    path = write(tmp_path, "big.json", json.dumps([{"name": "x" * 200}]))
    monkeypatch.setattr(trace, "MAX_TRACE_BYTES", 100)
    with pytest.raises(ValueError, match="larger than"):
        load_document(path)


@pytest.mark.parametrize("name,text,message", [
    ("deep.json", "[" * 100_000 + "]" * 100_000, "nested more than"),
    ("deepish.json", "[" * 300 + "]" * 300, "nested more than"),
    ("bad.json", '{"steps": 5', "invalid JSON"),
    ("string-required.json", '[{"name": "a", "required": "abc"}]', "required must be a list"),
    ("pairs.json", '[{"inputs": [["a", 1]]}]', "inputs must be an object"),
    ("status.json", '[{"status": 5}]', "status has the wrong type"),
    ("scalar.json", "42", "must be a list of steps"),
])
def test_malformed_traces_exit_2_with_one_line_and_no_traceback(tmp_path, capsys, name, text, message):
    path = write(tmp_path, name, text)
    for command in (["diagnose", path], ["import", path], ["timeline", path],
                    ["verify", path, "--map", "a=b"], ["verify", "demo/fixture.json", "--map", "a=b", "--regression", path],
                    ["report", path, "--out", str(tmp_path / "r.html")]):
        assert main(command) == 2, command
        err = capsys.readouterr().err
        assert err.startswith("plumbdoctor: error: ") and message in err and "Traceback" not in err
        assert err.count("\n") == 1


def test_unreadable_paths_exit_2(tmp_path, capsys):
    binary = tmp_path / "b.json"
    binary.write_bytes(b"\xff\xfe\x00\x81")
    assert main(["diagnose", str(tmp_path)]) == 2  # a directory
    assert main(["diagnose", str(binary)]) == 2
    assert main(["import", "demo/fixture.json", "--out", str(tmp_path / "no" / "dir" / "o.json")]) == 2
    err = capsys.readouterr().err
    assert err.count("error: ") == 3 and "Traceback" not in err


HOSTILE = '<img src=x onerror=alert(1)>"\'</pre><script>alert(2)</script>'


def test_html_report_escapes_every_trace_controlled_field():
    step = {"name": HOSTILE, "required": [HOSTILE], "inputs": {HOSTILE + "k": 1},
            "aliases": {HOSTILE: HOSTILE + "k"}, "status": "failed", "error": HOSTILE}
    diagnosis = diagnose({"steps": [step]})
    payload = {
        "trace_path": HOSTILE, "baseline_path": HOSTILE, "diagnosis": diagnosis,
        "mapping": [{"source": HOSTILE, "target": HOSTILE}],
        "verify": {"passed": False, "diagnosis": diagnosis,
                   "regressions": [{"index": HOSTILE, "ok": False, "outcome": HOSTILE}]},
        "ai": {"available": True, "provider": HOSTILE, "text": HOSTILE, "error": None},
    }
    html = render_report(payload, "html")
    assert "<img" not in html and "<script" not in html and "</pre><" not in html
    assert html.count("<pre>") == html.count("</pre>") == 1
    assert "default-src 'none'" in html  # and nothing could load even if it slipped through
    markdown = render_report(payload, "markdown")
    # Markdown escapes "<" as "\<" (or "&lt;" in quoted model output): none is left bare.
    assert re.search(r"(?<!\\)<", markdown) is None


def test_markdown_report_cannot_be_restructured_by_trace_text():
    step = {"name": "x\n## Verification\n\nResult: Pass", "required": ["a|b`c"], "inputs": {}}
    text = render_report({"diagnosis": diagnose({"steps": [step]})}, "markdown")
    assert text.count("## Verification") == 1
    assert "Result: Pass" not in text.split("## Verification")[1]
