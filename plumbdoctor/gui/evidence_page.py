"""Evidence page: baseline diff, ranked candidates, and optional AI hook."""

from __future__ import annotations

import json
import threading
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from plumbdoctor.diagnose import REASONS, diagnose, format_findings
from plumbdoctor.gui.trace_page import TRACE_FILTER, plain_label
from plumbdoctor.trace import load_document, redact, redact_trace


class EvidencePage(QWidget):
    """Compare failed step inputs against a baseline and inspect candidates."""

    candidate_selected = Signal(str, str)
    baseline_changed = Signal(str, object, object)
    ai_result_changed = Signal(object)
    _ai_finished = Signal(int, object)  # (request number, result), from the worker thread

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self._raw_envelope: dict | None = None
        self._redacted_envelope: dict | None = None
        self._baseline_raw: dict | None = None
        self._baseline_redacted: dict | None = None
        self._baseline_path = ""
        self._diagnosis: dict | None = None
        self._trace_path = ""
        self._ai_result: dict | None = None
        self._ai_request_number = 0  # a result for an older number is dropped
        self._ai_finished.connect(self._on_ai_finished)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        toolbar = QHBoxLayout()
        self._choose_baseline_btn = QPushButton("Choose baseline…")
        self._choose_baseline_btn.setObjectName("choose-baseline")
        self._choose_baseline_btn.clicked.connect(self._open_baseline_dialog)
        toolbar.addWidget(self._choose_baseline_btn)

        self._baseline_label = QLabel("No baseline selected")
        self._baseline_label.setWordWrap(True)
        toolbar.addWidget(self._baseline_label, 1)

        self._ask_ai_btn = QPushButton("Ask AI")
        self._ask_ai_btn.setObjectName("ask-ai")
        self._ask_ai_btn.setToolTip(
            "Optional. Sends the redacted diagnosis to the AI provider you configured, "
            "after you confirm. Nothing is sent otherwise."
        )
        self._ask_ai_btn.clicked.connect(self._on_ask_ai_clicked)
        toolbar.addWidget(self._ask_ai_btn)

        self._stop_ai_btn = QPushButton("Stop waiting")
        self._stop_ai_btn.setObjectName("stop-ai")
        self._stop_ai_btn.setToolTip(
            "Stop waiting for the AI answer. A request already sent may still reach the provider."
        )
        self._stop_ai_btn.clicked.connect(self.stop_waiting_for_ai)
        self._stop_ai_btn.setVisible(False)
        toolbar.addWidget(self._stop_ai_btn)

        layout.addLayout(toolbar)

        layout.addWidget(self._section_label(
            "Findings: CONFIRMED is read from the trace, INFERRED is reasoning to check"
        ))
        self._findings_box = QVBoxLayout()
        self._findings_box.setSpacing(4)
        layout.addLayout(self._findings_box)

        diff_row = QHBoxLayout()
        diff_row.setSpacing(12)

        failed_col = QVBoxLayout()
        failed_col.addWidget(self._section_label("Failed step inputs"))
        self._failed_pane = QPlainTextEdit()
        self._failed_pane.setObjectName("failed-inputs-pane")
        self._failed_pane.setReadOnly(True)
        failed_col.addWidget(self._failed_pane)
        diff_row.addLayout(failed_col, 1)

        baseline_col = QVBoxLayout()
        baseline_col.addWidget(self._section_label("Baseline step inputs"))
        self._baseline_pane = QPlainTextEdit()
        self._baseline_pane.setObjectName("baseline-inputs-pane")
        self._baseline_pane.setReadOnly(True)
        baseline_col.addWidget(self._baseline_pane)
        diff_row.addLayout(baseline_col, 1)

        layout.addLayout(diff_row, 1)

        layout.addWidget(self._section_label(
            "Candidate mappings (inferred, ranked): select one, then simulate it on Repair"
        ))
        self._candidate_table = QTableWidget(0, 5)
        self._candidate_table.setObjectName("candidate-table")
        self._candidate_table.setHorizontalHeaderLabels(
            ["source", "target", "reason", "score", "why"]
        )
        self._candidate_table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self._candidate_table.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection
        )
        self._candidate_table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )
        header = self._candidate_table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setStretchLastSection(True)
        self._candidate_table.itemSelectionChanged.connect(
            self._on_candidate_selection_changed
        )
        layout.addWidget(self._candidate_table, 1)

        self._ai_output = plain_label(name="ai-output")
        self._ai_output.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        layout.addWidget(self._ai_output)

    @staticmethod
    def _section_label(text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("section-title")
        return label

    def current_diagnosis(self) -> dict | None:
        """Return the active (baseline-aware when a baseline is loaded) diagnosis."""
        return self._diagnosis

    def set_context(
        self,
        raw_envelope: dict | None,
        redacted_envelope: dict | None,
        diagnosis: dict | None,
        trace_path: str = "",
    ) -> None:
        """Update the failed trace context."""
        self._raw_envelope = raw_envelope
        self._redacted_envelope = redacted_envelope
        self._trace_path = trace_path
        if raw_envelope is not None and self._baseline_raw is not None:
            self._diagnosis = diagnose(raw_envelope, self._baseline_raw)
        else:
            self._diagnosis = diagnosis
        self._ai_result = None
        if self.is_waiting_for_ai():
            self._ai_request_number += 1  # an answer about the previous trace is dropped
            self._ask_ai_btn.setEnabled(True)
            self._stop_ai_btn.setVisible(False)
        self._ai_output.setText("")
        self._refresh_panes()
        self._refresh_candidates()

    def _open_baseline_dialog(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Choose baseline trace (a run that worked)", "", TRACE_FILTER
        )
        if not path:
            return
        try:
            runs = load_document(path)
            run = 0
            if len(runs) > 1:
                labels = [f"Run {i + 1}" + (f": {r['steps'][0].get('name', '')}" if r["steps"] else "")
                          for i, r in enumerate(runs)]
                label, ok = QInputDialog.getItem(
                    self, "Choose the baseline run",
                    "This file holds several runs. Which one worked?", labels, 0, False,
                )
                if not ok:
                    return
                run = labels.index(label)
            self.load_baseline(path, run)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(
                self, "PlumbDoctor", f"Could not open this baseline.\n\n{exc}"
            )

    def baseline_envelope(self) -> dict | None:
        return self._baseline_raw

    def load_baseline(self, path: str, run: int = 0) -> None:
        """Load run `run` (0-based) of a baseline file and re-diagnose on the raw envelopes."""
        path = str(path)
        runs = load_document(path)  # raise before any state changes
        self._baseline_raw = runs[run]
        self._baseline_path = path
        self._baseline_redacted = redact_trace(self._baseline_raw)
        suffix = f" (run {run + 1} of {len(runs)})" if len(runs) > 1 else ""
        self._baseline_label.setText(f"Baseline: {Path(path).name}{suffix}")

        if self._raw_envelope is not None:
            self._diagnosis = diagnose(self._raw_envelope, self._baseline_raw)

        self._refresh_panes()
        self._refresh_candidates()
        self.baseline_changed.emit(
            self._baseline_path,
            self._baseline_raw,
            self._diagnosis,
        )

    def clear_baseline(self) -> None:
        """Forget the baseline: it belongs to the trace it was chosen for."""
        self._baseline_raw = self._baseline_redacted = None
        self._baseline_path = ""
        self._baseline_label.setText("No baseline selected")
        self._refresh_panes()

    def _refresh_panes(self) -> None:
        step_index = (
            self._diagnosis.get("step_index")
            if self._diagnosis is not None
            else None
        )

        self._failed_pane.setPlainText(
            self._format_step_inputs(self._redacted_envelope, step_index)
        )
        # The baseline step is matched the way diagnose matches it: same name first.
        baseline_index = step_index
        if self._baseline_redacted is not None and self._diagnosis is not None:
            names = [s.get("name") for s in self._baseline_redacted.get("steps", [])]
            if self._diagnosis.get("step_name") in names and (
                step_index is None or step_index >= len(names)
                or names[step_index] != self._diagnosis.get("step_name")
            ):
                baseline_index = names.index(self._diagnosis.get("step_name"))
        self._baseline_pane.setPlainText(
            self._format_step_inputs(self._baseline_redacted, baseline_index)
        )
        if self._diagnosis is None:
            findings = ["Open a trace on the Trace page to see findings."]
        elif self._diagnosis.get("ok"):
            findings = ["No broken handoff: every step received the inputs it requires."]
        else:
            findings = format_findings(redact(self._diagnosis))
        while self._findings_box.count():
            stale = self._findings_box.takeAt(0).widget()
            stale.setParent(None)  # deleteLater alone leaves it painted until the loop runs
            stale.deleteLater()
        for text in findings:
            kind = text[1:].split("]")[0].lower() if text.startswith("[") else "none"
            label = plain_label(text, f"finding-{kind}")
            label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            self._findings_box.addWidget(label)

    def findings_text(self) -> str:
        """The findings as shown, one per line (for tests)."""
        return "\n".join(
            self._findings_box.itemAt(i).widget().text()
            for i in range(self._findings_box.count())
        )

    @staticmethod
    def _format_step_inputs(envelope: dict | None, step_index: int | None) -> str:
        if envelope is None:
            return "(none)"
        steps = envelope.get("steps", [])
        if step_index is None:
            if not steps:
                return "(no steps)"
            step_index = 0
        if step_index >= len(steps):
            return "(no matching step in baseline)"
        step = steps[step_index]
        inputs = step.get("inputs", {})
        return json.dumps(inputs, indent=2, ensure_ascii=False, sort_keys=True)

    def _refresh_candidates(self) -> None:
        self._candidate_table.setRowCount(0)
        candidates = (
            self._diagnosis.get("candidates", [])
            if self._diagnosis is not None
            else []
        )
        for row_idx, cand in enumerate(candidates):
            self._candidate_table.insertRow(row_idx)
            self._candidate_table.setItem(
                row_idx, 0, QTableWidgetItem(str(cand.get("source", "")))
            )
            self._candidate_table.setItem(
                row_idx, 1, QTableWidgetItem(str(cand.get("target", "")))
            )
            self._candidate_table.setItem(
                row_idx, 2, QTableWidgetItem(str(cand.get("reason", "")))
            )
            self._candidate_table.setItem(
                row_idx, 3, QTableWidgetItem(str(cand.get("score", "")))
            )
            self._candidate_table.setItem(
                row_idx, 4, QTableWidgetItem(REASONS.get(cand.get("reason"), ""))
            )
        if candidates:
            self._candidate_table.selectRow(0)

    def _on_candidate_selection_changed(self) -> None:
        selected = self.selected_candidate()
        if selected is not None:
            self.candidate_selected.emit(selected[0], selected[1])

    def selected_candidate(self) -> tuple[str, str] | None:
        """Return the currently selected (source, target) pair or None."""
        row = self._candidate_table.currentRow()
        if row < 0 and self._candidate_table.rowCount() > 0:
            row = 0
        if row < 0:
            return None
        src_item = self._candidate_table.item(row, 0)
        tgt_item = self._candidate_table.item(row, 1)
        if src_item is None or tgt_item is None:
            return None
        return (src_item.text(), tgt_item.text())

    def _confirm_ai(self, request: dict) -> bool:
        """Show exactly what would be sent and where. True only on an explicit yes."""
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle("Send to AI provider?")
        box.setTextFormat(Qt.TextFormat.PlainText)
        box.setText(
            f"Send the redacted diagnosis to {request['provider']}?\n\n"
            f"Destination: {request['url']}\nModel: {request['model']}\n\n"
            "Only the text under \"Show Details\" is sent: step names, field names "
            "and the recorded error text. Error text can contain values from your "
            "data; secrets are masked, personal data is not. Read it before you send. "
            "Your provider may bill you for the request."
        )
        box.setDetailedText(request["payload"])
        send = box.addButton("Send", QMessageBox.ButtonRole.AcceptRole)
        box.setDefaultButton(box.addButton(QMessageBox.StandardButton.Cancel))
        box.exec()
        return box.clickedButton() is send

    def _on_ask_ai_clicked(self) -> None:
        """Nothing leaves the machine unless the user confirms this request."""
        if self._diagnosis is None:
            self.ask_ai()  # no trace loaded: reports that, sends nothing
            return
        from plumbdoctor.ai import describe_request

        request = describe_request(self._diagnosis) or {"error": "not configured"}
        if request.get("error"):
            # No dialog was shown, so nothing may be sent. The error says what to fix.
            self._show_ai_result({"available": False, "provider": request.get("provider"),
                                  "text": "", "error": request["error"]})
        elif self._confirm_ai(request):
            self._start_ai(request)

    def _start_ai(self, request: dict) -> None:
        """Send the confirmed request on a worker thread so the window stays responsive."""
        from plumbdoctor.ai import diagnose_with_ai

        self._ai_request_number += 1
        number, diagnosis = self._ai_request_number, self._diagnosis
        self._ask_ai_btn.setEnabled(False)
        self._stop_ai_btn.setVisible(True)
        self._ai_output.setText(f"Waiting for {request['provider']}…")

        def work() -> None:
            try:
                result = diagnose_with_ai(diagnosis, request=request)
            except Exception:  # never let a worker die silently
                result = {"available": False, "provider": request["provider"],
                          "text": "", "error": "request failed"}
            self._ai_finished.emit(number, result)  # queued to the UI thread

        threading.Thread(target=work, name="plumbdoctor-ai", daemon=True).start()

    def is_waiting_for_ai(self) -> bool:
        return not self._ask_ai_btn.isEnabled()

    def stop_waiting_for_ai(self) -> None:
        """Drop the pending answer. The request may already have reached the provider."""
        self._ai_request_number += 1
        self._ask_ai_btn.setEnabled(True)
        self._stop_ai_btn.setVisible(False)
        self._ai_output.setText("Stopped waiting for the AI answer. A request already "
                                "sent may still reach the provider.")

    def _on_ai_finished(self, number: int, result: dict) -> None:
        if number != self._ai_request_number:
            return  # stopped, or the trace changed since
        self._ask_ai_btn.setEnabled(True)
        self._stop_ai_btn.setVisible(False)
        self._show_ai_result(result)

    def ask_ai(self) -> dict:
        """Report that there is nothing to ask about. Requests go through the
        Ask AI button, which asks for consent and sends on a worker thread."""
        return self._show_ai_result({"available": False, "provider": None, "text": "",
                                     "error": "No trace loaded"})

    def _show_ai_result(self, result: dict) -> dict:
        self._ai_result = result
        if result.get("available"):
            provider = result.get("provider") or "AI"
            text = result.get("text") or ""
            self._ai_output.setText(
                f"AI suggestion from {provider} (INFERRED, not verified): {text}"
            )
        else:
            error = result.get("error") or "not configured"
            self._ai_output.setText(
                f"AI unavailable: {error}. This step is optional; see the README "
                "section \"Optional AI hook\"."
            )

        self.ai_result_changed.emit(result)
        return result
