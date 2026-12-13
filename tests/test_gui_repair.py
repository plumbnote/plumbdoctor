"""GUI tests for the Repair page and end-to-end MainWindow workflow (offscreen Qt)."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import (
    QApplication,
    QLabel,
    QPushButton,
    QTableWidget,
    QWidget,
)

from plumbdoctor.gui.main_window import MainWindow
from plumbdoctor.gui.theme import THEME_KEY, build_stylesheet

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
def main_window(qt_app, tmp_path):
    ini_path = str(tmp_path / "settings.ini")
    settings = QSettings(ini_path, QSettings.Format.IniFormat)
    settings.clear()
    settings.setValue(THEME_KEY, "dark")
    window = MainWindow(
        settings=settings,
        providers_path=tmp_path / "providers.json",
        settings_path=tmp_path / "settings.json",
    )
    window.show()
    qt_app.processEvents()
    yield window
    window.close()
    settings.clear()


def test_end_to_end_apply_mapping_and_replay_pass(main_window, qt_app, tmp_path):
    main_window.load_file(str(DEMO_FIXTURE))
    qt_app.processEvents()

    assert main_window.findChild(QWidget, "broken-step") is not None

    original_raw = copy.deepcopy(main_window.trace_page._raw_envelope)

    apply_btn = main_window.repair_page.findChild(QPushButton, "apply-mapping")
    assert apply_btn is not None
    apply_btn.click()
    qt_app.processEvents()

    # Original raw envelope must never be mutated.
    assert main_window.trace_page._raw_envelope == original_raw

    healthy_regression = [
        {
            "name": "Load record",
            "required": ["id"],
            "inputs": {"id": 401},
            "aliases": {},
        },
        {
            "name": "Sync customer",
            "required": ["email"],
            "inputs": {"email": "ok@example.test"},
            "aliases": {},
        },
    ]
    reg_path = tmp_path / "healthy_regression.json"
    reg_path.write_text(json.dumps(healthy_regression), encoding="utf-8")

    main_window.repair_page.load_regressions_file(str(reg_path))
    replay_btn = main_window.repair_page.findChild(QPushButton, "replay")
    assert replay_btn is not None
    replay_btn.click()
    qt_app.processEvents()

    badge = main_window.repair_page.findChild(QLabel, "repair-badge")
    assert badge is not None
    assert badge.text() == "Pass"

    reg_table = main_window.repair_page.findChild(QTableWidget, "regression-rows")
    assert reg_table is not None
    assert reg_table.rowCount() == 1
    assert reg_table.item(0, 3).text() == "Pass"


def test_replay_failing_regression_sets_badge_fail(main_window, qt_app, tmp_path):
    main_window.load_file(str(DEMO_FIXTURE))
    qt_app.processEvents()

    failing_regression = [
        {
            "name": "Broken regression",
            "required": ["must_exist"],
            "inputs": {},
            "aliases": {},
        }
    ]
    reg_path = tmp_path / "failing_regression.json"
    reg_path.write_text(json.dumps(failing_regression), encoding="utf-8")

    main_window.repair_page.load_regressions_file(str(reg_path))
    main_window.repair_page.replay()
    qt_app.processEvents()

    badge = main_window.repair_page.findChild(QLabel, "repair-badge")
    assert badge is not None
    assert badge.text() == "Fail"

    reg_table = main_window.repair_page.findChild(QTableWidget, "regression-rows")
    assert reg_table is not None
    assert reg_table.rowCount() == 1
    assert reg_table.item(0, 3).text() == "Fail"


def test_export_json_and_markdown_reports(main_window, qt_app, tmp_path):
    main_window.load_file(str(DEMO_FIXTURE))
    qt_app.processEvents()

    healthy_regression = [
        {
            "name": "Sync customer",
            "required": ["email"],
            "inputs": {"email": "ok@example.test"},
            "aliases": {},
        }
    ]
    reg_path = tmp_path / "reg.json"
    reg_path.write_text(json.dumps(healthy_regression), encoding="utf-8")

    main_window.repair_page.apply_selected_mapping()
    main_window.repair_page.load_regressions_file(str(reg_path))
    main_window.repair_page.replay()
    qt_app.processEvents()

    json_out = tmp_path / "report.json"
    md_out = tmp_path / "report.md"

    main_window.repair_page.export_report(str(json_out))
    main_window.repair_page.export_report(str(md_out))

    json_text = json_out.read_text(encoding="utf-8")
    assert json_text.endswith("\n")
    parsed = json.loads(json_text)
    for key in ("trace_path", "baseline_path", "diagnosis", "mapping", "verify", "ai"):
        assert key in parsed
    assert parsed["verify"]["passed"] is True

    md_text = md_out.read_text(encoding="utf-8")
    assert md_text.endswith("\n")
    assert len(md_text.strip()) > 0


def test_repair_page_keeps_baseline_diagnosis_on_trace_reload(
    main_window, qt_app, tmp_path
):
    baseline = [
        {
            "name": "Sync customer",
            "required": ["email"],
            "inputs": {"email": "customer@example.test"},
            "aliases": {},
        }
    ]
    baseline_path = tmp_path / "baseline.json"
    baseline_path.write_text(json.dumps(baseline), encoding="utf-8")

    # Trace with an unrelated key name whose value matches the baseline email.
    trace = [
        {
            "name": "Sync customer",
            "required": ["email"],
            "inputs": {"addr": "customer@example.test"},
            "aliases": {},
        }
    ]
    trace_path = tmp_path / "trace_baseline_only.json"
    trace_path.write_text(json.dumps(trace), encoding="utf-8")

    main_window.evidence_page.load_baseline(str(baseline_path))
    main_window.load_file(str(trace_path))
    qt_app.processEvents()

    assert main_window.repair_page._diagnosis is not None
    candidates = main_window.repair_page._diagnosis["candidates"]
    assert candidates
    assert candidates[0]["source"] == "addr"
    assert candidates[0]["reason"] == "baseline_value"
    assert main_window.repair_page._selected_mapping == ("addr", "email")


def test_changing_mapping_clears_stale_verify_result(
    main_window, qt_app, tmp_path
):
    main_window.load_file(str(DEMO_FIXTURE))
    qt_app.processEvents()

    healthy_regression = [
        {
            "name": "Sync customer",
            "required": ["email"],
            "inputs": {"email": "ok@example.test"},
            "aliases": {},
        }
    ]
    reg_path = tmp_path / "reg_stale.json"
    reg_path.write_text(json.dumps(healthy_regression), encoding="utf-8")

    main_window.repair_page.load_regressions_file(str(reg_path))
    main_window.repair_page.replay()
    qt_app.processEvents()

    badge = main_window.repair_page.findChild(QLabel, "repair-badge")
    reg_table = main_window.repair_page.findChild(QTableWidget, "regression-rows")
    assert badge.text() == "Pass"
    assert reg_table.rowCount() == 1
    assert main_window.repair_page.build_report_payload()["verify"] is not None

    main_window.repair_page.set_selected_mapping("other_key", "email")
    qt_app.processEvents()

    assert badge.text() == "Pending"
    assert reg_table.rowCount() == 0
    assert main_window.repair_page.build_report_payload()["verify"] is None



def test_open_example_runs_the_whole_journey(main_window, qt_app, tmp_path):
    from PySide6.QtCore import Qt

    main_window.trace_page.findChild(QPushButton, "open-example").click()
    qt_app.processEvents()

    # Trace: the importer was recognized and the broken step is marked.
    assert "n8n execution" in main_window.trace_page._path_label.text()
    assert main_window.trace_page._path_label.toolTip().endswith(".json")
    broken = main_window.trace_page.findChild(QWidget, "broken-step")
    shown = " ".join(label.text() for label in broken.findChildren(QLabel))
    assert "Add Mailchimp subscriber" in shown and "missing: email" in shown
    assert "[INFERRED]" in main_window.trace_page.inspector_text()

    # Evidence: confirmed facts and inferred causes are told apart.
    findings = main_window.evidence_page.findings_text().splitlines()
    assert [line.split("]")[0] for line in findings] == [
        "[CONFIRMED", "[CONFIRMED", "[CONFIRMED", "[INFERRED", "[INFERRED",
    ]
    assert main_window.evidence_page.selected_candidate() == ("contact_email", "email")

    # Repair: simulated on the failed run and both bundled regression runs.
    main_window.repair_page.findChild(QPushButton, "replay").click()
    qt_app.processEvents()
    assert main_window.repair_page.findChild(QLabel, "repair-badge").text() == "Pass"
    table = main_window.repair_page.findChild(QTableWidget, "regression-rows")
    assert [table.item(row, 4).text() for row in range(table.rowCount())] == [
        "fixed by the mapping", "inputs already satisfied",
    ]
    notes = main_window.repair_page.findChild(QLabel, "repair-notes")
    assert "No workflow was re-run" in notes.text()
    assert notes.textFormat() == Qt.TextFormat.PlainText

    out = tmp_path / "example.html"
    main_window.repair_page.export_report(str(out))
    assert "CONFIRMED: Step 4" in out.read_text(encoding="utf-8")


def test_bad_file_from_the_dialog_shows_an_inline_error_and_keeps_the_current_trace(
    main_window, qt_app, tmp_path
):
    main_window.load_file(str(DEMO_FIXTURE))
    bad = tmp_path / "bad.json"
    bad.write_text('{"steps": 5', encoding="utf-8")

    main_window.trace_page.open_path(str(bad))
    assert "Could not open bad.json" in main_window.trace_page.error_text()
    main_window.trace_page.open_path(str(tmp_path / "missing.json"))
    assert "Could not open missing.json" in main_window.trace_page.error_text()

    assert str(DEMO_FIXTURE) == main_window.trace_page._path_label.toolTip()
    assert main_window.findChild(QWidget, "broken-step") is not None
    main_window.load_file(str(DEMO_FIXTURE))
    assert main_window.trace_page.error_text() == ""  # resolved: the banner goes away


def test_html_in_a_trace_is_shown_as_text(main_window, qt_app, tmp_path):
    from PySide6.QtCore import Qt

    hostile = tmp_path / "hostile.json"
    hostile.write_text(json.dumps([{
        "name": "<img src='file:///c:/x.png'><b>bold</b>", "required": ["<i>f</i>"],
        "inputs": {"<u>k</u>": "<a href='https://evil.example.test'>click</a>"},
    }]), encoding="utf-8")
    main_window.load_file(str(hostile))
    qt_app.processEvents()

    labels = main_window.trace_page.findChildren(QLabel)
    with_markup = [label for label in labels if "<" in label.text()]
    assert with_markup
    assert all(label.textFormat() == Qt.TextFormat.PlainText for label in with_markup)


def test_simulate_scrolls_the_preview_to_the_mapped_field(main_window, qt_app):
    """The repaired step sits far down a long trace; the preview must show it, not line 1."""
    main_window.resize(1280, 800)
    main_window.load_example()
    qt_app.processEvents()
    main_window.repair_page.findChild(QPushButton, "apply-mapping").click()
    qt_app.processEvents()

    preview = main_window.repair_page._preview
    assert preview.firstVisibleBlock().blockNumber() > 0
    assert preview.textCursor().block().text().strip().startswith('"email": ')


def test_sidebar_label_has_no_box_behind_it(main_window, qt_app):
    label = main_window.findChild(QLabel, "provider-status")
    sidebar = label.parentWidget()
    qt_app.processEvents()
    image = sidebar.grab().toImage()
    inside = image.pixelColor(label.geometry().center().x(), label.geometry().top() + 1)
    outside = image.pixelColor(label.geometry().center().x(), label.geometry().top() - 6)
    assert inside == outside
