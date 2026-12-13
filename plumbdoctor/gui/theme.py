"""PlumbDoctor's theme: the shared Plumbnote design system with PlumbDoctor's accent.

Tokens, the stylesheet, fonts and icons come from ``plumbnote_common`` so every Plumb app looks
the same. This module binds them to PlumbDoctor (its emerald accent) and adds the few rules for
widgets only PlumbDoctor has: the execution timeline and the findings list.
"""

from __future__ import annotations

from plumbnote_common import design
from plumbnote_common import qt as pn
from plumbnote_common.design import Palette
from PySide6.QtWidgets import QAbstractButton, QWidget

SETTINGS_ORG = "Plumbnote"
SETTINGS_APP = "PlumbDoctor"
THEME_KEY = "theme"
APP_ID = "plumbdoctor"
THEMES = ("dark", "light", "system")

# Emerald, the colour of PlumbDoctor's tile in PlumbCenter. The founder can change it here.
# plumbnote-common still lists PlumbDoctor with the brand sky, so it is passed as an override.
ACCENTS = {"dark": "#34d399", "light": "#047857"}
ACCENT = ACCENTS["dark"]


def normalize_theme(name) -> str:
    """A stored preference: "dark", "light" or "system"; anything else is "dark"."""
    value = str(name or "").strip().lower()
    return value if value in THEMES else "dark"


def system_theme() -> str:
    """The OS colour scheme as "dark" or "light"; dark when the OS does not say."""
    return pn.resolve_theme("system")


def concrete_theme(name: str | None, fallback: str = "dark") -> str:
    """Map a preference ("dark", "light" or "system") to the theme to draw."""
    if name in ("dark", "light", "system"):
        return pn.resolve_theme(name)
    return fallback if fallback in ("dark", "light") else "dark"


def get_tokens(theme_name: str = "dark") -> Palette:
    """The palette for a theme preference ("system" follows the OS)."""
    resolved = concrete_theme(normalize_theme(theme_name))
    return design.palette(resolved, APP_ID, accent=ACCENTS[resolved])


def _app_rules(t: Palette) -> str:
    """Rules for PlumbDoctor's own widgets, from the same tokens."""
    r = design.RADIUS
    return f"""
QPushButton[navItem="true"]:checked {{ background-color: {t.accent_soft}; color: {t.text_primary}; }}
/* The shared sheet's primary rule outranks :focus, so a focused primary button shows no ring. */
QPushButton:focus {{ border-color: {t.accent}; }}
QPushButton[variant="primary"]:focus {{ border: 1px solid {t.text_primary}; }}
QFrame#timeline-row, QFrame#broken-step {{
    background-color: transparent; border: 1px solid transparent; border-radius: {r["md"]}px;
}}
QFrame#timeline-row:hover {{ background-color: {t.bg_surface_hover}; }}
QFrame#timeline-row[selected="true"] {{ background-color: {t.accent_soft}; }}
QFrame#broken-step {{ background-color: {t.danger_soft}; border-color: {t.danger}; }}
QFrame#timeline-row:focus, QFrame#broken-step:focus {{ border-color: {t.accent}; }}
QLabel#step-number, QLabel#step-duration {{ color: {t.text_muted}; font-size: {design.TYPE["small"]}px; }}
QLabel#step-name {{ font-weight: 600; }}
QLabel#missing-field {{ color: {t.danger}; font-size: {design.TYPE["small"]}px; }}
QLabel#inspector-step-name {{ font-size: {design.TYPE["subhead"]}px; font-weight: 600; }}
QLabel#finding-confirmed, QLabel#finding-inferred {{
    color: {t.text_primary}; border-radius: {r["md"]}px; padding: 6px 10px;
}}
QLabel#finding-confirmed {{ background-color: {t.success_soft}; }}
QLabel#finding-inferred {{ background-color: {t.warning_soft}; }}
QLabel#finding-none {{ color: {t.text_secondary}; }}
QLabel#inspector-heading {{ font-weight: 600; padding-top: 4px; }}
QLabel#guide-title {{ font-size: {design.TYPE["subhead"]}px; font-weight: 600; }}
QPlainTextEdit[mono="true"] {{
    font-family: "{design.FONT_MONO}"; font-size: {design.TYPE["small"]}px; background-color: {t.bg_code};
}}
"""


def build_stylesheet(theme_name: str = "dark") -> str:
    """The application QSS for a theme preference: the shared sheet plus PlumbDoctor's rules."""
    t = get_tokens(theme_name)
    return pn.build_stylesheet(t) + _app_rules(t)


def apply(app, theme_name: str) -> Palette:
    """Load the bundled fonts once and style the whole application; returns the palette used."""
    pn.load_fonts()
    t = get_tokens(theme_name)
    sheet = build_stylesheet(theme_name)
    if app.styleSheet() != sheet:  # re-setting the same sheet re-polishes every widget for nothing
        # shortcut: _qpalette is private to plumbnote-common; apply_theme() takes no accent override yet.
        app.setPalette(pn._qpalette(t))
        app.setStyleSheet(sheet)
    return t


def set_icon(button: QAbstractButton, name: str, color: str) -> None:
    """Give a button a bundled Lucide icon; ``retint`` recolours it when the theme changes."""
    button.setProperty("pnIcon", name)
    button.setIcon(pn.icon(name, color))


def retint(root: QWidget, t: Palette) -> None:
    """Recolour every icon set with ``set_icon`` under ``root``, and the shared components."""
    from plumbnote_common.qt.widgets import EmptyState, Spinner

    for button in root.findChildren(QAbstractButton):
        name = button.property("pnIcon")
        if name:
            active = button.property("navItem") and button.isChecked()
            primary = button.property("variant") == "primary"
            color = t.text_on_accent if primary else t.accent if active else t.text_muted
            button.setIcon(pn.icon(name, color))
    for widget in root.findChildren(EmptyState) + root.findChildren(Spinner):
        widget.set_icon_color(t.text_muted)


def restyle(widget: QWidget) -> None:
    """Re-apply the stylesheet after a dynamic property changed."""
    style = widget.style()
    style.unpolish(widget)
    style.polish(widget)
