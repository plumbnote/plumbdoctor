"""Trace viewer: open files, timeline, and inspector."""

from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QDragEnterEvent, QDropEvent, QMouseEvent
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
    QVBoxLayout,
    QWidget,
)

from plumbdoctor.diagnose import diagnose
from plumbdoctor.trace import load_trace, redact_trace


def _load_runs(path: str) -> list:
    """Load all runs from a trace file, using load_document from plumbdoctor.trace."""
    try:
        from plumbdoctor.trace import load_document

        return load_document(path)
    except (ImportError, AttributeError):
        # Fallback only if core load_document has not been merged yet.
        p = Path(path)
        if p.suffix.lower() == ".jsonl":
            from plumbdoctor.trace import _normalize_envelope

            runs = []
            with open(p, "r", encoding="utf-8") as f:
                for line in f:
                    stripped = line.strip()
                    if stripped:
                        runs.append(_normalize_envelope(json.loads(stripped)))
            return runs
        with open(p, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict) and "runs" in data:
            from plumbdoctor.trace import _normalize_envelope

            return [_normalize_envelope(item) for item in data["runs"]]
        return [load_trace(path)]


class _TimelineRow(QFrame):
    """Clickable execution timeline row."""

    clicked = Signal(int)

    def __init__(self, step_index: int, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._step_index = step_index
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        self.clicked.emit(self._step_index)
        super().mousePressEvent(event)


class TracePage(QWidget):
    """Inspect execution traces and show diagnosis."""

    trace_changed = Signal(object, object, object, str)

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
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        toolbar = QHBoxLayout()
        self._open_btn = QPushButton("Open…")
        self._open_btn.setObjectName("open-trace")
        self._open_btn.clicked.connect(self._open_file_dialog)
        toolbar.addWidget(self._open_btn)

        self._path_label = QLabel("No trace loaded (drag & drop .json or .jsonl)")
        self._path_label.setWordWrap(True)
        toolbar.addWidget(self._path_label, 1)

        self._run_picker = QComboBox()
        self._run_picker.setObjectName("run-picker")
        self._run_picker.setVisible(False)
        self._run_picker.currentIndexChanged.connect(self._on_run_changed)
        toolbar.addWidget(self._run_picker)

        layout.addLayout(toolbar)

        self.trace_splitter = QSplitter(Qt.Orientation.Horizontal)
        self.trace_splitter.setObjectName("trace-splitter")
        self.trace_splitter.setChildrenCollapsible(False)

        timeline_wrap = QWidget()
        timeline_box = QVBoxLayout(timeline_wrap)
        timeline_box.setContentsMargins(0, 0, 0, 0)
        timeline_box.addWidget(self._section_label("Execution timeline"))
        self._timeline_scroll = QScrollArea()
        self._timeline_scroll.setWidgetResizable(True)
        self._timeline_host = QWidget()
        self._timeline_layout = QVBoxLayout(self._timeline_host)
        self._timeline_layout.setContentsMargins(0, 0, 0, 0)
        self._timeline_layout.setSpacing(4)
        self._timeline_layout.addStretch()
        self._timeline_scroll.setWidget(self._timeline_host)
        timeline_box.addWidget(self._timeline_scroll, 1)

        inspector_wrap = QWidget()
        inspector_box = QVBoxLayout(inspector_wrap)
        inspector_box.setContentsMargins(0, 0, 0, 0)
        inspector_header = QHBoxLayout()
        inspector_header.addWidget(self._section_label("Inspector"))
        inspector_header.addStretch()
        self._show_secrets = QCheckBox("Show secrets")
        self._show_secrets.setObjectName("show-secrets")
        self._show_secrets.setChecked(False)
        self._show_secrets.toggled.connect(self._refresh_inspector)
        inspector_header.addWidget(self._show_secrets)
        inspector_box.addLayout(inspector_header)

        self._inspector_scroll = QScrollArea()
        self._inspector_scroll.setWidgetResizable(True)
        self._inspector_host = QWidget()
        self._inspector_layout = QVBoxLayout(self._inspector_host)
        self._inspector_layout.setContentsMargins(8, 8, 8, 8)
        self._inspector_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self._inspector_scroll.setWidget(self._inspector_host)
        inspector_box.addWidget(self._inspector_scroll, 1)

        self.trace_splitter.addWidget(timeline_wrap)
        self.trace_splitter.addWidget(inspector_wrap)
        layout.addWidget(self.trace_splitter, 1)

        self._status = QLabel("")
        self._status.setObjectName("trace-status")
        self._status.setWordWrap(True)
        layout.addWidget(self._status)

    @staticmethod
    def _section_label(text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("section-title")
        return label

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
                self.load_file(path)
                event.acceptProposedAction()
                return
        event.ignore()

    @staticmethod
    def _is_trace_path(path: str) -> bool:
        lower = path.lower()
        return lower.endswith(".json") or lower.endswith(".jsonl")

    def _open_file_dialog(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Open trace",
            "",
            "Trace files (*.json *.jsonl);;JSON (*.json);;JSONL (*.jsonl)",
        )
        if path:
            self.load_file(path)

    def load_file(self, path: str) -> None:
        """Load a trace from disk and refresh the UI."""
        path = str(path)
        self._trace_path = path
        self._runs = _load_runs(path)
        self._run_index = 0
        self._populate_run_picker()
        self._apply_run(self._run_index)
        self._path_label.setText(path)

    def _populate_run_picker(self) -> None:
        self._run_picker.blockSignals(True)
        self._run_picker.clear()
        multi = len(self._runs) > 1
        self._run_picker.setVisible(multi)
        if multi:
            for i, run in enumerate(self._runs):
                label = self._run_label(run, i)
                self._run_picker.addItem(label, i)
        self._run_picker.blockSignals(False)

    @staticmethod
    def _run_label(run: dict, index: int) -> str:
        steps = run.get("steps", [])
        if steps:
            first = steps[0].get("name", "")
            return f"Run {index + 1}: {first}" if first else f"Run {index + 1}"
        return f"Run {index + 1}"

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

    def _on_step_selected(self, step_index: int) -> None:
        self._selected_step_index = step_index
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
        if not self._raw_envelope:
            self._timeline_layout.addStretch()
            return

        diagnosis = self._diagnosis or {}
        broken_idx = diagnosis.get("step_index")
        missing = diagnosis.get("missing_field")

        for index, step in enumerate(self._raw_envelope.get("steps", [])):
            row = _TimelineRow(index)
            is_broken = not diagnosis.get("ok") and index == broken_idx
            row.setObjectName("broken-step" if is_broken else "timeline-row")
            row.clicked.connect(self._on_step_selected)

            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(8, 6, 8, 6)

            name_lbl = QLabel(step.get("name", f"Step {index + 1}"))
            name_lbl.setObjectName("step-name")
            row_layout.addWidget(name_lbl, 1)

            if is_broken:
                detail = QLabel(f"Missing: {missing}")
                detail.setObjectName("missing-field")
                row_layout.addWidget(detail)

            self._timeline_layout.addWidget(row)

        self._timeline_layout.addStretch()

    def _display_envelope(self) -> dict | None:
        if self._raw_envelope is None:
            return None
        if self._show_secrets.isChecked():
            return self._raw_envelope
        return self._redacted_envelope

    def _refresh_inspector(self) -> None:
        self._clear_layout(self._inspector_layout)
        diagnosis = self._diagnosis
        envelope = self._display_envelope()
        if not diagnosis or not envelope:
            return

        steps = envelope.get("steps", [])
        idx = self._selected_step_index
        if idx is None or idx >= len(steps):
            lbl = QLabel("No steps in this run.")
            self._inspector_layout.addWidget(lbl)
            return

        step = steps[idx]
        step_title = QLabel(f"Step: {step.get('name', f'Step {idx + 1}')}")
        step_title.setObjectName("inspector-step-name")
        self._inspector_layout.addWidget(step_title)

        req = QLabel(
            "Required fields: "
            + (", ".join(step.get("required", [])) or "(none)")
        )
        self._inspector_layout.addWidget(req)

        inputs = step.get("inputs", {})
        observed = list(inputs.keys())
        obs_lbl = QLabel(
            "Observed keys: " + (", ".join(observed) if observed else "(none)")
        )
        self._inspector_layout.addWidget(obs_lbl)

        if inputs:
            self._inspector_layout.addWidget(QLabel("Inputs:"))
            for key, value in sorted(inputs.items()):
                text = self._format_value(value)
                line = QLabel(f"  {key}: {text}")
                line.setWordWrap(True)
                line.setTextInteractionFlags(
                    Qt.TextInteractionFlag.TextSelectableByMouse
                )
                self._inspector_layout.addWidget(line)
        else:
            self._inspector_layout.addWidget(QLabel("Inputs: (none)"))

    @staticmethod
    def _format_value(value: object) -> str:
        if isinstance(value, (dict, list)):
            return json.dumps(value, ensure_ascii=False)
        return str(value)

    def _refresh_status(self) -> None:
        d = self._diagnosis
        if not d:
            self._status.setText("")
            return
        if d.get("ok"):
            self._status.setText("No broken handoff detected.")
        else:
            self._status.setText(
                f"Broken at step “{d.get('step_name')}”: "
                f"missing required field “{d.get('missing_field')}”."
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
