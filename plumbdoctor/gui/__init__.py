"""PlumbDoctor desktop GUI (PySide6-Essentials)."""

from __future__ import annotations


def main(argv: list[str] | None = None) -> int:
    """Lazy entry point to avoid eager submodule import warnings with python -m."""
    from plumbdoctor.gui.app import main as _main

    return _main(argv)


__all__ = ["main"]
