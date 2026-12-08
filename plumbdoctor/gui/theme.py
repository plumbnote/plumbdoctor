"""Theme tokens and Qt style sheets for PlumbDoctor."""

SETTINGS_ORG = "Plumbnote"
SETTINGS_APP = "PlumbDoctor"
THEME_KEY = "theme"

ACCENT = "#79ccf3"

THEMES = {
    "dark": {
        "bg": "#1a1d23",
        "bg_elevated": "#23272f",
        "bg_sidebar": "#15181e",
        "fg": "#e8eaed",
        "fg_muted": "#9aa0a8",
        "border": "#333842",
        "accent": ACCENT,
        "accent_fg": "#0d1117",
        "broken_bg": "#5c1a1a",
        "broken_fg": "#ffb4b4",
        "broken_border": "#c62828",
        "pass_bg": "#1b3d2a",
        "pass_fg": "#7dcea0",
        "fail_bg": "#4a1515",
        "fail_fg": "#f28b82",
        "warn_fg": "#f6c177",
        "scroll": "#2a2f38",
    },
    "light": {
        "bg": "#f5f6f8",
        "bg_elevated": "#ffffff",
        "bg_sidebar": "#ebedf0",
        "fg": "#1a1d23",
        "fg_muted": "#5f6368",
        "border": "#d0d4d9",
        # #79ccf3 is 1.65:1 on this background; this one is about 5:1 (WCAG 1.4.11).
        "accent": "#0b6fa4",
        "accent_fg": "#ffffff",
        "broken_bg": "#ffebee",
        "broken_fg": "#b71c1c",
        "broken_border": "#e53935",
        "pass_bg": "#e8f5e9",
        "pass_fg": "#2e7d32",
        "fail_bg": "#ffebee",
        "fail_fg": "#c62828",
        "warn_fg": "#8a5a00",
        "scroll": "#e0e3e7",
    },
}


def system_theme() -> str:
    """Resolve the OS color scheme to dark or light. Defaults to dark."""
    try:
        from PySide6.QtGui import QGuiApplication, Qt

        app = QGuiApplication.instance()
        if app is not None:
            scheme = app.styleHints().colorScheme()
            if scheme == Qt.ColorScheme.Light:
                return "light"
            if scheme == Qt.ColorScheme.Dark:
                return "dark"
    except Exception:
        pass
    return "dark"


def concrete_theme(name: str | None, fallback: str = "dark") -> str:
    """Map a shared preference to a stylesheet name."""
    if name in ("dark", "light"):
        return name
    if name == "system":
        return system_theme()
    if fallback in ("dark", "light"):
        return fallback
    return "dark"


