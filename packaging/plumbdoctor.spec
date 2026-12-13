# PyInstaller spec: one-folder build with a windowed GUI and a console CLI.
# Run through packaging/build.ps1. Output lands in dist/plumbdoctor/.
import os
import sys
from importlib.util import find_spec

from PyInstaller.utils.hooks import collect_data_files, collect_submodules, copy_metadata

ROOT = os.path.dirname(SPECPATH)
sys.path.insert(0, ROOT)
ICON = os.path.join(ROOT, "packaging", "plumbdoctor.ico")

# Without this check PyInstaller only warns, and builds a GUI exe that cannot start.
if not os.path.isfile(os.path.join(ROOT, "plumbdoctor", "gui", "app.py")):
    raise SystemExit("plumbdoctor/gui/app.py is missing: add the desktop UI before building.")

hidden = collect_submodules("plumbdoctor")
datas = [
    (os.path.join(ROOT, "assets", "logo.png"), "assets"),
    # `plumbdoctor demo` and the app's "Open example" read these next to the package.
    (os.path.join(ROOT, "plumbdoctor", "examples"), os.path.join("plumbdoctor", "examples")),
    (os.path.join(ROOT, "plumbdoctor", "skill"), os.path.join("plumbdoctor", "skill")),
    # The MCP server serves the trace JSON Schema from here.
    (os.path.join(ROOT, "plumbdoctor", "reference"), os.path.join("plumbdoctor", "reference")),
]

# The release app must read keys from the OS keyring (the README's documented
# key store), so a build without keyring is refused instead of shipped.
if find_spec("keyring") is None:
    raise SystemExit('keyring is not installed: pip install -e ".[gui,dev,ai]" before building.')
hidden += collect_submodules("keyring.backends")

# The shared design system: its Inter and JetBrains Mono fonts, Lucide icons and their licences.
hidden += collect_submodules("plumbnote_common")
datas += collect_data_files("plumbnote_common")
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
    "PyQt5",
    "PyQt6",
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


gui = analyse(launcher("gui", "plumbdoctor.gui"))
cli = analyse(launcher("cli", "plumbdoctor.cli"))

gui_exe = EXE(
    PYZ(gui.pure),
    gui.scripts,
    [],
    exclude_binaries=True,
    name="plumbdoctor-gui",
    console=False,
    upx=False,
    icon=ICON,
)
cli_exe = EXE(
    PYZ(cli.pure),
    cli.scripts,
    [],
    exclude_binaries=True,
    name="plumbdoctor",
    console=True,
    upx=False,
    icon=ICON,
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
