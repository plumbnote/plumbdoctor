"""Save screenshots of every PlumbDoctor page, in both themes, for docs/design/.

    python scripts/capture_screens.py <out_dir>

Uses the real platform plugin so the fonts are the ones a user sees. Settings go to a temporary
folder and the update check is off, so nothing real is read, written or sent.
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["PLUMBDOCTOR_NO_UPDATE_CHECK"] = "1"

from PySide6.QtCore import QSettings  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

SIZES = ((1280, 800), (900, 600))
PAGES = ("trace", "evidence", "repair")


def main(out: Path) -> None:
    from plumbdoctor.gui import app as appmod  # noqa: F401  (sets up the same imports as the app)
    from plumbdoctor.gui.main_window import MainWindow
    from plumbdoctor.gui.theme import THEME_KEY

    out.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="pdshots-"))
    qt = QApplication.instance() or QApplication(sys.argv[:1])
    for theme in ("dark", "light"):
        settings = QSettings(str(tmp / f"{theme}.ini"), QSettings.Format.IniFormat)
        settings.setValue(THEME_KEY, theme)
        window = MainWindow(settings=settings, settings_path=tmp / "home" / "settings.json")
        window.resize(*SIZES[0])
        window.show()
        qt.processEvents()
        window.grab().save(str(out / f"empty-trace-{theme}-1280x800.png"))
        window.load_example()
        window.repair_page.apply_selected_mapping()
        window.repair_page.replay()
        for width, height in SIZES:
            window.resize(width, height)
            for index, page in enumerate(PAGES):
                window.show_page(index)
                qt.processEvents()
                window.grab().save(str(out / f"{page}-{theme}-{width}x{height}.png"))
        window.resize(*SIZES[0])
        window.show_page(0)
        guide = window.open_guide("start")
        qt.processEvents()
        guide.grab().save(str(out / f"guide-{theme}.png"))
        window.grab().save(str(out / f"guide-highlight-{theme}-1280x800.png"))
        guide.close()
        palette = window.create_command_palette()
        palette.show()
        palette.search_edit.setText("export")
        qt.processEvents()
        palette.grab().save(str(out / f"palette-{theme}.png"))
        palette.close()
        bad = tmp / "broken.json"
        bad.write_text('{"steps": 5', encoding="utf-8")
        window.trace_page.open_path(str(bad))  # inline error banner; the open trace stays
        qt.processEvents()
        window.grab().save(str(out / f"error-trace-{theme}-1280x800.png"))
        window.close()
        window.deleteLater()
        qt.processEvents()


if __name__ == "__main__":
    main(Path(sys.argv[1]))
