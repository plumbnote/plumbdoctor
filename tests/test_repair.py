"""Tests for repair/verify."""

import json
import os
import subprocess
import sys
import tempfile
import unittest

from plumbdoctor.diagnose import diagnose
from plumbdoctor.repair import (
    apply_mapping,
    verify,
    format_verify,
)

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class RepairTests(unittest.TestCase):
    def test_apply_mapping_copies_field(self):
        envelope = {
            "steps": [
                {"name": "Load record", "required": ["id"], "inputs": {"id": 317}, "aliases": {}},
                {"name": "Sync customer", "required": ["email"], "inputs": {"contact_email": "customer@example.test"}, "aliases": {"email": "contact_email"}},
            ]
        }
        mappings = [("contact_email", "email")]
        result = apply_mapping(envelope, mappings)
        self.assertEqual(result["steps"][1]["inputs"]["email"], "customer@example.test")
        self.assertIn("contact_email", result["steps"][1]["inputs"])
        self.assertEqual(result["steps"][1]["inputs"]["contact_email"], "customer@example.test")
        self.assertNotIn("email", envelope["steps"][1]["inputs"])

    def test_apply_mapping_does_not_overwrite_existing_target(self):
        envelope = {
            "steps": [
                {"name": "s", "required": ["email"], "inputs": {"email": "good", "contact_email": "bad"}, "aliases": {}},
            ]
        }
        mappings = [("contact_email", "email")]
        result = apply_mapping(envelope, mappings)
        self.assertEqual(result["steps"][0]["inputs"]["email"], "good")
        self.assertEqual(result["steps"][0]["inputs"]["contact_email"], "bad")

    def test_apply_mapping_no_source_key(self):
        envelope = {
            "steps": [
                {"name": "s", "required": ["email"], "inputs": {"id": 1}, "aliases": {}},
            ]
        }
        mappings = [("nonexistent", "target")]
        result = apply_mapping(envelope, mappings)
        self.assertEqual(result["steps"][0]["inputs"], {"id": 1})


