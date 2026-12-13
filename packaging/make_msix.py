"""Wrap the PyInstaller folder (dist/plumbdoctor) into an unsigned MSIX for Microsoft Store submission.

Usage: python packaging/make_msix.py [--dist dist/plumbdoctor] [--out msix/plumbdoctor.msix]

The Store signs the package; an unsigned MSIX cannot be installed directly. The identity comes from
MSIX_IDENTITY_NAME, MSIX_PUBLISHER and MSIX_PUBLISHER_DISPLAY_NAME (Partner Center values); unset or
empty means the placeholders below. Build-time needs: Pillow (logos) and makeappx.exe (Windows SDK).
"""

import argparse
import glob
import os
import shutil
import subprocess
import sys
from xml.sax.saxutils import escape

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEMPLATE = os.path.join(ROOT, "packaging", "msix", "AppxManifest.xml")
ICON = os.path.join(ROOT, "packaging", "plumbdoctor.ico")
DEFAULTS = {
    "MSIX_IDENTITY_NAME": "Plumbnote.PlumbDoctor",
    "MSIX_PUBLISHER": "CN=Plumbnote",
    "MSIX_PUBLISHER_DISPLAY_NAME": "Plumbnote",
}
LOGOS = {"StoreLogo.png": 50, "Square44x44Logo.png": 44, "Square150x150Logo.png": 150}


def version():
    sys.path.insert(0, ROOT)
    from plumbdoctor import __version__

    return f"{__version__}.0"  # MSIX wants four parts; the Store requires the last to be 0


def manifest(env=os.environ):
    def value(key):
        return escape(env.get(key) or DEFAULTS[key], {'"': "&quot;"})

    with open(TEMPLATE, encoding="utf-8") as f:
        text = f.read()
    for placeholder, key in (("{{NAME}}", "MSIX_IDENTITY_NAME"), ("{{PUBLISHER}}", "MSIX_PUBLISHER"),
                             ("{{PUBLISHER_DISPLAY_NAME}}", "MSIX_PUBLISHER_DISPLAY_NAME")):
        text = text.replace(placeholder, value(key))
    return text.replace("{{VERSION}}", version())


def write_logos(folder):
    from PIL import Image

    os.makedirs(folder, exist_ok=True)
    with Image.open(ICON) as icon:
        largest = icon.ico.getimage(max(icon.ico.sizes())).convert("RGBA")
    for name, edge in LOGOS.items():
        largest.resize((edge, edge), Image.LANCZOS).save(os.path.join(folder, name))


def stage(dist, staging, env=os.environ):
    """Copy the app folder and add the manifest and logos: the layout makeappx packs."""
    if not os.path.isfile(os.path.join(dist, "plumbdoctor-gui.exe")):
        raise SystemExit(f"make_msix: {dist} has no plumbdoctor-gui.exe; run packaging/build.ps1 first")
    shutil.rmtree(staging, ignore_errors=True)
    shutil.copytree(dist, staging)
    with open(os.path.join(staging, "AppxManifest.xml"), "w", encoding="utf-8") as f:
        f.write(manifest(env))
    write_logos(os.path.join(staging, "Assets"))


def makeappx():
    sdk = glob.glob(r"C:\Program Files (x86)\Windows Kits\10\bin\10.*\x64\makeappx.exe")
    found = shutil.which("makeappx") or max(sdk, default=None)  # newest SDK
    if not found:
        raise SystemExit("make_msix: makeappx.exe not found; install the Windows SDK")
    return found


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dist", default=os.path.join(ROOT, "dist", "plumbdoctor"))
    parser.add_argument("--out", default=os.path.join(ROOT, "msix", "plumbdoctor.msix"))
    args = parser.parse_args(argv)
    staging = os.path.join(ROOT, "build", "msix")
    stage(args.dist, staging)
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    subprocess.run([makeappx(), "pack", "/o", "/d", staging, "/p", args.out], check=True)
    print(f"Built {args.out} (unsigned; submit it in Partner Center, see docs/MICROSOFT_STORE.md)")


if __name__ == "__main__":
    main()
