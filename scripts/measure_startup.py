"""Measure PlumbDoctor's time to first painted window from source. See docs/PERFORMANCE_AUDIT.md.

    python scripts/measure_startup.py <repo_root> <runs> [--json]

Each run starts a fresh python process that runs ``plumbdoctor.gui.app.main`` with the real
platform plugin (not offscreen), records when ``MainWindow.show()`` has painted its first frame,
then quits. Settings go to a temporary INI file and a temporary PLUMBNOTE_HOME, and the update
check is off, so nothing real is read, written or sent. Run 1 follows deleted ``__pycache__``
folders and is reported apart; the medians are of the warm runs.
"""

from __future__ import annotations

import json
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

CHILD = r'''
import json, os, sys, time
t_enter = time.time()
sys.path.insert(0, sys.argv[1])
from PySide6.QtCore import QSettings
QSettings.setDefaultFormat(QSettings.Format.IniFormat)
QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, os.environ["PROBE_INI"])
import plumbdoctor.gui.app as appmod
t_import = time.time()
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
marks = {}
original_show = appmod.MainWindow.show
def show(self):
    marks.setdefault("built", time.time())
    original_show(self)
    if "painted" not in marks:
        QApplication.processEvents()
        marks["painted"] = time.time()
        print(json.dumps({"enter": t_enter, "imported": t_import, **marks}), flush=True)
        QTimer.singleShot(0, QApplication.instance().quit)
appmod.MainWindow.show = show
sys.exit(appmod.main(["probe"]))
'''


def measure(root: Path, runs: int) -> list[dict]:
    tmp = Path(tempfile.mkdtemp(prefix="pdprobe-"))
    env = dict(os.environ, PLUMBNOTE_HOME=str(tmp / "home"), PROBE_INI=str(tmp / "ini"),
               PLUMBDOCTOR_NO_UPDATE_CHECK="1")
    env.pop("QT_QPA_PLATFORM", None)
    script = tmp / "child.py"
    script.write_text(CHILD, encoding="utf-8")
    for cache in (root / "plumbdoctor").rglob("__pycache__"):
        shutil.rmtree(cache, ignore_errors=True)
    rows = []
    try:
        for _ in range(runs):
            spawned = time.time()
            done = subprocess.run([sys.executable, str(script), str(root)], env=env,
                                  capture_output=True, text=True, timeout=120)
            lines = [line for line in done.stdout.splitlines() if line.startswith("{")]
            if not lines:
                raise SystemExit("child failed:\n" + done.stderr[-2000:])
            m = json.loads(lines[-1])
            rows.append({
                "interpreter_ms": (m["enter"] - spawned) * 1000,
                "imports_ms": (m["imported"] - m["enter"]) * 1000,
                "build_ms": (m["built"] - m["imported"]) * 1000,
                "first_paint_ms": (m["painted"] - spawned) * 1000,
            })
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return rows


def summarise(rows: list[dict]) -> dict:
    warm = rows[1:] or rows
    return {
        "runs": len(rows),
        "first_run": {k: round(v) for k, v in rows[0].items()},
        "warm_median": {k: round(statistics.median(r[k] for r in warm)) for k in rows[0]},
        "warm_min": {k: round(min(r[k] for r in warm)) for k in rows[0]},
    }


if __name__ == "__main__":
    print(json.dumps(summarise(measure(Path(sys.argv[1]).resolve(), int(sys.argv[2]))), indent=1))