class VerifyTests(unittest.TestCase):
    def test_verify_basic(self):
        failed = {
            "steps": [
                {"name": "Load record", "required": ["id"], "inputs": {"id": 317}, "aliases": {}},
                {"name": "Sync customer", "required": ["email"], "inputs": {"contact_email": "customer@example.test"}, "aliases": {"email": "contact_email"}},
            ]
        }
        mappings = [("contact_email", "email")]
        result = verify(failed, mappings, [])
        self.assertTrue(result["passed"])
        self.assertTrue(result["diagnosis"]["ok"])
        self.assertEqual(result["regressions"], [])

    def test_verify_fails_with_no_map(self):
        failed = {
            "steps": [
                {"name": "Load record", "required": ["id"], "inputs": {"id": 317}, "aliases": {}},
                {"name": "Sync customer", "required": ["email"], "inputs": {"contact_email": "customer@example.test"}, "aliases": {"email": "contact_email"}},
            ]
        }
        result = verify(failed, [], [])
        self.assertFalse(result["passed"])

    def test_verify_healthy_regression_stays_ok(self):
        failed = {
            "steps": [
                {"name": "Load record", "required": ["id"], "inputs": {"id": 317}, "aliases": {}},
                {"name": "Sync customer", "required": ["email"], "inputs": {"contact_email": "customer@example.test"}, "aliases": {"email": "contact_email"}},
            ]
        }
        regressions = [
            {"steps": [{"name": "r1", "required": ["email"], "inputs": {"email": "x"}, "aliases": {}}]},
        ]
        result = verify(failed, [("contact_email", "email")], regressions)
        self.assertTrue(result["passed"])
        self.assertTrue(result["regressions"][0]["ok"])

    def test_verify_broken_regression_before_mapping_rejects(self):
        failed = {
            "steps": [
                {"name": "Load record", "required": ["id"], "inputs": {"id": 317}, "aliases": {}},
                {"name": "Sync customer", "required": ["email"], "inputs": {"contact_email": "customer@example.test"}, "aliases": {"email": "contact_email"}},
            ]
        }
        regressions = [
            {"steps": [{"name": "r1", "required": ["email"], "inputs": {}, "aliases": {}}]},
        ]
        result = verify(failed, [("contact_email", "email")], regressions)
        self.assertFalse(result["passed"])
        self.assertFalse(result["regressions"][0]["before_ok"])
        output = format_verify(result)
        self.assertIn("Repair rejected", output)
        self.assertIn("Regression 0 failed", output)

    def test_verify_format_pass(self):
        failed = {
            "steps": [
                {"name": "Load record", "required": ["id"], "inputs": {"id": 317}, "aliases": {}},
                {"name": "Sync customer", "required": ["email"], "inputs": {"contact_email": "customer@example.test"}, "aliases": {"email": "contact_email"}},
            ]
        }
        result = verify(failed, [("contact_email", "email")], [])
        output = format_verify(result)
        self.assertIn("Repair verified", output)

    def test_verify_format_fail(self):
        failed = {
            "steps": [
                {"name": "Load record", "required": ["id"], "inputs": {"id": 317}, "aliases": {}},
                {"name": "Sync customer", "required": ["email"], "inputs": {"contact_email": "customer@example.test"}, "aliases": {"email": "contact_email"}},
            ]
        }
        result = verify(failed, [], [])
        output = format_verify(result)
        self.assertIn("Repair rejected", output)

    def test_verify_missing_email_map_rejects(self):
        failed = {
            "steps": [
                {"name": "Load record", "required": ["id"], "inputs": {"id": 317}, "aliases": {}},
                {"name": "Sync customer", "required": ["email"], "inputs": {"contact_email": "customer@example.test"}, "aliases": {"email": "contact_email"}},
            ]
        }
        result = verify(failed, [("missing", "email")], [])
        self.assertFalse(result["passed"])

    def test_verify_with_mixed_regressions(self):
        failed = {
            "steps": [
                {"name": "Load record", "required": ["id"], "inputs": {"id": 317}, "aliases": {}},
                {"name": "Sync customer", "required": ["email"], "inputs": {"contact_email": "customer@example.test"}, "aliases": {"email": "contact_email"}},
            ]
        }
        healthy = {
            "steps": [{"name": "r1", "required": ["email"], "inputs": {"email": "x"}, "aliases": {}}],
        }
        broken = {
            "steps": [{"name": "r2", "required": ["email"], "inputs": {}, "aliases": {}}],
        }
        result = verify(failed, [("contact_email", "email")], [healthy, broken])
        self.assertFalse(result["passed"])
        self.assertIn("Regression 1 failed", format_verify(result))

    def test_load_regressions_demo_fixture(self):
        from plumbdoctor.repair import load_regressions

        regressions = load_regressions(os.path.join(REPO_ROOT, "demo", "fixture.json"))
        self.assertIsInstance(regressions, list)
        self.assertEqual(len(regressions), 1)
        self.assertEqual(len(regressions[0]["steps"]), 2)
        self.assertEqual(regressions[0]["steps"][0]["name"], "Load record")

    def test_cli_verify_regression_healthy_exits_0(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            import json
            json.dump({
                "steps": [
                    {"name": "r1", "required": ["email"], "inputs": {"email": "x"}, "aliases": {}},
                ]
            }, f)
            path = f.name
        try:
            result = subprocess.run(
                [sys.executable, "-m", "plumbdoctor", "verify", "demo/fixture.json", "--map", "contact_email=email", "--regression", path],
                cwd=REPO_ROOT,
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 0)
        finally:
            os.unlink(path)

    def test_cli_verify_regression_broken_exits_1(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            import json
            json.dump({
                "steps": [
                    {"name": "r1", "required": ["email"], "inputs": {}, "aliases": {}},
                ]
            }, f)
            path = f.name
        try:
            result = subprocess.run(
                [sys.executable, "-m", "plumbdoctor", "verify", "demo/fixture.json", "--map", "contact_email=email", "--regression", path],
                cwd=REPO_ROOT,
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 1)
            self.assertIn("Regression 0 failed", result.stdout)
        finally:
            os.unlink(path)

    def test_cli_verify_regression_nonexistent_exits_2(self):
        result = subprocess.run(
            [sys.executable, "-m", "plumbdoctor", "verify", "demo/fixture.json", "--map", "contact_email=email", "--regression", "nonexistent.json"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("error: file not found: nonexistent.json", result.stderr)

    def test_cli_verify_map_invalid_format_exits_2(self):
        result = subprocess.run(
            [sys.executable, "-m", "plumbdoctor", "verify", "demo/fixture.json", "--map", "a=b=c"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("error:", result.stderr)
        self.assertEqual(result.stdout, "")

    def test_cli_verify_regression_steps_nope_exits_2(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            json.dump({"steps": ["nope"]}, f)
            path = f.name
        try:
            result = subprocess.run(
                [sys.executable, "-m", "plumbdoctor", "verify", "demo/fixture.json", "--map", "contact_email=email", "--regression", path],
                cwd=REPO_ROOT,
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 2)
            self.assertIn("error:", result.stderr)
            self.assertNotIn("Traceback", result.stderr)
        finally:
            os.unlink(path)


if __name__ == "__main__":
    unittest.main()