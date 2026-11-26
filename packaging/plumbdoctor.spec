# PyInstaller spec: one-folder build with a windowed GUI and a console CLI.
# Run through packaging/build.ps1. Output lands in dist/plumbdoctor.
import os
import sys
from importlib.util import find_spec

from PyInstaller.utils.hooks import collect_submodules, copy_metadata

ROOT = os.path.dirname(SPECPATH)
sys.path.insert(0, ROOT)

# Without this check PyInstaller only warns, and builds a GUI exe that cannot start.
if not os.path.isfile(os.path.join(ROOT, "plumbdoctor", "gui", "app.py")):
    raise SystemExit("plumbdoctor/gui/app.py is missing: add the desktop UI before building.")

hidden = collect_submodules("plumbdoctor")
datas = [(os.path.join(ROOT, "assets", "logo.png"), "assets")]

# keyring is optional. When present, ship its backends so the AI hook can read keys.
if find_spec("keyring") is not None:
    hidden += collect_submodules("keyring.backends")
    datas += copy_metadata("keyring")

# Essentials only: keep Addons modules out even if they are installed locally.
EXCLUDES = [
    "PySide6.Qt3DCore",
    "PySide6.QtCharts",
    "PySide6.QtDataVisualization",
    "PySide6.QtGraphs",
    "PySide6.QtMultimedia",
    "PySide6.QtPdf",
    "PySide6.QtWebChannel",
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineQuick",
    "PySide6.QtWebEngineWidgets",
    "PySide6.QtWebSockets",
    "PySide6.Qt3DCore",
    "PySide6.QtCharts",
    "PySide6.QtDataVisualization",
    "PySide6.QtGraphs",
    "PySide6.QtMultimedia",
    "PySide6.QtPdf",
    "PySide6.QtWebChannel",
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineQuick",
    "PySide6.QtWebEngineWidgets",
    "PySide6.QtSvg",
    "PySide6.QtNetwork",
    "PySide6.QtPositioning",
    "PySide6.QtPrintSupport",
    "PySide6.QtSql",
    "PySide6.QtTest",
    "PySide6.QtWidgets",
    "PySide6.QtCore",
    "PySide6.QtGui",
    "pytest",
    "tkinter",
]


def launcher(name, module):
    """Write a tiny entry script, because package modules use package imports."""
    os.makedirs(workpath, exist_ok=True)
    path = os.path.join(workpath, name + "_entry.py")
    with open(path, "w", encoding="utf-8") as f:
        f.write(f"import sys\nfrom {module} import main\n\nsys.exit(main())\n")
    return path


def analyse(script):
    return Analysis(
        [script],
        pathex=[ROOT],
        datas=datas,
        hiddenimports=hidden,
        excludes=EXCLUDES,
    )


gui = analyse(launcher("gui", "plumbdoctor.gui.app"))
cli = analyse(launcher("cli", "plumbdoctor.cli"))

gui_exe = EXE(
    PYZ(gui.pure),
    gui.scripts,
    [],
    exclude_binaries=True,
    name="plumbdoctor-gui",
    console=False,
    upx=False,
    icon=os.path.join(ROOT, "packaging", "plumbdoctor.ico"),
)

cli_exe = EXE(
    PYZ(cli.pure),
    cli.scripts,
    [],
    exclude_binaries=True,
    name="plumbdoctor",
    console=True,
    upx=False,
    icon=os.path.join(ROOT, "packaging", "plumbdoctor.ico"),
)

COLLECT(
    gui_exe,
    gui.binaries,
    gui.datas,
    cli_exe,
    cli.binaries,
    cli.datas,
    name="plumbdoctor",
    upx=False,
)