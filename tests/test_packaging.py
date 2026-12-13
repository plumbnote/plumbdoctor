"""Tests for the icon and the packaging scripts. PyInstaller is not run."""

import os
import re
import runpy
import struct
import tempfile
import unittest
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ICO = os.path.join(ROOT, "packaging", "plumbdoctor.ico")
SIZES = [16, 32, 48, 64, 128, 256]


def _read(name):
    with open(os.path.join(ROOT, "packaging", name), encoding="utf-8") as f:
        return f.read()


def _icon_images(path):
    """Return (size, width, height, raw scanlines) for each icon entry."""
    with open(path, "rb") as f:
        data = f.read()
    count = struct.unpack_from("<H", data, 4)[0]
    images = []
    for index in range(count):
        entry = struct.unpack_from("<BBBBHHII", data, 6 + 16 * index)
        edge, length, offset = entry[0] or 256, entry[6], entry[7]
        png = data[offset : offset + length]
        if len(png) != length or not png.startswith(b"\x89PNG\r\n\x1a\n"):
            raise AssertionError(f"icon entry {index} is not a complete PNG")
        width, height = struct.unpack_from(">II", png, 16)
        position, compressed = 8, b""
        while position < len(png):
            size, kind = struct.unpack_from(">I4s", png, position)
            if kind == b"IDAT":
                compressed += png[position + 8 : position + 8 + size]
            position += 12 + size
        images.append((edge, width, height, zlib.decompress(compressed)))
    return images


class IconTests(unittest.TestCase):
    def test_header(self):
        with open(ICO, "rb") as f:
            self.assertEqual(f.read(4), b"\x00\x00\x01\x00")

    def test_entries_are_square_pngs_of_each_size(self):
        images = _icon_images(ICO)
        self.assertEqual([image[0] for image in images], SIZES)
        for edge, width, height, raw in images:
            self.assertEqual((width, height), (edge, edge))
            self.assertEqual(len(raw), edge * (1 + edge * 4))

    def test_shows_the_logo_mark_on_a_transparent_surround(self):
        edge, _, _, raw = _icon_images(ICO)[-1]
        stride = 1 + edge * 4
        pixels = [
            raw[y * stride + 1 + x * 4 : y * stride + 5 + x * 4]
            for y in range(edge)
            for x in range(edge)
        ]
        self.assertEqual(pixels[0][3], 0, "top-left corner should be transparent")
        orange = sum(p[3] == 255 and p[0] > 220 and p[2] < 150 for p in pixels)
        self.assertGreater(orange, len(pixels) // 2)
        dark = sum(p[3] == 255 and max(p[:3]) < 60 for p in pixels)
        self.assertGreater(dark, 0, "the pulse line should stay opaque")

    def test_committed_icon_matches_the_generator(self):
        generator = runpy.run_path(os.path.join(ROOT, "packaging", "make_icon.py"))
        with tempfile.TemporaryDirectory() as tmp:
            target = os.path.join(tmp, "out.ico")
            generator["make_ico"](target=target)
            self.assertEqual(_icon_images(target), _icon_images(ICO))


class PackagingScriptTests(unittest.TestCase):
    def test_spec_sets_the_icon_on_both_executables(self):
        spec = _read("plumbdoctor.spec")
        self.assertIn("plumbdoctor.ico", spec)
        self.assertEqual(spec.count("icon=ICON"), 2)

    def test_spec_keeps_the_qt_modules_the_app_imports(self):
        spec = _read("plumbdoctor.spec")
        for module in ("QtCore", "QtGui", "QtWidgets"):
            self.assertIsNone(re.search(rf'"PySide6\.{module}"', spec), module)

    def test_build_script_keeps_the_smoke_test(self):
        script = _read("build.ps1")
        for text in (
            "make_icon.py",
            'diagnose "demo/fixture.json"',
            "$LASTEXITCODE -ne 1",
            "dist/plumbdoctor/plumbdoctor-gui.exe",
            '"keyring"',
        ):
            self.assertIn(text, script)

    def test_release_bundles_keyring_and_limits_write_access(self):
        self.assertIn('raise SystemExit("keyring is not installed', _read("plumbdoctor.spec")
                      .replace("'", '"'))
        with open(os.path.join(ROOT, ".github", "workflows", "release.yml"), encoding="utf-8") as f:
            workflow = f.read()
        self.assertIn('pip install -e ".[gui,dev,ai]"', workflow)
        self.assertEqual(workflow.count("contents: write"), 1)  # the publish job only
        self.assertIn("does not match version", workflow)


if __name__ == "__main__":
    unittest.main()
