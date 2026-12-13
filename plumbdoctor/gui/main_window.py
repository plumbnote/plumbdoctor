"""Main window with sidebar navigation and wired Trace / Evidence / Repair pages."""

from __future__ import annotations

from pathlib import Path

import html
import queue
import time

from PySide6.QtCore import QSettings, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QCloseEvent, QKeySequence, QShowEvent
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSplitter,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from plumbdoctor.gui.command_palette import CommandEntry, CommandPaletteDialog
from plumbdoctor.gui.evidence_page import EvidencePage
from plumbdoctor.gui.guide_dialog import GuideDialog
from plumbdoctor.gui.repair_page import RepairPage
from plumbdoctor.gui.sync_watcher import PlumbnoteSyncWatcher
from plumbdoctor.gui import theme
from plumbdoctor.gui.theme import (
    SETTINGS_APP,
    SETTINGS_ORG,
    THEME_KEY,
    concrete_theme,
    normalize_theme,
    set_icon,
)
from plumbdoctor.gui.trace_page import TracePage
from plumbdoctor import __version__, updater
from plumbnote_common import design
from plumbnote_common import qt as pn
from plumbdoctor.providers import (
    default_settings_path,
    format_provider_status,
    load_theme_preference,
)


UPDATE_CHECK_KEY = "updates/check"
UPDATE_LAST_KEY = "updates/last_check"
GUIDE_SEEN_KEY = "guide/seen"
AI_OFF_TEXT = "AI: off · <a href=\"#ai\">turn on</a>"
AI_HELP = (
    "Ask AI uses the provider that is active in PlumbCenter → Providers. Add a provider there and "
    "make it active; PlumbDoctor picks it up from ~/.plumbnote/providers.json at once, with no "
    "restart.\n\nAI is optional: the diagnosis, evidence and repair never use it, and nothing is "
    "sent unless you click Ask AI and confirm."
)
UPDATE_INTERVAL_SECONDS = 24 * 60 * 60


