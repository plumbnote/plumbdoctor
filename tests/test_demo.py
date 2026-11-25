"""Tests that demo/run.py produces expected output and files are unchanged."""

import os
import subprocess
import sys
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEMO_DIR = os.path.join(REPO_ROOT, "demo")
RUN_PY = os.path.join(DEMO_DIR, "run.py")
FIXTURE_JSON = os.path.join(DEMO_DIR, "fixture.json")


class DemoTest(unittest.TestCase):
    def test_run_py_exit_0(self):
        result = subprocess.run(
            [sys.executable, RUN_PY],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0)

    def test_run_py_exact_stdout(self):
        result = subprocess.run(
            [sys.executable, RUN_PY],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
        )
        expected = (
            "Inspect Load record\n"
            "Inspect Sync customer\n"
            "Missing input: email\n"
            "Observed keys: contact_email\n"
            "Candidate mapping: contact_email -> email\n"
        )
        self.assertEqual(result.stdout, expected)

    def test_demo_files_exist(self):
        self.assertTrue(os.path.isfile(RUN_PY))
        self.assertTrue(os.path.isfile(FIXTURE_JSON))
        self.assertTrue(os.path.isfile(os.path.join(REPO_ROOT, "assets", "logo.png")))
        self.assertTrue(os.path.isfile(os.path.join(REPO_ROOT, "assets", "preview.gif")))


if __name__ == "__main__":
    unittest.main()
