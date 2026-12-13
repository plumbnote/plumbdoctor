"""demo/run.py runs the real engine; the fixture diagnoses as broken."""

import os
import subprocess
import sys
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUN_PY = os.path.join(REPO_ROOT, "demo", "run.py")
FIXTURE_JSON = os.path.join(REPO_ROOT, "demo", "fixture.json")


class DemoTest(unittest.TestCase):
    def test_run_py_runs_the_real_demo(self):
        result = subprocess.run([sys.executable, RUN_PY], cwd=REPO_ROOT,
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        for expected in ("Recognized as: n8n execution", "[CONFIRMED]",
                         "Repair verified (simulated)", "Regression 1 passed"):
            self.assertIn(expected, result.stdout)

    def test_fixture_is_broken(self):
        result = subprocess.run([sys.executable, "-m", "plumbdoctor", "diagnose", FIXTURE_JSON],
                                cwd=REPO_ROOT, capture_output=True, text=True)
        self.assertEqual(result.returncode, 1)
        self.assertIn("Missing input: email", result.stdout)

    def test_demo_files_exist(self):
        for path in (RUN_PY, FIXTURE_JSON, os.path.join(REPO_ROOT, "assets", "logo.png"),
                     os.path.join(REPO_ROOT, "assets", "preview.gif")):
            self.assertTrue(os.path.isfile(path), path)


if __name__ == "__main__":
    unittest.main()
