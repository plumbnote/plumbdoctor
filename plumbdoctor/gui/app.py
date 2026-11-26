"""GUI application entry point."""

from __future__ import annotations

import sys

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from plumbdoctor.gui.main_window import MainWindow
from plumbdoctor.gui.theme import (
    SETTINGS_APP,
    SETTINGS_ORG,
    THEME_KEY,
    build_stylesheet,
    concrete_theme,
)
from plumbdoctor.providers import default_settings_path, load_theme_preference


def _parse_args(argv: list[str] | None) -> list[str]:
    if argv is None:
        return list(sys.argv)
    return list(argv)


def main(argv: list[str] | None = None) -> int:
    """Create the Qt application and show the main window."""
    _parse_args(argv)

    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )

    app = QApplication(sys.argv if argv is None else argv)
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

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())