def build_stylesheet(theme_name: str = "dark") -> str:
    """Return a single QSS string for the given theme name."""
    name = theme_name if theme_name in THEMES else "dark"
    t = THEMES[name]

    return f"""
QWidget {{
    background-color: {t["bg"]};
    color: {t["fg"]};
    font-family: "Segoe UI", sans-serif;
    font-size: 13px;
}}

QMainWindow {{
    background-color: {t["bg"]};
}}

QFrame#sidebar {{
    background-color: {t["bg_sidebar"]};
    border-right: 1px solid {t["border"]};
}}

/* Without this the generic QWidget rule paints a page-coloured box behind "AI: off". */
QFrame#sidebar QLabel {{
    background-color: transparent;
}}

QPushButton {{
    background-color: {t["bg_elevated"]};
    color: {t["fg"]};
    border: 1px solid {t["border"]};
    border-radius: 6px;
    padding: 8px 14px;
}}

QPushButton:hover {{
    border-color: {t["accent"]};
}}

/* A visible focus ring for keyboard users. */
QPushButton:focus,
QComboBox:focus,
QLineEdit:focus,
QPlainTextEdit:focus,
QTableWidget:focus,
QCheckBox:focus,
QFrame#timeline-row:focus,
QFrame#broken-step:focus {{
    border: 2px solid {t["accent"]};
}}

QCheckBox::indicator {{
    width: 14px;
    height: 14px;
    border: 1px solid {t["fg_muted"]};
    border-radius: 3px;
    background-color: {t["bg_elevated"]};
}}

QCheckBox::indicator:checked {{
    background-color: {t["accent"]};
    border-color: {t["accent"]};
}}

QPushButton:checked,
QPushButton#nav-trace:checked,
QPushButton#nav-evidence:checked,
QPushButton#nav-repair:checked {{
    background-color: {t["accent"]};
    color: {t["accent_fg"]};
    border-color: {t["accent"]};
}}

QComboBox,
QLineEdit,
QPlainTextEdit,
QTextEdit {{
    background-color: {t["bg_elevated"]};
    color: {t["fg"]};
    border: 1px solid {t["border"]};
    border-radius: 4px;
    padding: 4px 8px;
}}

QScrollArea {{
    border: 1px solid {t["border"]};
    background-color: {t["bg_elevated"]};
}}

QScrollBar:vertical {{
    background: {t["scroll"]};
    width: 10px;
    margin: 0;
}}

QScrollBar::handle:vertical {{
    background: {t["border"]};
    border-radius: 4px;
    min-height: 24px;
}}

QCheckBox {{
    spacing: 8px;
}}

QLabel#section-title {{
    color: {t["fg_muted"]};
    font-weight: 600;
    font-size: 11px;
    text-transform: uppercase;
}}

QWidget#broken-step,
QFrame#broken-step {{
    background-color: {t["broken_bg"]};
    color: {t["broken_fg"]};
    border: 1px solid {t["broken_border"]};
    border-radius: 6px;
    padding: 8px;
}}

QWidget#broken-step QLabel,
QFrame#broken-step QLabel {{
    background: transparent;
    color: {t["broken_fg"]};
    border: none;
    padding: 0;
    font-weight: 600;
}}

QLabel#repair-badge {{
    font-weight: 700;
    padding: 6px 12px;
    border-radius: 6px;
    border: 1px solid {t["border"]};
}}

QLabel#repair-badge[status="pass"] {{
    background-color: {t["pass_bg"]};
    color: {t["pass_fg"]};
    border-color: {t["pass_fg"]};
}}

QLabel#repair-badge[status="fail"] {{
    background-color: {t["fail_bg"]};
    color: {t["fail_fg"]};
    border-color: {t["fail_fg"]};
}}

QWidget#timeline-row,
QFrame#timeline-row {{
    border-bottom: 1px solid {t["border"]};
    padding: 6px 8px;
}}

QWidget#timeline-row QLabel#step-name,
QFrame#timeline-row QLabel#step-name {{
    font-weight: 600;
}}

QLabel#step-number,
QLabel#step-status,
QLabel#step-duration,
QLabel#repair-notes {{
    color: {t["fg_muted"]};
}}

QLabel#step-status[status="ok"],
QLabel#finding-confirmed {{
    color: {t["pass_fg"]};
}}

QLabel#step-status[status="failed"] {{
    color: {t["fail_fg"]};
    font-weight: 700;
}}

QLabel#finding-inferred {{
    color: {t["warn_fg"]};
}}

QLabel#inspector-step-name {{
    font-weight: 700;
    font-size: 14px;
}}

QTableWidget {{
    background-color: {t["bg_elevated"]};
    color: {t["fg"]};
    gridline-color: {t["border"]};
    border: 1px solid {t["border"]};
    border-radius: 4px;
    selection-background-color: {t["accent"]};
    selection-color: {t["accent_fg"]};
}}

QHeaderView::section {{
    background-color: {t["bg_sidebar"]};
    color: {t["fg_muted"]};
    border: 1px solid {t["border"]};
    padding: 6px 8px;
    font-weight: 600;
}}
""".strip()