"""PlumbDoctor desktop GUI (PySide6-Essentials)."""

from __future__ import annotations


GUI_MISSING = (
    "The PlumbDoctor desktop app needs the gui extra. Install it with:\n"
    'pip install "plumbdoctor[gui] @ git+https://github.com/plumbnote/plumbdoctor"'
)


def main(argv: list[str] | None = None) -> int:
    """Entry point of plumbdoctor-gui. Without PySide6 it explains what to install."""
    try:
        from plumbdoctor.gui.app import main as _main
    except ImportError as exc:
        if not (exc.name or "").startswith("PySide6"):
            raise
        _report_missing_gui()
        return 2
    return _main(argv)


def _report_missing_gui() -> None:
    import sys

    if sys.stderr is not None:
        print(GUI_MISSING, file=sys.stderr)
    elif sys.platform == "win32":  # pythonw: no console, so show a message box
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, GUI_MISSING, "PlumbDoctor", 0x10)


__all__ = ["main"]