class MainWindow(QMainWindow):
    """Primary window: sidebar plus stacked Trace / Evidence / Repair pages."""

    update_found = Signal(object)  # {"version", "url"} or None, emitted on the UI thread

    def __init__(
        self,
        settings: QSettings | None = None,
        parent: QWidget | None = None,
        providers_path: str | Path | None = None,
        settings_path: str | Path | None = None,
    ) -> None:
        settings = settings or QSettings(SETTINGS_ORG, SETTINGS_APP)
        settings_path = Path(settings_path) if settings_path is not None else default_settings_path()
        shared = load_theme_preference(settings_path)
        preference = shared if shared is not None else normalize_theme(settings.value(THEME_KEY, "dark"))
        resolved = concrete_theme(preference)
        # Style the application before this window exists: every widget is then polished once.
        palette = theme.apply(QApplication.instance(), resolved)

        super().__init__(parent)
        self.setWindowTitle(f"PlumbDoctor {__version__}")
        self.resize(1100, 720)

        self._settings = settings
        self._settings_path = settings_path
        self._providers_path = (
            Path(providers_path)
            if providers_path is not None
            else self._settings_path.parent / "providers.json"
        )
        self._theme_preference = preference
        self._theme = resolved
        self._palette = palette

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
        sidebar.setMinimumWidth(180)
        sidebar.setMaximumWidth(320)
        side_layout = QVBoxLayout(sidebar)
        side_layout.setContentsMargins(12, 16, 12, 12)
        side_layout.setSpacing(2)

        brand = QLabel("PlumbDoctor")
        brand.setObjectName("brandTitle")
        brand_sub = QLabel("Find the first broken handoff")
        brand_sub.setObjectName("brandSubtitle")
        side_layout.addWidget(brand)
        side_layout.addWidget(brand_sub)
        side_layout.addSpacing(16)

        self._nav_group = QButtonGroup(self)
        self._nav_group.setExclusive(True)

        self._nav_buttons = []
        for idx, (title, icon) in enumerate(
            (("Trace", "activity"), ("Evidence", "search"), ("Repair", "list-checks"))
        ):
            btn = QPushButton(title)
            btn.setObjectName(f"nav-{title.lower()}")
            btn.setProperty("navItem", True)
            btn.setCheckable(True)
            set_icon(btn, icon, self._palette.text_muted)
            btn.clicked.connect(lambda _=False, idx=idx: self.show_page(idx))
            self._nav_group.addButton(btn, idx)
            side_layout.addWidget(btn)
            self._nav_buttons.append(btn)
        self._nav_buttons[0].setChecked(True)

        side_layout.addStretch()

        self._provider_label = QLabel(AI_OFF_TEXT)
        self._provider_label.setObjectName("provider-status")
        self._provider_label.setProperty("role", "muted")
        self._provider_label.setWordWrap(True)
        self._provider_label.setTextFormat(Qt.TextFormat.RichText)  # only fixed text: provider names go through html.escape
        self._provider_label.setToolTip(
            "Optional. Set up an AI provider in PlumbCenter → Providers to use Ask AI. "
            "Nothing is sent unless you click Ask AI and confirm."
        )
        self._provider_label.linkActivated.connect(lambda _link: self.show_ai_help())
        side_layout.addWidget(self._provider_label)

        self._update_label = QLabel()
        self._update_label.setObjectName("update-available")
        self._update_label.setWordWrap(True)
        self._update_label.setOpenExternalLinks(True)
        self._update_label.setProperty("role", "muted")
        self._update_label.hide()
        side_layout.addWidget(self._update_label)
        self.update_found.connect(self._show_update)
        # The check thread only puts its answer here; this window's timer picks it up. A thread that
        # emitted into the window itself could crash the process if the window was already gone.
        self._update_queue: queue.SimpleQueue = queue.SimpleQueue()
        self._update_timer = QTimer(self)
        self._update_timer.setInterval(100)
        self._update_timer.timeout.connect(self._poll_update)

        side_layout.addSpacing(8)
        footer = QHBoxLayout()
        footer.setSpacing(4)
        self.guide_button = QPushButton("Guide")
        self.guide_button.setObjectName("guide-button")
        self.guide_button.setProperty("variant", "ghost")
        self.guide_button.setToolTip("Step-by-step guide to each screen (? or F1)")
        set_icon(self.guide_button, "info", self._palette.text_muted)
        self.guide_button.clicked.connect(lambda: self.open_guide())
        self.commands_button = QPushButton("Commands")
        self.commands_button.setObjectName("commands-button")
        self.commands_button.setProperty("variant", "ghost")
        self.commands_button.setToolTip("Command palette (Ctrl+K)")
        set_icon(self.commands_button, "command", self._palette.text_muted)
        self.commands_button.clicked.connect(self.open_command_palette)
        footer.addWidget(self.guide_button, 1)
        footer.addWidget(self.commands_button, 1)
        side_layout.addLayout(footer)
        side_layout.addSpacing(4)
        segmented = QFrame()
        segmented.setObjectName("theme-switch")
        segmented.setProperty("segmented", True)
        segmented.setToolTip("Theme: Dark, Light, or follow the system")
        seg_layout = QHBoxLayout(segmented)
        seg_layout.setContentsMargins(2, 2, 2, 2)
        seg_layout.setSpacing(2)
        self._theme_buttons: dict[str, QPushButton] = {}
        for name, icon in (("dark", "moon"), ("light", "sun"), ("system", "monitor")):
            button = QPushButton()
            button.setObjectName(f"theme-{name}")
            button.setProperty("segment", True)
            button.setToolTip(f"{name.capitalize()} theme" if name != "system" else "Follow the system theme")
            button.setAccessibleName(f"{name.capitalize()} theme")
            set_icon(button, icon, self._palette.text_muted)
            button.clicked.connect(lambda _=False, name=name: self.set_theme(name))
            seg_layout.addWidget(button, 1)
            self._theme_buttons[name] = button
        side_layout.addWidget(segmented)
        self._sync_theme_buttons()

        self._stack = QStackedWidget()
        self.trace_page = TracePage(self)
        self.evidence_page = EvidencePage(self)
        self.repair_page = RepairPage(self)
        self._stack.addWidget(self.trace_page)
        self._stack.addWidget(self.evidence_page)
        self._stack.addWidget(self.repair_page)
        self.main_splitter = QSplitter(Qt.Orientation.Horizontal)
        self.main_splitter.setObjectName("main-splitter")
        self.main_splitter.setChildrenCollapsible(False)
        self.main_splitter.addWidget(sidebar)
        self.main_splitter.addWidget(self._stack)
        self.main_splitter.setStretchFactor(1, 1)
        self.main_splitter.setSizes([design.SIDEBAR_WIDTH, 1000])
        root.addWidget(self.main_splitter, 1)

        self.trace_page.trace_changed.connect(self._on_trace_changed)
        self.trace_page.example_requested.connect(self.load_example)
        self.evidence_page.open_trace_requested.connect(lambda: self.show_page(0))
        self.repair_page.open_trace_requested.connect(lambda: self.show_page(0))
        self.evidence_page.baseline_changed.connect(self._on_baseline_changed)
        self.evidence_page.candidate_selected.connect(
            self.repair_page.set_selected_mapping
        )
        self.evidence_page.ai_result_changed.connect(
            self.repair_page.set_ai_result
        )

        self._palette_action = QAction("Command palette", self)
        self._palette_action.setObjectName("command-palette-action")
        self._palette_action.setShortcut(QKeySequence("Ctrl+K"))
        self._palette_action.triggered.connect(self.open_command_palette)
        self.addAction(self._palette_action)

        self._guide_action = QAction("Guide", self)
        self._guide_action.setObjectName("guide-action")
        self._guide_action.setShortcuts([QKeySequence("?"), QKeySequence("F1")])
        self._guide_action.triggered.connect(lambda: self.open_guide())
        self.addAction(self._guide_action)
        self.guide: GuideDialog | None = None

        self._watcher = PlumbnoteSyncWatcher(
            self._providers_path,
            self._settings_path,
            parent=self,
        )
        self._watcher.providersUpdated.connect(self._on_providers_updated)
        self._watcher.themeUpdated.connect(self._on_shared_theme)
        self._watcher.refresh_now()
        self._apply_stylesheet()  # recolours the icons; the stylesheet itself is already in place
        pn.watch_system_theme(QApplication.instance(), self._on_system_scheme)
        self._geometry_restored = False
        self._restore_geometry()

    def _on_trace_changed(
        self,
        raw_envelope: dict,
        redacted_envelope: dict,
        diagnosis: dict,
        trace_path: str,
    ) -> None:
        if self._trace_path and trace_path != self._trace_path:
            # A baseline or regression runs chosen for another file (the
            # example, say) say nothing about this one.
            self.evidence_page.clear_baseline()
            self.repair_page.clear_regressions()
            self._baseline_path = ""
        self._raw_envelope = raw_envelope
        self._redacted_envelope = redacted_envelope
        self._trace_path = trace_path
        self.evidence_page.set_context(
            raw_envelope, redacted_envelope, diagnosis, trace_path=trace_path
        )
        effective_diagnosis = self.evidence_page.current_diagnosis() or diagnosis
        self._diagnosis = effective_diagnosis
        if effective_diagnosis is not diagnosis:
            self.trace_page.set_diagnosis(effective_diagnosis)
        self.repair_page.set_context(
            raw_envelope,
            redacted_envelope,
            effective_diagnosis,
            trace_path=trace_path,
            baseline_path=self._baseline_path,
            baseline=self.evidence_page.baseline_envelope(),
        )

    def _on_baseline_changed(
        self,
        baseline_path: str,
        _baseline_raw: dict,
        updated_diagnosis: dict,
    ) -> None:
        self._baseline_path = baseline_path
        self._diagnosis = updated_diagnosis
        if updated_diagnosis is not None:
            self.trace_page.set_diagnosis(updated_diagnosis)
        self.repair_page.set_context(
            self._raw_envelope,
            self._redacted_envelope,
            updated_diagnosis,
            trace_path=self._trace_path,
            baseline_path=baseline_path,
            baseline=_baseline_raw,
        )

    def _sync_theme_buttons(self) -> None:
        for name, button in self._theme_buttons.items():
            button.setProperty("selected", name == self._theme_preference)
            theme.restyle(button)

    def set_theme(self, preference: str) -> None:
        """Use "dark", "light" or "system" (follow the OS) and remember it."""
        self._theme_preference = normalize_theme(preference)
        self._theme = concrete_theme(self._theme_preference)
        self._settings.setValue(THEME_KEY, self._theme_preference)
        self._apply_stylesheet()
        self._sync_theme_buttons()

    def _toggle_theme(self) -> None:
        self.set_theme("light" if self._theme == "dark" else "dark")

    def _on_system_scheme(self) -> None:
        if self._theme_preference == "system":
            self.set_theme("system")

    def _apply_stylesheet(self) -> None:
        app = QApplication.instance()
        if app is not None:
            self._palette = theme.apply(app, self._theme)
        theme.retint(self, self._palette)
        self._render_update_label()

    def current_theme(self) -> str:
        return self._theme

    def theme_preference(self) -> str:
        return self._theme_preference

    def show_page(self, index: int) -> None:
        self._stack.setCurrentIndex(index)
        self._nav_buttons[index].setChecked(True)
        for i, button in enumerate(self._nav_buttons):
            button.setProperty("active", i == index)
            theme.restyle(button)
        theme.retint(self, self._palette)

    def load_file(self, path: str) -> None:
        """Load a trace file into the Trace page."""
        self.show_page(0)
        self.trace_page.load_file(path)

    def load_example(self) -> None:
        """Load the bundled broken n8n run with its baseline and regression runs."""
        from plumbdoctor.cli import EXAMPLES

        examples = Path(EXAMPLES)
        # The trace first: opening it clears a baseline chosen for another file.
        self.load_file(str(examples / "n8n-crm-sync-failed.json"))
        self.evidence_page.load_baseline(str(examples / "n8n-crm-sync-ok.json"))
        self.repair_page.load_regressions_file(
            str(examples / "n8n-crm-sync-regressions.json")
        )

    def _toggle_secrets(self) -> None:
        box = self.trace_page.findChild(QCheckBox, "show-secrets")
        if box is not None:
            box.setChecked(not box.isChecked())

    def command_entries(self) -> list[CommandEntry]:
        return [
            CommandEntry("help.guide", "Open the guide", "Help", "?", lambda: self.open_guide()),
            CommandEntry("help.ai", "How to turn on Ask AI", "Help", "", self.show_ai_help),
            CommandEntry("updates.toggle", "Turn the update check on or off", "Help", "",
                         self._toggle_update_check),
            CommandEntry("nav.trace", "Go to Trace", "Navigate", "", lambda: self.show_page(0)),
            CommandEntry("nav.evidence", "Go to Evidence", "Navigate", "", lambda: self.show_page(1)),
            CommandEntry("nav.repair", "Go to Repair", "Navigate", "", lambda: self.show_page(2)),
            CommandEntry(
                "theme.toggle",
                "Switch between dark and light theme",
                "View",
                "",
                self._toggle_theme,
            ),
            CommandEntry("theme.system", "Follow the system theme", "View", "",
                         lambda: self.set_theme("system")),
            CommandEntry("trace.open", "Open trace", "Trace", "", self.trace_page._open_file_dialog),
            CommandEntry("trace.example", "Open bundled example", "Trace", "", self.load_example),
            CommandEntry("trace.secrets", "Toggle show secrets", "Trace", "", self._toggle_secrets),
            CommandEntry(
                "evidence.baseline",
                "Load baseline",
                "Evidence",
                "",
                self.evidence_page._open_baseline_dialog,
            ),
            CommandEntry(
                "repair.regressions",
                "Choose regression runs",
                "Repair",
                "",
                self.repair_page.choose_regressions,
            ),
        ] + [
            CommandEntry(f"report.{fmt.lower()}", f"Export {fmt} report", "Report", "",
                         lambda fmt=fmt: self.repair_page.export_dialog(fmt))
            for fmt in ("JSON", "Markdown", "HTML", "JUnit")
        ]

    def update_check_enabled(self) -> bool:
        """The "Check for updates" setting (on by default) and PLUMBDOCTOR_NO_UPDATE_CHECK."""
        if updater.disabled_by_env():
            return False
        return str(self._settings.value(UPDATE_CHECK_KEY, "true")).lower() == "true"

    def set_update_check(self, enabled: bool) -> None:
        self._settings.setValue(UPDATE_CHECK_KEY, "true" if enabled else "false")
        if not enabled:
            self._update_label.hide()

    def _toggle_update_check(self) -> None:
        self.set_update_check(str(self._settings.value(UPDATE_CHECK_KEY, "true")).lower() != "true")

    def start_update_check(self, fetch=updater.fetch_latest, now=None) -> bool:
        """At most once a day, ask GitHub for a newer release on a background thread.

        Never blocks: the answer arrives later through update_found. Returns whether it started.
        """
        now = time.time() if now is None else now
        try:
            last = float(self._settings.value(UPDATE_LAST_KEY, 0) or 0)
        except (TypeError, ValueError):
            last = 0.0
        if not self.update_check_enabled() or 0 <= now - last < UPDATE_INTERVAL_SECONDS:
            return False
        self._settings.setValue(UPDATE_LAST_KEY, now)
        updater.check_in_background(self._update_queue.put, fetch=fetch)
        self._update_timer.start()
        return True

    def _poll_update(self) -> None:
        try:
            found = self._update_queue.get_nowait()
        except queue.Empty:
            return
        self._update_timer.stop()
        self.update_found.emit(found)

    def _show_update(self, found) -> None:
        if not found or not self.update_check_enabled():
            return
        self._update_found = found
        self._render_update_label()
        self._update_label.setToolTip("Opens the release page in your browser. Nothing is downloaded.")
        self._update_label.show()

    def _render_update_label(self) -> None:
        found = getattr(self, "_update_found", None)
        if not found:
            return
        accent = self._palette.accent  # the default link blue is unreadable on the dark sidebar
        url, version = html.escape(found["url"], quote=True), html.escape(found["version"])
        self._update_label.setText(
            f'<a style="color:{accent}" href="{url}">PlumbDoctor {version} is available</a>')

    def open_guide(self, tour: str = "start") -> GuideDialog:
        """Show the guide (the ? key) on the given tour."""
        self._settings.setValue(GUIDE_SEEN_KEY, True)
        if self.guide is None:
            self.guide = GuideDialog(self)
        self.guide.start(tour)
        self.guide.show()
        self.guide.raise_()
        return self.guide

    def open_guide_on_first_run(self) -> bool:
        """Open the guide if it has never been opened on this machine. Returns whether it opened."""
        if str(self._settings.value(GUIDE_SEEN_KEY, "false")).lower() == "true":
            return False
        self.open_guide()
        return True

    def show_ai_help(self) -> None:
        """Explain where Ask AI gets its provider (PlumbCenter → Providers)."""
        QMessageBox.information(self, "Turn on Ask AI", AI_HELP)

    def create_command_palette(self) -> CommandPaletteDialog:
        return CommandPaletteDialog(self.command_entries(), self)

    def open_command_palette(self) -> None:
        self.create_command_palette().exec()

    def _on_providers_updated(self, summary: dict) -> None:
        status = format_provider_status(summary)
        self._provider_label.setText(AI_OFF_TEXT if status == "Not configured" else html.escape(status))

    def _on_shared_theme(self, preference: str) -> None:
        self.set_theme(preference)

    def _settings_int(self, key: str) -> int | None:
        value = self._settings.value(key)
        try:
            return int(value)
        except (TypeError, ValueError):
            return None

    def _apply_saved_sizes(self, key: str, splitter: QSplitter) -> None:
        raw = self._settings.value(key)
        if not raw:
            return
        parts: list[int] = []
        for piece in str(raw).split(","):
            piece = piece.strip()
            if not piece:
                continue
            try:
                parts.append(int(piece))
            except ValueError:
                return
        if len(parts) == splitter.count() and all(part > 0 for part in parts):
            splitter.setSizes(parts)

    def _save_geometry(self) -> None:
        self._settings.setValue("ui/windowGeometry", self.saveGeometry())
        self._settings.setValue("ui/windowWidth", self.width())
        self._settings.setValue("ui/windowHeight", self.height())
        self._settings.setValue("ui/mainSplitter", self.main_splitter.saveState())
        self._settings.setValue("ui/traceSplitter", self.trace_page.trace_splitter.saveState())
        self._settings.setValue(
            "ui/mainSplitterSizes",
            ",".join(str(size) for size in self.main_splitter.sizes()),
        )
        self._settings.setValue(
            "ui/traceSplitterSizes",
            ",".join(str(size) for size in self.trace_page.trace_splitter.sizes()),
        )
        self._settings.sync()

    def _restore_geometry(self) -> None:
        geometry = self._settings.value("ui/windowGeometry")
        if geometry:
            self.restoreGeometry(geometry)
        width = self._settings_int("ui/windowWidth")
        height = self._settings_int("ui/windowHeight")
        if width and height:
            self.resize(width, height)
        main_state = self._settings.value("ui/mainSplitter")
        if main_state:
            self.main_splitter.restoreState(main_state)
        trace_state = self._settings.value("ui/traceSplitter")
        if trace_state:
            self.trace_page.trace_splitter.restoreState(trace_state)
        self._apply_saved_sizes("ui/mainSplitterSizes", self.main_splitter)
        self._apply_saved_sizes("ui/traceSplitterSizes", self.trace_page.trace_splitter)

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        if not self._geometry_restored:
            self._geometry_restored = True
            self._restore_geometry()

    def closeEvent(self, event: QCloseEvent) -> None:
        self._save_geometry()
        self._watcher.stop()
        super().closeEvent(event)
