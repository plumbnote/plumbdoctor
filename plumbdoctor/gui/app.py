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


def unusable_arguments(argv: list[str]) -> list[str]:
    """Arguments that look like a trace path but cannot be opened, with the reason."""
    problems = []
    for arg in argv[1:]:
        if arg.startswith("-") or arg == trace_argument(argv):
            continue
        if not Path(arg).exists():
            problems.append(f"{arg}: file not found")
        elif not arg.lower().endswith((".json", ".jsonl")):
            problems.append(f"{arg}: not a .json or .jsonl file")
        elif not Path(arg).is_file():
            problems.append(f"{arg}: not a file")
    return problems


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
    # app.arguments(): Qt has already removed its own options such as -platform.
    arguments = app.arguments()
    problems = unusable_arguments(arguments)
    if problems:
        QMessageBox.warning(window, "PlumbDoctor", "Could not open:\n" + "\n".join(problems))
    trace = trace_argument(arguments)
    if trace is not None:
        try:
            window.load_file(trace)
        except Exception as exc:  # a bad file from the command line must not kill the app
            QMessageBox.warning(window, "PlumbDoctor", f"Could not open {trace}:\n{exc}")

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())