"""Render README screenshots of the PlumbDoctor desktop app from the bundled n8n example.

    python scripts/capture_screenshots.py [--out docs/screenshots] [--theme dark|light]

Runs fully offscreen in a temporary directory: it never reads your real
~/.plumbnote files or QSettings.
"""

from __future__ import annotations

import argparse
import os
import shutil
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":  # the offscreen platform ships no fonts on Windows
    os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"))
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QSettings  # noqa: E402
from PySide6.QtGui import QFont, QFontDatabase  # noqa: E402
from PySide6.QtWidgets import QApplication, QPushButton  # noqa: E402

from plumbdoctor.gui.main_window import MainWindow  # noqa: E402
from plumbdoctor.gui.theme import THEME_KEY, build_stylesheet  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=ROOT / "docs" / "screenshots")
    parser.add_argument("--theme", choices=["dark", "light"], default="dark")
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)

    work = Path(tempfile.mkdtemp(prefix="plumbdoctor-shots-"))
    os.chdir(work)  # relative paths keep the machine's username out of the images
    for example in (ROOT / "plumbdoctor" / "examples").glob("n8n-*.json"):
        shutil.copy(example, example.name)

    app = QApplication.instance() or QApplication(["plumbdoctor-screenshots"])
    families = set(QFontDatabase.families())
    for family in ("Segoe UI", "Inter", "DejaVu Sans", "Helvetica Neue", "Arial"):
        if family in families:
            app.setFont(QFont(family, 10))
            break
    app.setStyleSheet(build_stylesheet(args.theme))

    settings = QSettings(str(work / "ui.ini"), QSettings.Format.IniFormat)
    settings.setValue(THEME_KEY, args.theme)
    win = MainWindow(settings=settings, providers_path=work / "providers.json", settings_path=work / "settings.json")
    win.resize(1280, 800)
    win.show()
    app.processEvents()

    def shot(name: str, widget=None) -> None:
        app.processEvents()
        (widget or win).grab().save(str(out / f"{name}.png"))
        print(f"wrote {out / name}.png")

    shot("empty")

    win.evidence_page.load_baseline("n8n-crm-sync-ok.json")
    win.load_file("n8n-crm-sync-failed.json")
    shot("trace")

    win.show_page(1)
    shot("evidence")

    win.show_page(2)
    win.repair_page.findChild(QPushButton, "apply-mapping").click()
    win.repair_page.load_regressions_file("n8n-crm-sync-regressions.json")
    win.repair_page.findChild(QPushButton, "replay").click()
    shot("repair")

    win.show_page(0)
    palette = win.create_command_palette()
    palette.show()
    shot("command-palette", palette)
    palette.close()

    win.close()
    app.processEvents()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
