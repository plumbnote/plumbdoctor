"""JUnit reports (one test case per finding) and --format/--out on diagnose and report."""

import json
import os
import xml.etree.ElementTree as ET

import pytest

from plumbdoctor.cli import EXAMPLES, main
from plumbdoctor.diagnose import diagnose
from plumbdoctor.report import format_for, render_report
from plumbdoctor.trace import load_document

FAILED = os.path.join(EXAMPLES, "n8n-crm-sync-failed.json")
OK = os.path.join(EXAMPLES, "n8n-crm-sync-ok.json")


def _payload(path, **extra):
    return dict({"trace_path": path, "diagnosis": diagnose(load_document(path)[0]),
                 "mapping": [], "verify": None}, **extra)


def test_junit_has_one_failing_case_per_finding():
    payload = _payload(FAILED)
    findings = payload["diagnosis"]["findings"]
    suite = ET.fromstring(render_report(payload, "junit")).find("testsuite")
    cases = suite.findall("testcase")
    assert len(cases) == len(findings) == int(suite.get("tests")) == int(suite.get("failures"))
    for case, finding in zip(cases, findings):
        failure = case.find("failure")
        assert failure.get("type") == finding["level"].upper()
        assert failure.get("message") == " ".join(finding["text"].split())


def test_junit_healthy_run_is_one_passing_case():
    suite = ET.fromstring(render_report(_payload(OK), "junit")).find("testsuite")
    (case,) = suite.findall("testcase")
    assert case.get("name") == "No broken handoff" and case.find("failure") is None
    assert suite.get("failures") == "0"


def test_junit_adds_the_repair_and_survives_hostile_text():
    payload = _payload(FAILED, mapping=[{"source": "contact_email", "target": "email"}],
                       verify={"passed": True, "regressions": []})
    payload["diagnosis"]["findings"].append({"level": "inferred", "text": 'a <b>&"\x00\x1b\x08 c'})
    payload["diagnosis"]["warnings"] = ["partial \x01 export"]
    root = ET.fromstring(render_report(payload, "junit"))  # parses: control bytes dropped, text escaped
    names = [c.get("name") for c in root.iter("testcase")]
    assert names[-1].startswith("Repair contact_email -> email")
    assert root.find("testsuite/system-out").text == "partial  export"


def test_junit_masks_secrets():
    payload = _payload(FAILED)
    payload["diagnosis"]["findings"].append({"level": "confirmed", "text": "token Bearer abc123def456ghi789"})
    assert "abc123def456ghi789" not in render_report(payload, "junit")


@pytest.mark.parametrize("name,fmt", [("a.json", "json"), ("a.MD", "markdown"), ("a.htm", "html"),
                                      ("junit.xml", "junit"), ("a.txt", None)])
def test_format_for(name, fmt):
    assert format_for(name) == fmt


@pytest.mark.parametrize("fmt,check", [
    ("junit", lambda t: ET.fromstring(t).tag == "testsuites"),
    ("markdown", lambda t: t.startswith("# PlumbDoctor report")),
    ("html", lambda t: t.startswith("<!DOCTYPE html>")),
    ("json", lambda t: json.loads(t)["missing_field"] == "email"),
])
def test_diagnose_format_to_stdout(capsys, fmt, check):
    assert main(["diagnose", FAILED, "--format", fmt]) == 1
    assert check(capsys.readouterr().out)


def test_diagnose_out_picks_format_from_extension_and_keeps_exit_code(tmp_path, capsys):
    out = tmp_path / "junit.xml"
    assert main(["diagnose", FAILED, "--baseline", OK, "--out", str(out)]) == 1
    assert ET.parse(out).getroot().tag == "testsuites"
    assert capsys.readouterr().out == ""  # the report went to the file
    assert main(["diagnose", OK, "--out", str(tmp_path / "ok.txt")]) == 0  # unknown extension: text
    assert (tmp_path / "ok.txt").read_text(encoding="utf-8").strip().endswith("No broken handoff")


def test_diagnose_rejects_bad_format_and_overwriting_the_input(tmp_path, capsys):
    assert main(["diagnose", FAILED, "--format", "yaml"]) == 2
    assert "--format must be one of" in capsys.readouterr().err
    copy = tmp_path / "run.json"
    copy.write_text(open(FAILED, encoding="utf-8").read(), encoding="utf-8")
    assert main(["diagnose", str(copy), "--out", str(copy)]) == 2
    assert "would overwrite" in capsys.readouterr().err


def test_report_format_overrides_extension(tmp_path):
    out = tmp_path / "report.txt"
    assert main(["report", FAILED, "--map", "contact_email=email", "--format", "junit", "--out", str(out)]) == 0
    assert ET.parse(out).getroot().tag == "testsuites"
    assert main(["report", FAILED, "--format", "pdf", "--out", str(out)]) == 2
