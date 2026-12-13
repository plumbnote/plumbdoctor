"""Repair page: apply mapping, replay regressions, and export reports."""

from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)
from plumbnote_common.qt.widgets import EmptyState

from plumbdoctor.gui.theme import restyle, set_icon
from plumbdoctor.gui.trace_page import (
    TRACE_FILTER,
    error_banner,
    page_header,
    panel,
    plain_label,
    section_title,
)
from plumbdoctor.repair import (
    SIMULATION_NOTE,
    apply_mapping,
    regression_verdict,
    verdict_word,
    verify,
    verify_notes,
)
from plumbdoctor.report import write_report
from plumbdoctor.trace import load_document, redact, redact_trace

_EXPORTS = {  # format -> (default file name, file dialog filter)
    "JSON": ("plumbdoctor-report.json", "JSON (*.json)"),
    "Markdown": ("plumbdoctor-report.md", "Markdown (*.md *.markdown)"),
    "HTML": ("plumbdoctor-report.html", "HTML (*.html *.htm)"),
    "JUnit": ("plumbdoctor-junit.xml", "JUnit XML (*.xml)"),
}


class RepairPage(QWidget):
    """Apply a candidate mapping, verify against regressions, and export reports."""

    open_trace_requested = Signal()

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
        layout.setContentsMargins(24, 20, 24, 16)
        layout.setSpacing(12)

        header, top = page_header(
            "Repair", "Simulate a mapping on copies of your runs. Your workflow is never changed."
        )
        self._choose_regressions_btn = QPushButton("Choose regression runs…")
        self._choose_regressions_btn.setObjectName("choose-regressions")
        self._choose_regressions_btn.clicked.connect(self.choose_regressions)
        set_icon(self._choose_regressions_btn, "folder-open", "#8d919b")
        top.addWidget(self._choose_regressions_btn)

        self._apply_btn = QPushButton("Simulate mapping")
        self._apply_btn.setObjectName("apply-mapping")
        self._apply_btn.setProperty("variant", "primary")
        set_icon(self._apply_btn, "play", "#0b0c0f")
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
        set_icon(self._replay_btn, "list-checks", "#8d919b")
        top.addWidget(self._replay_btn)
        layout.addLayout(header)

        self._error = error_banner("repair-error")
        layout.addWidget(self._error)

        self._empty = EmptyState(
            "list-checks", "Nothing to repair yet",
            "Open a failed run on the Trace page, then pick a candidate mapping on Evidence.",
            "Go to Trace",
        )
        self._empty.setObjectName("repair-empty")
        self._empty.action_clicked.connect(self.open_trace_requested)

        content = QWidget()
        box = QVBoxLayout(content)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(12)

        result_row = QHBoxLayout()
        result_row.setSpacing(10)
        self._mapping_label = plain_label("Selected mapping: (none)", "mapping-label")
        self._mapping_label.setProperty("role", "sectionTitle")
        result_row.addWidget(self._mapping_label, 1)
        self._badge = QLabel("Pending")
        self._badge.setObjectName("repair-badge")
        self._badge.setProperty("badge", True)
        self._badge.setToolTip("Result of the simulation, not of a real run")
        result_row.addWidget(self._badge)
        box.addLayout(result_row)

        self._notes = plain_label(SIMULATION_NOTE, "repair-notes")
        self._notes.setProperty("role", "muted")
        box.addWidget(self._notes)

        self._regressions_label = plain_label("Regression runs: none loaded", "regressions-label")
        self._regressions_label.setProperty("role", "muted")
        box.addWidget(self._regressions_label)

        self._preview = QPlainTextEdit()
        self._preview.setObjectName("repair-preview")
        self._preview.setReadOnly(True)
        self._preview.setProperty("mono", True)
        preview_hint = plain_label("A redacted copy. Your workflow is untouched.")
        preview_hint.setProperty("role", "muted")
        box.addWidget(panel(section_title("Failed run after the mapping"), preview_hint,
                            self._preview), 1)

        self._regression_table = QTableWidget(0, 5)
        self._regression_table.setObjectName("regression-rows")
        self._regression_table.setHorizontalHeaderLabels(
            ["Regression", "Before", "After", "Status", "Outcome"]
        )
        self._regression_table.verticalHeader().setVisible(False)
        self._regression_table.setShowGrid(False)
        header = self._regression_table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setStretchLastSection(True)
        box.addWidget(panel(section_title("Regression runs (simulated)"),
                            self._regression_table), 1)

        export_row = QHBoxLayout()
        export_row.setSpacing(8)
        export_label = plain_label("Export report")
        export_label.setProperty("role", "muted")
        export_row.addWidget(export_label)
        export_row.addStretch()
        for fmt in _EXPORTS:
            button = QPushButton(fmt)
            button.setObjectName(f"export-{fmt.lower()}")
            button.setToolTip(f"Export a {fmt} report")
            button.setAccessibleName(f"Export {fmt}")
            set_icon(button, "file-down", "#8d919b")
            button.clicked.connect(lambda _=False, fmt=fmt: self.export_dialog(fmt))
            export_row.addWidget(button)
        box.addLayout(export_row)

        self._body = QStackedWidget()
        self._body.addWidget(self._empty)
        self._body.addWidget(content)
        layout.addWidget(self._body, 1)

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
        self._body.setCurrentIndex(0 if raw_envelope is None else 1)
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
        # Stored so an export shows the result the badge shows. It checks no
        # regression runs, so rows from an earlier replay would contradict it.
        self._regression_table.setRowCount(0)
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
        word = verdict_word(result)
        self._set_badge(word, "pass" if word == "Pass" else "fail")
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
        regressions = load_document(str(path))  # raise before any state changes
        self._regressions_path = str(path)
        self._regressions = regressions
        self._regressions_label.setText(
            f"Regression runs: {Path(path).name} ({len(regressions)} run(s))"
        )
        self._error.hide()
        self._clear_result()  # a result for the old runs says nothing about these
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
            self._error.show_message(
                "danger", f"Could not open {Path(path).name} as regression runs: {exc}"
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
        self._badge.setProperty(
            "badgeTone", {"pass": "success", "fail": "danger"}.get(status, "neutral")
        )
        restyle(self._badge)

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
            self._error.show_message("danger", f"Could not write the report: {exc}")
        else:
            self._error.hide()

    def export_dialog(self, fmt: str) -> None:
        """Ask where to save a JSON, Markdown, HTML or JUnit report, then write it."""
        name, file_filter = _EXPORTS[fmt]
        path, _ = QFileDialog.getSaveFileName(self, f"Export {fmt} report", name, file_filter)
        if path:
            self._export_to(path)
