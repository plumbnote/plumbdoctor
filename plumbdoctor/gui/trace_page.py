"""Trace viewer: open files, timeline, and inspector."""

from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QDragEnterEvent, QDropEvent, QKeyEvent, QMouseEvent
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSplitter,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)
from plumbnote_common.qt.widgets import Banner, EmptyState

from plumbdoctor.gui.theme import restyle, set_icon
from plumbdoctor.diagnose import diagnose, format_duration, format_findings
from plumbdoctor.importers import FORMAT_LABELS
from plumbdoctor.trace import load_document, redact, redact_trace

TRACE_FILTER = "Trace files (*.json *.jsonl);;JSON (*.json);;JSONL (*.jsonl)"


def plain_label(text: str = "", name: str = "") -> QLabel:
    """A label that never interprets its text as rich text.

    Trace values and model output are untrusted: a QLabel would otherwise
    render "<img ...>" or "<a ...>" found in them.
    """
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    if name:
        label.setObjectName(name)
    return label


def section_title(text: str) -> QLabel:
    """A section heading in the shared type scale."""
    label = plain_label(text)
    label.setProperty("role", "sectionTitle")
    return label


def page_header(title: str, subtitle: str) -> tuple[QHBoxLayout, QHBoxLayout]:
    """Title and one line of help on the left; returns (header, actions) so a page adds its buttons."""
    header = QHBoxLayout()
    header.setSpacing(12)
    text = QVBoxLayout()
    text.setSpacing(2)
    heading = QLabel(title)
    heading.setProperty("role", "pageTitle")
    help_line = plain_label(subtitle)
    help_line.setProperty("role", "pageSubtitle")
    text.addWidget(heading)
    text.addWidget(help_line)
    header.addLayout(text, 1)
    actions = QHBoxLayout()
    actions.setSpacing(8)
    header.addLayout(actions)
    return header, actions


def error_banner(name: str) -> Banner:
    """An inline error that stays until it is resolved. Its text can quote a file, so it is plain text."""
    banner = Banner("danger")
    banner.setObjectName(name)
    banner.label.setTextFormat(Qt.TextFormat.PlainText)
    banner.hide()
    return banner


def panel(*widgets: QWidget, stretch_last: bool = True) -> QFrame:
    """A bordered surface holding a heading and its content."""
    frame = QFrame()
    frame.setProperty("panel", True)
    box = QVBoxLayout(frame)
    box.setContentsMargins(12, 12, 12, 12)
    box.setSpacing(8)
    for i, widget in enumerate(widgets):
        box.addWidget(widget, 1 if stretch_last and i == len(widgets) - 1 else 0)
    return frame


def run_label(run: dict, index: int) -> str:
    """"Run 2: <first step name>", shown where a file holds several runs."""
    first = run["steps"][0].get("name") if run.get("steps") else ""
    return f"Run {index + 1}: {first}" if first else f"Run {index + 1}"


