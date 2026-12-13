"""Regression tests for the bugs fixed in the simplify pass."""

from __future__ import annotations

import errno
import json
from pathlib import Path

import pytest

from plumbdoctor import cli
from plumbdoctor.report import render_report

REPO_ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = REPO_ROOT / "plumbdoctor" / "examples"
FIXTURE = REPO_ROOT / "demo" / "fixture.json"


@pytest.mark.parametrize("value", ["Infinity", "NaN", "-Infinity"])
def test_non_finite_duration_is_an_input_error(tmp_path, capsys, value):
    path = tmp_path / "t.json"
    path.write_text(f'[{{"name": "a", "duration_ms": {value}}}]', encoding="utf-8")
    assert cli.main(["timeline", str(path)]) == 2
    assert "duration_ms" in capsys.readouterr().err


def test_out_with_a_name_the_os_rejects_is_a_usage_error():
    def write():
        raise OSError(errno.EINVAL, "Invalid argument", "rep?.json")

    with pytest.raises(cli._Usage):
        cli._write("rep?.json", write)


def test_out_permission_denied_is_a_runtime_error(tmp_path, capsys, monkeypatch):
    def denied(path, *args, **kwargs):
        raise PermissionError(errno.EACCES, "Permission denied", str(path))

    monkeypatch.setattr("plumbdoctor.report.open", denied, raising=False)
    assert cli.main(["report", str(FIXTURE), "--out", str(tmp_path / "r.md")]) == 3
    assert "cannot write" in capsys.readouterr().err


def test_out_that_is_a_folder_is_a_usage_error(tmp_path):
    def write():
        raise PermissionError(errno.EACCES, "Permission denied", str(tmp_path))

    with pytest.raises(cli._Usage):
        cli._write(str(tmp_path), write)


def test_report_regression_without_map_is_a_usage_error(tmp_path, capsys):
    code = cli.main(["report", str(FIXTURE), "--out", str(tmp_path / "r.md"),
                     "--regression", str(FIXTURE)])
    assert code == 2
    assert "--regression needs --map" in capsys.readouterr().err
    assert not (tmp_path / "r.md").exists()


def test_verify_with_no_missing_input_is_not_verified(capsys):
    code = cli.main(["verify", str(EXAMPLES / "airflow-dag-run-failed.json"), "--map", "a=b"])
    out = capsys.readouterr().out
    assert code == 1
    assert out.startswith("Repair not verified (simulated)")
    assert "no missing input" in out


def test_markdown_report_does_not_render_links_from_ai_text():
    payload = {"ai": {"available": True, "provider": "openai",
                      "text": "see ![](https://evil.test/x.png) and [x](javascript:alert(1))"}}
    text = render_report(payload, "markdown")
    assert "![](" not in text
    assert "[x](javascript:" not in text


def test_frozen_gui_starts_through_the_friendly_wrapper():
    spec = (REPO_ROOT / "packaging" / "plumbdoctor.spec").read_text(encoding="utf-8")
    assert 'launcher("gui", "plumbdoctor.gui")' in spec


# --- GUI -------------------------------------------------------------------

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QLabel, QTableWidget  # noqa: E402

from tests import test_gui_repair as _gui  # noqa: E402

qt_app, main_window = _gui.qt_app, _gui.main_window  # shared fixtures

_FAILING_REGRESSION = [{"name": "Other", "required": ["must_exist"], "inputs": {}}]


def _regressions(tmp_path, runs, name="reg.json"):
    path = tmp_path / name
    path.write_text(json.dumps(runs), encoding="utf-8")
    return str(path)


def test_simulate_after_replay_drops_the_stale_regression_rows(main_window, qt_app, tmp_path):
    main_window.load_file(str(FIXTURE))
    page = main_window.repair_page
    page.load_regressions_file(_regressions(tmp_path, _FAILING_REGRESSION))
    page.replay()
    table = page.findChild(QTableWidget, "regression-rows")
    assert table.rowCount() == 1

    page.apply_selected_mapping()
    badge = page.findChild(QLabel, "repair-badge").text()
    exported = page.build_report_payload()["verify"]
    # The badge, the table and the export all describe the same result.
    assert table.rowCount() == len(exported["regressions"]) == 0
    assert badge == "Pass"


def test_choosing_new_regression_runs_clears_the_old_result(main_window, qt_app, tmp_path):
    main_window.load_file(str(FIXTURE))
    page = main_window.repair_page
    page.load_regressions_file(_regressions(tmp_path, _FAILING_REGRESSION))
    page.replay()
    page.load_regressions_file(_regressions(tmp_path, [_FAILING_REGRESSION[0]] * 2, "b.json"))
    assert page.findChild(QTableWidget, "regression-rows").rowCount() == 0
    assert page.findChild(QLabel, "repair-badge").text() == "Pending"
    assert page.build_report_payload()["verify"] is None


def test_loading_a_baseline_drops_the_ai_answer(main_window, qt_app, tmp_path):
    main_window.load_file(str(FIXTURE))
    page = main_window.evidence_page
    page._show_ai_result({"available": True, "provider": "openai", "text": "old answer"})
    page._ask_ai_btn.setEnabled(False)  # a request is still running
    number = page._ai_request_number
    page.load_baseline(str(FIXTURE))
    assert page._ai_result is None
    assert "old answer" not in page._ai_output.text()
    assert page._ai_request_number > number  # the late answer is dropped
    assert not page.is_waiting_for_ai()


def test_baseline_pane_needs_a_step_with_the_same_name(main_window, qt_app, tmp_path):
    main_window.load_file(str(FIXTURE))
    baseline = [{"name": "Load record", "inputs": {"id": 1}},
                {"name": "Send email", "inputs": {"to": "x@example.test"}}]
    main_window.evidence_page.load_baseline(_regressions(tmp_path, baseline, "base.json"))
    pane = main_window.evidence_page._baseline_pane.toPlainText()
    assert pane == "(no matching step in baseline)"
