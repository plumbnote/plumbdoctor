"""Repair page: apply mapping, replay regressions, and export reports."""

from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from plumbdoctor.gui.trace_page import TRACE_FILTER, plain_label
from plumbdoctor.repair import (
    SIMULATION_NOTE,
    apply_mapping,
    load_regressions,
    regression_verdict,
    verify,
    verify_notes,
    verify_verdict,
)
from plumbdoctor.report import write_report
from plumbdoctor.trace import redact, redact_trace


class RepairPage(QWidget):
    """Apply a candidate mapping, verify against regressions, and export reports."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self._raw_envelope: dict | None = None
        self._redacted_envelope: dict | None = None
        self._diagnosis: dict | None = None
        self._baseline: dict | None = None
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
        self._mapping_label = plain_label("Selected mapping: (none)", "mapping-label")
        top.addWidget(self._mapping_label, 1)

        self._apply_btn = QPushButton("Simulate mapping")
        self._apply_btn.setObjectName("apply-mapping")
        self._apply_btn.setToolTip(
            "Apply the mapping to a copy of the failed run and re-check its inputs"
        )
        self._apply_btn.clicked.connect(self.apply_selected_mapping)
        top.addWidget(self._apply_btn)

        self._replay_btn = QPushButton("Check regression runs")
        self._replay_btn.setObjectName("replay")
        self._replay_btn.setToolTip(
            "Apply the same mapping to copies of other recorded runs. "
            "Asks for a file when none is loaded."
        )
        self._replay_btn.clicked.connect(self._on_replay_clicked)
        top.addWidget(self._replay_btn)

        self._choose_regressions_btn = QPushButton("Choose regression runs…")
        self._choose_regressions_btn.setObjectName("choose-regressions")
        self._choose_regressions_btn.clicked.connect(self.choose_regressions)
        top.addWidget(self._choose_regressions_btn)

        self._badge = QLabel("Pending")
        self._badge.setObjectName("repair-badge")
        self._badge.setToolTip("Result of the simulation, not of a real run")
        top.addWidget(self._badge)

        layout.addLayout(top)

        self._notes = plain_label(SIMULATION_NOTE, "repair-notes")
        layout.addWidget(self._notes)

        self._regressions_label = plain_label("Regression runs: none loaded", "regressions-label")
        layout.addWidget(self._regressions_label)

        layout.addWidget(self._section_label(
            "Failed run after the mapping (redacted copy, your workflow is untouched)"
        ))
        self._preview = QPlainTextEdit()
        self._preview.setObjectName("repair-preview")
        self._preview.setReadOnly(True)
        layout.addWidget(self._preview, 1)

        layout.addWidget(self._section_label("Regression runs (simulated)"))
        self._regression_table = QTableWidget(0, 5)
        self._regression_table.setObjectName("regression-rows")
        self._regression_table.setHorizontalHeaderLabels(
            ["Regression", "Before", "After", "Status", "Outcome"]
        )
        header = self._regression_table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setStretchLastSection(True)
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
        baseline: dict | None = None,
    ) -> None:
        """Set active trace and diagnosis context. baseline is a good run, if any."""
        self._baseline = baseline
        self._raw_envelope = raw_envelope
        self._redacted_envelope = redacted_envelope
        self._diagnosis = diagnosis
        self._trace_path = trace_path
        self._baseline_path = baseline_path
        self._ai_result = ai_result
        candidates = diagnosis.get("candidates", []) if diagnosis else []
        if candidates:
            first = candidates[0]
            self.set_selected_mapping(first["source"], first["target"])
        else:
            self._selected_mapping = None
            self._mapping_label.setText("Selected mapping: (none)")

        self._clear_result()

    def _clear_result(self) -> None:
        self._repaired_envelope = None
        self._verify_result = None
        self._preview.setPlainText("")
        self._regression_table.setRowCount(0)
        self._notes.setText(SIMULATION_NOTE)
        self._set_badge("Pending", "")

    def set_ai_result(self, ai_result: dict | None) -> None:
        self._ai_result = ai_result

    def set_selected_mapping(self, source: str, target: str) -> None:
        new_mapping = (source, target)
        if self._selected_mapping != new_mapping:
            self._selected_mapping = new_mapping
            self._clear_result()
        self._mapping_label.setText(f"Selected mapping: {source} -> {target}")

    def _active_mappings(self) -> list[tuple[str, str]]:
        return [self._selected_mapping] if self._selected_mapping is not None else []

    def apply_selected_mapping(self) -> dict | None:
        """Apply selected mapping on a copy of the raw envelope."""
        if self._raw_envelope is None:
            return None
        mappings = self._active_mappings()
        self._repaired_envelope = apply_mapping(self._raw_envelope, mappings)
        redacted_preview = redact_trace(self._repaired_envelope)
        text = json.dumps(redacted_preview, indent=2, ensure_ascii=False)
        self._preview.setPlainText(text)
        self._scroll_preview_to_repair(text, mappings)
        # Stored so an export shows the result the badge shows.
        self._verify_result = verify(self._raw_envelope, mappings, [], self._baseline)
        self._show_result(self._verify_result)
        return self._repaired_envelope

    def _scroll_preview_to_repair(self, text: str, mappings: list[tuple[str, str]]) -> None:
        """Show the mapped field in the broken step, not the top of a long trace."""
        step_name = (self._diagnosis or {}).get("step_name")
        if not mappings or not step_name:
            return
        start = text.find(f'"name": {json.dumps(step_name, ensure_ascii=False)}')
        pos = text.find(f"{json.dumps(mappings[0][1], ensure_ascii=False)}: ", max(start, 0))
        if start < 0 or pos < 0:
            return
        cursor = self._preview.textCursor()
        cursor.setPosition(pos)
        self._preview.setTextCursor(cursor)
        self._preview.centerCursor()

    def _show_result(self, result: dict) -> None:
        verdict = verify_verdict(result)
        word = {"verified": "Pass", "not verified": "Not verified"}.get(verdict, "Fail")
        self._set_badge(word, "pass" if verdict == "verified" else "fail")
        notes = verify_notes(redact(result))
        after = result["diagnosis"]
        if not after.get("ok"):
            notes.insert(0, redact(
                f"After the mapping, step \"{after.get('step_name')}\" still misses "
                f"\"{after.get('missing_field')}\"."
            ))
        self._notes.setText("\n".join(notes))

    def load_regressions_file(self, path: str) -> list:
        """Load regression fixtures from path."""
        regressions = load_regressions(str(path))  # raise before any state changes
        self._regressions_path = str(path)
        self._regressions = regressions
        self._regressions_label.setText(
            f"Regression runs: {Path(path).name} ({len(regressions)} run(s))"
        )
        return self._regressions

    def clear_regressions(self) -> None:
        """Forget the regression runs: they belong to the trace they were chosen for."""
        self._regressions = []
        self._regressions_path = ""
        self._regressions_label.setText("Regression runs: none loaded")
        self._clear_result()

    def choose_regressions(self) -> bool:
        """Ask for a regression file. True when one was loaded."""
        path, _ = QFileDialog.getOpenFileName(
            self, "Choose regression runs (other recorded runs)", "", TRACE_FILTER
        )
        if not path:
            return False
        try:
            self.load_regressions_file(path)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(
                self, "PlumbDoctor", f"Could not open these regression runs.\n\n{exc}"
            )
            return False
        return True

    def _on_replay_clicked(self) -> None:
        if self._regressions or self.choose_regressions():
            self.replay()

    def replay(self) -> dict | None:
        """Simulate the selected mapping on the failed run and the regression runs."""
        if self._raw_envelope is None:
            return None
        mappings = self._active_mappings()
        result = verify(self._raw_envelope, mappings, self._regressions, self._baseline)
        self._verify_result = result
        self._show_result(result)

        self._regression_table.setRowCount(0)
        for reg in result.get("regressions", []):
            row_idx = self._regression_table.rowCount()
            self._regression_table.insertRow(row_idx)
            self._regression_table.setItem(
                row_idx, 0, QTableWidgetItem(f"Regression {reg.get('index', row_idx) + 1}")
            )
            self._regression_table.setItem(
                row_idx, 1, QTableWidgetItem("Pass" if reg.get("before_ok") else "Fail")
            )
            self._regression_table.setItem(
                row_idx, 2, QTableWidgetItem("Pass" if reg.get("after_ok") else "Fail")
            )
            self._regression_table.setItem(
                row_idx, 3, QTableWidgetItem(
                    {"passed": "Pass", "failed": "Fail"}.get(regression_verdict(reg), "Not checked")
                )
            )
            self._regression_table.setItem(
                row_idx, 4, QTableWidgetItem(str(reg.get("outcome", "")))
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
        write_report(self.build_report_payload(), str(path))

    def _export_to(self, path: str) -> None:
        """Export to a path the user picked; a failed write shows a message."""
        try:
            self.export_report(path)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(
                self, "PlumbDoctor", f"Could not write the report.\n\n{exc}"
            )

    def _export_json_dialog(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Export JSON report",
            "plumbdoctor-report.json",
            "JSON (*.json)",
        )
        if path:
            self._export_to(path)

    def _export_markdown_dialog(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Export Markdown report",
            "plumbdoctor-report.md",
            "Markdown (*.md *.markdown)",
        )
        if path:
            self._export_to(path)

    def _export_html_dialog(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Export HTML report",
            "plumbdoctor-report.html",
            "HTML (*.html *.htm)",
        )
        if path:
            self._export_to(path)
