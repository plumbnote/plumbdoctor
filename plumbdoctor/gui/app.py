"""GUI application entry point."""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QMessageBox

from plumbdoctor.gui.main_window import MainWindow
from plumbdoctor.gui.theme import (
    SETTINGS_APP,
    SETTINGS_ORG,
    THEME_KEY,
    build_stylesheet,
    concrete_theme,
)
from plumbdoctor.providers import default_settings_path, load_theme_preference


def trace_argument(argv: list[str]) -> str | None:
    """Return the first existing .json/.jsonl path after the program name."""
    for arg in argv[1:]:
        if arg.lower().endswith((".json", ".jsonl")) and Path(arg).is_file():
            return arg
    return None


def main(argv: list[str] | None = None) -> int:
    """Create the Qt application and show the main window."""
    argv = list(sys.argv if argv is None else argv)
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )

    app = QApplication(argv)
    app.setOrganizationName(SETTINGS_ORG)
    app.setApplicationName(SETTINGS_APP)

    from PySide6.QtCore import QSettings

    settings = QSettings(SETTINGS_ORG, SETTINGS_APP)
    fallback = settings.value(THEME_KEY, "dark")
    if fallback not in ("dark", "light"):
        fallback = "dark"
    theme = concrete_theme(load_theme_preference(default_settings_path()), fallback=fallback)
    app.setStyleSheet(build_stylesheet(theme))

    window = MainWindow(settings=settings)
    window.show()
    trace = trace_argument(argv)
    if trace is not None:
        try:
            window.load_file(trace)
        except Exception as exc:  # a bad file from the command line must not kill the app
            QMessageBox.warning(window, "PlumbDoctor", f"Could not open {trace}:\n{exc}")

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())