class _TimelineRow(QFrame):
    """Execution timeline row: click it, or Tab to it and press Enter or Space.
    Up and Down move between rows."""

    clicked = Signal(int)

    def __init__(self, step_index: int, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._step_index = step_index
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        self.clicked.emit(self._step_index)
        super().mousePressEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        key = event.key()
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.clicked.emit(self._step_index)
        elif key in (Qt.Key.Key_Down, Qt.Key.Key_Up):
            self.focusNextPrevChild(key == Qt.Key.Key_Down)
        else:
            super().keyPressEvent(event)


class TracePage(QWidget):
    """Inspect execution traces and show diagnosis."""

    trace_changed = Signal(object, object, object, str)
    example_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setAcceptDrops(True)

        self._runs: list = []
        self._run_index = 0
        self._selected_step_index: int | None = None
        self._raw_envelope: dict | None = None
        self._redacted_envelope: dict | None = None
        self._diagnosis: dict | None = None
        self._trace_path = ""

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 16)
        layout.setSpacing(12)

        header, toolbar = page_header(
            "Trace", "The run step by step. The first broken handoff is marked in red."
        )
        self._open_btn = QPushButton("Open trace…")
        self._open_btn.setObjectName("open-trace")
        self._open_btn.setProperty("variant", "primary")
        self._open_btn.setToolTip(
            "Open a failed run: PlumbDoctor steps, an n8n execution, an Airflow "
            "task-instance list, or an OpenAI-style tool-call transcript"
        )
        self._open_btn.clicked.connect(self._open_file_dialog)
        toolbar.addWidget(self._open_btn)

        self._example_btn = QPushButton("Open example")
        self._example_btn.setObjectName("open-example")
        self._example_btn.setToolTip(
            "Load the bundled broken n8n run with its baseline and regression runs"
        )
        self._example_btn.clicked.connect(self.example_requested)
        toolbar.insertWidget(0, self._example_btn)
        set_icon(self._example_btn, "play", "#8d919b")
        set_icon(self._open_btn, "folder-open", "#0b0c0f")
        layout.addLayout(header)

        self._error = error_banner("trace-error")
        self._error.action_clicked.connect(self._open_file_dialog)
        layout.addWidget(self._error)

        self._empty = EmptyState(
            "inbox", "No trace open",
            "Open a failed run, drop a .json or .jsonl file here, or try the bundled example.",
            "Open example",
        )
        self._empty.setObjectName("trace-empty")
        self._empty.action_clicked.connect(self.example_requested)

        content = QWidget()
        content_box = QVBoxLayout(content)
        content_box.setContentsMargins(0, 0, 0, 0)
        content_box.setSpacing(12)
        file_row = QHBoxLayout()
        self._path_label = plain_label(name="trace-path")
        self._path_label.setProperty("role", "muted")
        file_row.addWidget(self._path_label, 1)
        self._run_picker = QComboBox()
        self._run_picker.setObjectName("run-picker")
        self._run_picker.setVisible(False)
        self._run_picker.currentIndexChanged.connect(self._on_run_changed)
        file_row.addWidget(self._run_picker)
        content_box.addLayout(file_row)

        self._status = error_banner("trace-status-banner")
        self._status.label.setObjectName("trace-status")
        content_box.addWidget(self._status)

        self.trace_splitter = QSplitter(Qt.Orientation.Horizontal)
        self.trace_splitter.setObjectName("trace-splitter")
        self.trace_splitter.setChildrenCollapsible(False)

        self._timeline_scroll = QScrollArea()
        self._timeline_scroll.setWidgetResizable(True)
        self._timeline_host = QWidget()
        self._timeline_layout = QVBoxLayout(self._timeline_host)
        self._timeline_layout.setContentsMargins(0, 0, 0, 0)
        self._timeline_layout.setSpacing(4)
        self._timeline_layout.addStretch()
        self._timeline_scroll.setWidget(self._timeline_host)
        timeline_wrap = panel(section_title("Execution timeline"), self._timeline_scroll)

        inspector_head = QWidget()
        inspector_header = QHBoxLayout(inspector_head)
        inspector_header.setContentsMargins(0, 0, 0, 0)
        inspector_header.addWidget(section_title("Inspector"))
        inspector_header.addStretch()
        self._show_secrets = QCheckBox("Show secrets")
        self._show_secrets.setObjectName("show-secrets")
        self._show_secrets.setChecked(False)
        self._show_secrets.toggled.connect(self._refresh_inspector)
        inspector_header.addWidget(self._show_secrets)

        self._inspector_scroll = QScrollArea()
        self._inspector_scroll.setWidgetResizable(True)
        self._inspector_host = QWidget()
        self._inspector_layout = QVBoxLayout(self._inspector_host)
        self._inspector_layout.setContentsMargins(0, 0, 4, 0)
        self._inspector_layout.setSpacing(6)
        self._inspector_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self._inspector_scroll.setWidget(self._inspector_host)

        self.trace_splitter.addWidget(timeline_wrap)
        self.trace_splitter.addWidget(panel(inspector_head, self._inspector_scroll))
        self.trace_splitter.setHandleWidth(12)
        content_box.addWidget(self.trace_splitter, 1)

        self._body = QStackedWidget()
        self._body.addWidget(self._empty)
        self._body.addWidget(content)
        layout.addWidget(self._body, 1)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            for url in event.mimeData().urls():
                path = url.toLocalFile()
                if path and self._is_trace_path(path):
                    event.acceptProposedAction()
                    return
        event.ignore()

    def dropEvent(self, event: QDropEvent) -> None:
        for url in event.mimeData().urls():
            path = url.toLocalFile()
            if path and self._is_trace_path(path):
                self.open_path(path)
                event.acceptProposedAction()
                return
        event.ignore()

    @staticmethod
    def _is_trace_path(path: str) -> bool:
        lower = path.lower()
        return lower.endswith(".json") or lower.endswith(".jsonl")

    def _open_file_dialog(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Open trace", "", TRACE_FILTER)
        if path:
            self.open_path(path)

    def open_path(self, path: str) -> None:
        """Load a file the user picked; a bad file shows an inline error, not a crash."""
        try:
            self.load_file(path)
        except (OSError, ValueError) as exc:
            self._error.show_message(
                "danger", f"Could not open {Path(path).name}: {exc}", "Choose another file"
            )

    def error_text(self) -> str:
        """The inline error shown, or "" (for tests)."""
        return self._error.label.text() if self._error.isVisibleTo(self) else ""

    def load_file(self, path: str) -> None:
        """Load a trace from disk and refresh the UI. Raises on a bad file."""
        path = str(path)
        runs = load_document(path)  # raise before any state changes
        self._trace_path = path
        self._runs = runs
        self._run_index = 0
        self._populate_run_picker()
        self._apply_run(self._run_index)
        label = FORMAT_LABELS.get(runs[0].get("source"), "PlumbDoctor steps")
        self._path_label.setText(f"{Path(path).name}  ·  {label}")
        self._path_label.setToolTip(path)
        self._error.hide()
        self._body.setCurrentIndex(1)

    def _populate_run_picker(self) -> None:
        self._run_picker.blockSignals(True)
        self._run_picker.clear()
        multi = len(self._runs) > 1
        self._run_picker.setVisible(multi)
        if multi:
            for i, run in enumerate(self._runs):
                self._run_picker.addItem(run_label(run, i), i)
        self._run_picker.blockSignals(False)

    def _on_run_changed(self, index: int) -> None:
        if index < 0:
            return
        self._run_index = index
        self._apply_run(index)

    def _apply_run(self, index: int) -> None:
        if not self._runs or index >= len(self._runs):
            return
        raw = self._runs[index]
        self._raw_envelope = raw
        self._redacted_envelope = redact_trace(raw)
        # Always diagnose on the raw envelope; display redacted copy by default.
        self._diagnosis = diagnose(raw)
        broken_idx = self._diagnosis.get("step_index")
        if not self._diagnosis.get("ok") and broken_idx is not None:
            self._selected_step_index = broken_idx
        elif raw.get("steps"):
            self._selected_step_index = 0
        else:
            self._selected_step_index = None

        self._refresh_timeline()
        self._refresh_inspector()
        self._refresh_status()
        self.trace_changed.emit(
            raw,
            self._redacted_envelope,
            self._diagnosis,
            self._trace_path,
        )

    def set_diagnosis(self, diagnosis: dict) -> None:
        """Show a diagnosis refined elsewhere (for example with a baseline run)."""
        self._diagnosis = diagnosis
        self._refresh_timeline()
        self._refresh_inspector()
        self._refresh_status()

    def _on_step_selected(self, step_index: int) -> None:
        self._selected_step_index = step_index
        for i in range(self._timeline_layout.count()):
            row = self._timeline_layout.itemAt(i).widget()
            if isinstance(row, _TimelineRow):
                row.setProperty("selected", row._step_index == step_index)
                restyle(row)
        self._refresh_inspector()

    def _clear_layout(self, layout: QVBoxLayout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()

    def _refresh_timeline(self) -> None:
        self._clear_layout(self._timeline_layout)
        envelope = self._redacted_envelope
        if not envelope:
            self._timeline_layout.addStretch()
            return

        diagnosis = self._diagnosis or {}
        broken_idx = diagnosis.get("step_index")
        missing = diagnosis.get("missing_field")

        for index, step in enumerate(envelope.get("steps", [])):
            row = _TimelineRow(index)
            is_broken = not diagnosis.get("ok") and index == broken_idx
            row.setObjectName("broken-step" if is_broken else "timeline-row")
            row.setProperty("selected", index == self._selected_step_index)
            row.clicked.connect(self._on_step_selected)

            status = step.get("status") or ""
            row.setAccessibleName(
                f"Step {index + 1}: {step.get('name') or 'unnamed'}"
                + (f", {status}" if status else "")
                + (", first broken handoff" if is_broken else "")
            )

            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(10, 8, 10, 8)
            row_layout.setSpacing(10)

            number = plain_label(f"{index + 1}", "step-number")
            number.setFixedWidth(22)
            row_layout.addWidget(number)

            text = QVBoxLayout()
            text.setSpacing(2)
            text.addWidget(plain_label(step.get("name") or f"Step {index + 1}", "step-name"))
            if is_broken:
                text.addWidget(plain_label(
                    f"First broken handoff · missing: {missing}"
                    if missing is not None
                    else "First failure · recorded error",
                    "missing-field",
                ))
            row_layout.addLayout(text, 1)

            if step.get("status"):
                status = step["status"]
                chip = plain_label(
                    {"ok": "OK", "failed": "Failed"}.get(status, status), "step-status"
                )
                chip.setProperty("status", status if status in ("ok", "failed") else "other")
                chip.setProperty("badge", True)
                chip.setProperty(
                    "badgeTone", {"ok": "success", "failed": "danger"}.get(status, "neutral")
                )
                chip.setWordWrap(False)
                row_layout.addWidget(chip)
            if step.get("duration_ms") is not None:
                took = plain_label(format_duration(step["duration_ms"]), "step-duration")
                took.setWordWrap(False)
                row_layout.addWidget(took)

            self._timeline_layout.addWidget(row)

        self._timeline_layout.addStretch()

    def _display_envelope(self) -> dict | None:
        if self._raw_envelope is None:
            return None
        if self._show_secrets.isChecked():
            return self._raw_envelope
        return self._redacted_envelope

    def _add_line(self, text: str, name: str = "") -> None:
        line = plain_label(text, name)
        line.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        if name == "input-line":
            line.setProperty("role", "mono")
        self._inspector_layout.addWidget(line)

    def _refresh_inspector(self) -> None:
        self._clear_layout(self._inspector_layout)
        diagnosis = self._diagnosis
        envelope = self._display_envelope()
        if not diagnosis or not envelope:
            return

        steps = envelope.get("steps", [])
        idx = self._selected_step_index
        if idx is None or idx >= len(steps):
            self._add_line("No steps in this run.")
            return

        step = steps[idx]
        self._add_line(
            f"Step {idx + 1}: {step.get('name') or '(unnamed)'}", "inspector-step-name"
        )

        if not diagnosis.get("ok") and idx == diagnosis.get("step_index"):
            shown = diagnosis if self._show_secrets.isChecked() else redact(diagnosis)
            for finding in format_findings(shown):
                self._add_line(
                    finding,
                    "finding-confirmed" if finding.startswith("[CONFIRMED]") else "finding-inferred",
                )
            self._inspector_layout.addSpacing(6)

        facts = [f"Status: {step['status']}"] if step.get("status") else []
        if step.get("started_at"):
            facts.append(f"Started: {step['started_at']}")
        if step.get("duration_ms") is not None:
            facts.append(f"Took: {format_duration(step['duration_ms'])}")
        if facts:
            self._add_line("   ".join(facts))
        if step.get("error"):
            self._add_line(f"Recorded error: {step['error']}")

        kind = "Fields its expressions read" if envelope.get("contract") == "inferred" else "Required fields"
        self._add_line(f"{kind}: " + (", ".join(step.get("required", [])) or "(none)"))

        inputs = step.get("inputs", {})
        self._add_line("Observed keys: " + (", ".join(inputs) if inputs else "(none)"))

        if inputs:
            self._add_line("Inputs:", "inspector-heading")
            for key, value in sorted(inputs.items()):
                self._add_line(f"  {key}: {self._format_value(value)}", "input-line")
        else:
            self._add_line("Inputs: (none)")

    @staticmethod
    def _format_value(value: object) -> str:
        if isinstance(value, (dict, list)):
            return json.dumps(value, ensure_ascii=False)
        return str(value)

    def _refresh_status(self) -> None:
        d = self._diagnosis
        if not d:
            self._status.hide()
            return
        d = redact(d)
        warnings = "".join(f" Warning: {text}" for text in d.get("warnings") or [])
        if d.get("ok"):
            self._status.show_message("warning" if warnings else "success",
                                      "No broken handoff detected." + warnings)
            return
        if d.get("missing_field") is not None:
            text = (
                f"First broken handoff at step {d['step_index'] + 1} “{d.get('step_name')}”: "
                f"missing {'field it reads' if d.get('inferred_contract') else 'required field'} "
                f"“{d.get('missing_field')}”."
            )
        else:
            text = (
                f"First failure at step {d['step_index'] + 1} “{d.get('step_name')}”: "
                "the tool recorded an error and no earlier input is missing."
            )
        self._status.show_message(
            "danger", text + " See Evidence for what is confirmed and what is inferred." + warnings
        )

    def inspector_text(self) -> str:
        """Concatenated visible inspector labels (for tests)."""
        parts: list[str] = []
        for i in range(self._inspector_layout.count()):
            item = self._inspector_layout.itemAt(i)
            w = item.widget()
            if isinstance(w, QLabel):
                parts.append(w.text())
        return "\n".join(parts)
