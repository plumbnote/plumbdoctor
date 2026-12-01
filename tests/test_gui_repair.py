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

    main_window.repair_page.replay_with_file(str(reg_path))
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
    main_window.repair_page.replay_with_file(str(reg_path))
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

    main_window.repair_page.replay_with_file(str(reg_path))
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

