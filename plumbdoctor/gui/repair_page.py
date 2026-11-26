"""Repair page: apply mapping, replay regressions, and export reports."""

from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from plumbdoctor.diagnose import diagnose
from plumbdoctor.repair import apply_mapping, load_regressions, verify
from plumbdoctor.trace import redact_trace


def _call_write_report(payload: dict, path: str) -> None:
    """Write a JSON or Markdown report using plumbdoctor.report.write_report."""
    try:
        from plumbdoctor.report import write_report

        write_report(payload, path)
    except (ImportError, AttributeError):
        # Fallback only if core report.py has not been merged yet.
        p = Path(path)
        if p.suffix.lower() in (".md", ".markdown"):
            diagnosis = payload.get("diagnosis") or {}
            ver = payload.get("verify") or {}
            lines = [
                "# PlumbDoctor Report",
                "",
                f"- Trace: `{payload.get('trace_path') or ''}`",
                f"- Baseline: `{payload.get('baseline_path') or ''}`",
                f"- Broken step: `{diagnosis.get('step_name')}`",
                f"- Missing field: `{diagnosis.get('missing_field')}`",
                f"- Mapping: `{payload.get('mapping')}`",
                f"- Verify passed: `{ver.get('passed')}`",
            ]
            content = "\n".join(lines) + "\n"
        else:
            content = json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
        p.write_text(content, encoding="utf-8")


