"""Main window with sidebar navigation and wired Trace / Evidence / Repair pages."""

from __future__ import annotations

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from plumbdoctor.gui.evidence_page import EvidencePage
from plumbdoctor.gui.repair_page import RepairPage
from plumbdoctor.gui.theme import (
    SETTINGS_APP,
    SETTINGS_ORG,
    THEME_KEY,
    build_stylesheet,
)
from plumbdoctor.gui.trace_page import TracePage


class MainWindow(QMainWindow):
    """Primary window: sidebar plus stacked Trace / Evidence / Repair pages."""

    def __init__(
        self,
        settings: QSettings | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("PlumbDoctor")
        self.resize(1100, 720)

        self._settings = settings or QSettings(SETTINGS_ORG, SETTINGS_APP)
        theme = self._settings.value(THEME_KEY, "dark")
        if theme not in ("dark", "light"):
            theme = "dark"
        self._theme = theme

        self._raw_envelope: dict | None = None
        self._redacted_envelope: dict | None = None
        self._diagnosis: dict | None = None
        self._trace_path = ""
        self._baseline_path = ""

        central = QWidget()
        self.setCentralWidget(central)
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(200)
        side_layout = QVBoxLayout(sidebar)
        side_layout.setContentsMargins(12, 16, 12, 16)
        side_layout.setSpacing(8)

        self._nav_group = QButtonGroup(self)
        self._nav_group.setExclusive(True)

        self._btn_trace = QPushButton("Trace")
        self._btn_trace.setObjectName("nav-trace")
        self._btn_trace.setCheckable(True)
        self._btn_trace.setChecked(True)

        self._btn_evidence = QPushButton("Evidence")
        self._btn_evidence.setObjectName("nav-evidence")
        self._btn_evidence.setCheckable(True)

        self._btn_repair = QPushButton("Repair")
        self._btn_repair.setObjectName("nav-repair")
        self._btn_repair.setCheckable(True)

        for idx, btn in enumerate(
            (self._btn_trace, self._btn_evidence, self._btn_repair)
        ):
            self._nav_group.addButton(btn, idx)
            side_layout.addWidget(btn)

        side_layout.addStretch()

        self._theme_toggle = QPushButton()
        self._theme_toggle.setObjectName("theme-toggle")
        self._update_theme_toggle_label()
        self._theme_toggle.clicked.connect(self._toggle_theme)
        side_layout.addWidget(self._theme_toggle)

        root.addWidget(sidebar)

        self._stack = QStackedWidget()
        self.trace_page = TracePage(self)
        self.evidence_page = EvidencePage(self)
        self.repair_page = RepairPage(self)
        self._stack.addWidget(self.trace_page)
        self._stack.addWidget(self.evidence_page)
        self._stack.addWidget(self.repair_page)
        root.addWidget(self._stack, 1)

        self._btn_trace.clicked.connect(lambda: self._stack.setCurrentIndex(0))
        self._btn_evidence.clicked.connect(lambda: self._stack.setCurrentIndex(1))
        self._btn_repair.clicked.connect(lambda: self._stack.setCurrentIndex(2))

        self.trace_page.trace_changed.connect(self._on_trace_changed)
        self.evidence_page.baseline_changed.connect(self._on_baseline_changed)
        self.evidence_page.candidate_selected.connect(
            self.repair_page.set_selected_mapping
        )
        self.evidence_page.ai_result_changed.connect(
            self.repair_page.set_ai_result
        )

    def _on_trace_changed(
        self,
        raw_envelope: dict,
        redacted_envelope: dict,
        diagnosis: dict,
        trace_path: str,
    ) -> None:
        self._raw_envelope = raw_envelope
        self._redacted_envelope = redacted_envelope
        self._trace_path = trace_path
        self.evidence_page.set_context(
            raw_envelope, redacted_envelope, diagnosis, trace_path=trace_path
        )
        effective_diagnosis = self.evidence_page.current_diagnosis() or diagnosis
        self._diagnosis = effective_diagnosis
        self.repair_page.set_context(
            raw_envelope,
            redacted_envelope,
            effective_diagnosis,
            trace_path=trace_path,
            baseline_path=self._baseline_path,
        )

    def _on_baseline_changed(
        self,
        baseline_path: str,
        _baseline_raw: dict,
        updated_diagnosis: dict,
    ) -> None:
        self._baseline_path = baseline_path
        self._diagnosis = updated_diagnosis
        self.repair_page.set_context(
            self._raw_envelope,
            self._redacted_envelope,
            updated_diagnosis,
            trace_path=self._trace_path,
            baseline_path=baseline_path,
        )

    def _update_theme_toggle_label(self) -> None:
        if self._theme == "dark":
            self._theme_toggle.setText("Light mode")
        else:
            self._theme_toggle.setText("Dark mode")

    def _toggle_theme(self) -> None:
        self._theme = "light" if self._theme == "dark" else "dark"
        self._settings.setValue(THEME_KEY, self._theme)
        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet(build_stylesheet(self._theme))
        self._update_theme_toggle_label()

    def current_theme(self) -> str:
        return self._theme

    def load_file(self, path: str) -> None:
        """Load a trace file into the Trace page."""
        self._stack.setCurrentIndex(0)
        self._btn_trace.setChecked(True)
        self.trace_page.load_file(path)
