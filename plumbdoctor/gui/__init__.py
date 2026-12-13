"""PlumbDoctor desktop GUI (PySide6-Essentials)."""

from __future__ import annotations


GUI_MISSING = (
    "The PlumbDoctor desktop app needs the gui extra. Install it with:\n"
    'pip install "plumbdoctor[gui] @ git+https://github.com/plumbnote/plumbdoctor"'
)


def main(argv: list[str] | None = None) -> int:
    """Entry point of plumbdoctor-gui. Exit codes follow the CLI's: 3 when
    PySide6 is missing or the app cannot start, 130 on Ctrl-C."""
    import os
    import sys
    import traceback

    args = sys.argv if argv is None else argv
    debug = "--debug" in args or os.environ.get("PLUMB_DEBUG", "") not in ("", "0")
    try:
        try:
            from plumbdoctor.gui.app import main as _main
        except ImportError as exc:
            if not (exc.name or "").startswith("PySide6"):
                raise
            _report(GUI_MISSING)  # a missing dependency: exit 3
            return 3
        return _main(argv)
    except KeyboardInterrupt:
        return 130
    except Exception as exc:
        if debug and sys.stderr is not None:
            traceback.print_exc()
        _report(f"PlumbDoctor could not start: {type(exc).__name__}: {exc}\n"
                "Run with --debug or PLUMB_DEBUG=1 for the traceback.")
        return 3


def _report(message: str) -> None:
    import sys

    if sys.stderr is not None:
        print(message, file=sys.stderr)
    elif sys.platform == "win32":  # pythonw: no console, so show a message box
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, message, "PlumbDoctor", 0x10)


__all__ = ["main"]