class RepairPage(QWidget):
    """Apply a candidate mapping, verify against regressions, and export reports."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self._raw_envelope: dict | None = None
        self._redacted_envelope: dict | None = None
        self._diagnosis: dict | None = None
        self._trace_path = ""
        self._baseline_path = ""
        self._ai_result: dict | None = None
        self._selected_mapping: tuple[str, str] | None = None
        self._repaired_envelope: dict | None = None
        self._regressions: list = []
        self._regressions_path = ""
        self._verify_result: dict | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        top = QHBoxLayout()
        self._mapping_label = QLabel("Selected mapping: (none)")
        self._mapping_label.setObjectName("mapping-label")
        top.addWidget(self._mapping_label, 1)

        self._apply_btn = QPushButton("Apply mapping")
        self._apply_btn.setObjectName("apply-mapping")
        self._apply_btn.clicked.connect(self.apply_selected_mapping)
        top.addWidget(self._apply_btn)

        self._replay_btn = QPushButton("Replay regressions")
        self._replay_btn.setObjectName("replay")
        self._replay_btn.clicked.connect(self._on_replay_clicked)
        top.addWidget(self._replay_btn)

        self._badge = QLabel("Pending")
        self._badge.setObjectName("repair-badge")
        top.addWidget(self._badge)

        layout.addLayout(top)

        layout.addWidget(self._section_label("Repaired trace preview (redacted)"))
        self._preview = QPlainTextEdit()
        self._preview.setObjectName("repair-preview")
        self._preview.setReadOnly(True)
        layout.addWidget(self._preview, 1)

        layout.addWidget(self._section_label("Regression results"))
        self._regression_table = QTableWidget(0, 4)
        self._regression_table.setObjectName("regression-rows")
        self._regression_table.setHorizontalHeaderLabels(
            ["Regression", "Before", "After", "Status"]
        )
        header = self._regression_table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self._regression_table, 1)

        export_row = QHBoxLayout()
        export_row.addStretch()
        self._export_json_btn = QPushButton("Export JSON")
        self._export_json_btn.setObjectName("export-json")
        self._export_json_btn.clicked.connect(self._export_json_dialog)
        export_row.addWidget(self._export_json_btn)

        self._export_md_btn = QPushButton("Export Markdown")
        self._export_md_btn.setObjectName("export-markdown")
        self._export_md_btn.clicked.connect(self._export_markdown_dialog)
        export_row.addWidget(self._export_md_btn)

        self._export_html_btn = QPushButton("Export HTML")
        self._export_html_btn.setObjectName("export-html")
        self._export_html_btn.clicked.connect(self._export_html_dialog)
        export_row.addWidget(self._export_html_btn)

        layout.addLayout(export_row)

    @staticmethod
    def _section_label(text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("section-title")
        return label

    def set_context(
        self,
        raw_envelope: dict | None,
        redacted_envelope: dict | None,
        diagnosis: dict | None,
        trace_path: str = "",
        baseline_path: str = "",
        ai_result: dict | None = None,
    ) -> None:
        """Set active trace and diagnosis context."""
        self._raw_envelope = raw_envelope
        self._redacted_envelope = redacted_envelope
        self._diagnosis = diagnosis
        self._trace_path = trace_path
        self._baseline_path = baseline_path
        self._ai_result = ai_result
        self._repaired_envelope = None
        self._verify_result = None

        candidates = diagnosis.get("candidates", []) if diagnosis else []
        if candidates:
            first = candidates[0]
            self.set_selected_mapping(first["source"], first["target"])
        else:
            self._selected_mapping = None
            self._mapping_label.setText("Selected mapping: (none)")

        self._preview.setPlainText("")
        self._regression_table.setRowCount(0)
        self._set_badge("Pending", "")

    def set_ai_result(self, ai_result: dict | None) -> None:
        self._ai_result = ai_result

    def set_selected_mapping(self, source: str, target: str) -> None:
        new_mapping = (source, target)
        if self._selected_mapping != new_mapping:
            self._selected_mapping = new_mapping
            self._repaired_envelope = None
            self._verify_result = None
            self._preview.setPlainText("")
            self._regression_table.setRowCount(0)
            self._set_badge("Pending", "")
        self._mapping_label.setText(f"Selected mapping: {source} -> {target}")

    def _active_mappings(self) -> list[tuple[str, str]]:
        return [self._selected_mapping] if self._selected_mapping is not None else []

    def apply_selected_mapping(self) -> dict | None:
        """Apply selected mapping on a copy of the raw envelope."""
        if self._raw_envelope is None:
            return None
        mappings = self._active_mappings()
        self._repaired_envelope = apply_mapping(self._raw_envelope, mappings)
        repaired_diag = diagnose(self._repaired_envelope)
        redacted_preview = redact_trace(self._repaired_envelope)
        self._preview.setPlainText(
            json.dumps(redacted_preview, indent=2, ensure_ascii=False)
        )
        if repaired_diag.get("ok"):
            self._set_badge("Pass", "pass")
        else:
            self._set_badge("Fail", "fail")
        return self._repaired_envelope

    def load_regressions_file(self, path: str) -> list:
        """Load regression fixtures from path."""
        self._regressions_path = str(path)
        self._regressions = load_regressions(self._regressions_path)
        return self._regressions

    def _on_replay_clicked(self) -> None:
        if not self._regressions:
            path, _ = QFileDialog.getOpenFileName(
                self,
                "Choose regression fixture",
                "",
                "JSON files (*.json)",
            )
            if not path:
                return
            self.load_regressions_file(path)
        self.replay()

    def replay_with_file(self, path: str) -> dict | None:
        """Load regressions from path and verify immediately."""
        self.load_regressions_file(path)
        return self.replay()

    def replay(self) -> dict | None:
        """Run verify() on the raw envelope with the selected mapping and regressions."""
        if self._raw_envelope is None:
            return None
        mappings = self._active_mappings()
        result = verify(self._raw_envelope, mappings, self._regressions)
        self._verify_result = result

        passed = bool(result.get("passed"))
        self._set_badge("Pass" if passed else "Fail", "pass" if passed else "fail")

        self._regression_table.setRowCount(0)
        for reg in result.get("regressions", []):
            row_idx = self._regression_table.rowCount()
            self._regression_table.insertRow(row_idx)
            self._regression_table.setItem(
                row_idx, 0, QTableWidgetItem(f"Regression {reg.get('index', row_idx)}")
            )
            self._regression_table.setItem(
                row_idx, 1, QTableWidgetItem("Pass" if reg.get("before_ok") else "Fail")
            )
            self._regression_table.setItem(
                row_idx, 2, QTableWidgetItem("Pass" if reg.get("after_ok") else "Fail")
            )
            self._regression_table.setItem(
                row_idx, 3, QTableWidgetItem("Pass" if reg.get("ok") else "Fail")
            )

        return result

    def _set_badge(self, text: str, status: str) -> None:
        self._badge.setText(text)
        self._badge.setProperty("status", status)
        style = self._badge.style()
        if style is not None:
            style.unpolish(self._badge)
            style.polish(self._badge)

    def build_report_payload(self) -> dict:
        """Build the frozen report payload structure."""
        mapping_list = [
            {"source": src, "target": tgt} for src, tgt in self._active_mappings()
        ]
        return {
            "trace_path": self._trace_path,
            "baseline_path": self._baseline_path,
            "diagnosis": self._diagnosis,
            "mapping": mapping_list,
            "verify": self._verify_result,
            "ai": self._ai_result,
        }

    def export_report(self, path: str) -> None:
        """Export the report payload via write_report."""
        _call_write_report(self.build_report_payload(), str(path))

    def _export_json_dialog(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Export JSON report",
            "plumbdoctor-report.json",
            "JSON (*.json)",
        )
        if path:
            self.export_report(path)

    def _export_markdown_dialog(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Export Markdown report",
            "plumbdoctor-report.md",
            "Markdown (*.md *.markdown)",
        )
        if path:
            self.export_report(path)

    def _export_html_dialog(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Export HTML report",
            "plumbdoctor-report.html",
            "HTML (*.html *.htm)",
        )
        if path:
            self.export_report(path)
