"""Tests for diagnosis and formatting."""

import json
import os
import subprocess
import sys
import tempfile
import unittest

from plumbdoctor.diagnose import diagnose, format_diagnosis, diagnosis_to_dict
from plumbdoctor.trace import load_trace

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class DiagnosisTests(unittest.TestCase):
    def _fixture_envelope(self):
        return {
            "steps": [
                {"name": "Load record", "required": ["id"], "inputs": {"id": 317}, "aliases": {}},
                {"name": "Sync customer", "required": ["email"], "inputs": {"contact_email": "customer@example.test"}, "aliases": {"email": "contact_email"}},
            ]
        }

    def test_demo_fixture_diagnosis(self):
        envelope = self._fixture_envelope()
        result = diagnose(envelope)
        self.assertFalse(result["ok"])
        self.assertEqual(result["step_index"], 1)
        self.assertEqual(result["step_name"], "Sync customer")
        self.assertEqual(result["missing_field"], "email")
        self.assertEqual(result["inspected_steps"], ["Load record", "Sync customer"])
        self.assertEqual(len(result["candidates"]), 1)
        self.assertEqual(result["candidates"][0]["source"], "contact_email")
        self.assertEqual(result["candidates"][0]["reason"], "alias")
        self.assertEqual(result["candidates"][0]["score"], 100)

    def test_earlier_missing_hides_later(self):
        envelope = {
            "steps": [
                {"name": "First", "required": ["email"], "inputs": {}, "aliases": {}},
                {"name": "Second", "required": ["phone"], "inputs": {}, "aliases": {}},
            ]
        }
        result = diagnose(envelope)
        self.assertFalse(result["ok"])
        self.assertEqual(result["step_index"], 0)
        self.assertEqual(result["missing_field"], "email")
        self.assertNotIn("Second", result["inspected_steps"])

    def test_baseline_value_outranks_unmapped(self):
        failed = {
            "steps": [
                {"name": "step1", "required": ["email"], "inputs": {"contact_email": "a@b.com", "extra": "val"}, "aliases": {}},
            ]
        }
        baseline = {
            "steps": [
                {"name": "step1", "required": ["email"], "inputs": {"email": "a@b.com", "id": 1}, "aliases": {}},
            ]
        }
        result = diagnose(failed, baseline)
        self.assertFalse(result["ok"])
        # contact_email should rank first (baseline_value, score 80)
        self.assertEqual(result["candidates"][0]["source"], "contact_email")
        self.assertEqual(result["candidates"][0]["reason"], "baseline_value")
        self.assertEqual(result["candidates"][0]["score"], 80)
        # extra should be unmapped_key, score 40
        self.assertIn("extra", [c["source"] for c in result["candidates"]])

    def test_1_does_not_match_str_1(self):
        failed = {
            "steps": [
                {"name": "step1", "required": ["n"], "inputs": {"num": 1, "text": "1"}, "aliases": {}},
            ]
        }
        baseline = {
            "steps": [
                {"name": "step1", "required": ["n"], "inputs": {"n": "1", "id": 1}, "aliases": {}},
            ]
        }
        result = diagnose(failed, baseline)
        by_source = {c["source"]: c for c in result["candidates"]}
        self.assertEqual(by_source["text"]["reason"], "baseline_value")
        self.assertEqual(by_source["text"]["score"], 80)
        self.assertNotEqual(by_source.get("num", {}).get("reason"), "baseline_value")

    def test_two_baseline_matches_sorted(self):
        failed = {
            "steps": [
                {"name": "step1", "required": ["email"], "inputs": {"zeta": "x", "alpha": "x"}, "aliases": {}},
            ]
        }
        baseline = {
            "steps": [
                {"name": "step1", "required": ["email"], "inputs": {"email": "x", "id": 1}, "aliases": {}},
            ]
        }
        result = diagnose(failed, baseline)
        sources = [c["source"] for c in result["candidates"]]
        # Both zeta and alpha match baseline value; should be sorted by source ascending
        self.assertEqual(sources, ["alpha", "zeta"])

    def test_name_similarity_fires(self):
        envelope = {
            "steps": [
                {"name": "step1", "required": ["email"], "inputs": {"contact_email": "x"}, "aliases": {}},
            ]
        }
        result = diagnose(envelope)
        self.assertFalse(result["ok"])
        sources = [c["source"] for c in result["candidates"]]
        self.assertIn("contact_email", sources)
        for c in result["candidates"]:
            if c["source"] == "contact_email":
                self.assertEqual(c["reason"], "name_similarity")
                self.assertEqual(c["score"], 60)

    def test_short_field_no_name_similarity(self):
        envelope = {
            "steps": [
                {"name": "step1", "required": ["id"], "inputs": {"identity": "x"}, "aliases": {}},
            ]
        }
        result = diagnose(envelope)
        # id is 2 chars after normalization, identity is 8; should not match
        for c in result["candidates"]:
            self.assertNotEqual(c["source"], "identity")

    def test_healthy_trace(self):
        envelope = {
            "steps": [
                {"name": "step1", "required": ["id"], "inputs": {"id": 1}, "aliases": {}},
                {"name": "step2", "required": [], "inputs": {"any": "thing"}, "aliases": {}},
            ]
        }
        result = diagnose(envelope)
        self.assertTrue(result["ok"])
        self.assertEqual(result["inspected_steps"], ["step1", "step2"])
        self.assertEqual(result["step_index"], None)
        self.assertEqual(result["step_name"], None)
        self.assertEqual(result["missing_field"], None)

    def test_format_diagnosis_ok(self):
        envelope = {
            "steps": [
                {"name": "step1", "required": [], "inputs": {}, "aliases": {}},
            ]
        }
        result = diagnose(envelope)
        output = format_diagnosis(result)
        self.assertEqual(output, "Inspect step1\nNo broken handoff\n")

    def test_format_diagnosis_failure(self):
        envelope = self._fixture_envelope()
        result = diagnose(envelope)
        output = format_diagnosis(result)
        expected = (
            "Inspect Load record\n"
            "Inspect Sync customer\n"
            "Missing input: email\n"
            "Observed keys: contact_email\n"
            "Candidate mapping: contact_email -> email (alias, score 100)\n"
            '[CONFIRMED] Step 2 "Sync customer" requires input "email", which it did not '
            "receive. Fields it received: contact_email.\n"
            '[INFERRED] "contact_email" probably should feed "email": the step declares '
            "this field as an alias of the missing one (score 100).\n"
        )
        self.assertEqual(output, expected)

    def test_format_diagnosis_empty_observed_keys(self):
        envelope = {
            "steps": [
                {"name": "step1", "required": ["email"], "inputs": {}, "aliases": {}},
            ]
        }
        result = diagnose(envelope)
        output = format_diagnosis(result)
        self.assertIn("Observed keys:\n", output)
        self.assertNotIn("Observed keys: \n", output)


class CLIDiagnoseTests(unittest.TestCase):
    def test_cli_diagnose_broken_trace_exits_1(self):
        result = subprocess.run(
            [sys.executable, "-m", "plumbdoctor", "diagnose", "demo/fixture.json"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn("Missing input: email", result.stdout)

    def test_cli_diagnose_healthy_trace_exits_0(self):
        envelope = {
            "steps": [
                {"name": "step1", "required": [], "inputs": {}, "aliases": {}},
            ]
        }
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            json.dump(envelope, f)
            path = f.name
        try:
            result = subprocess.run(
                [sys.executable, "-m", "plumbdoctor", "diagnose", path],
                cwd=REPO_ROOT,
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 0)
        finally:
            os.unlink(path)

    def test_cli_diagnose_text_stdout_equals_format_diagnosis(self):
        envelope = {
            "steps": [
                {"name": "step1", "required": ["email"], "inputs": {}, "aliases": {}},
            ]
        }
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            json.dump(envelope, f)
            path = f.name
        try:
            result = subprocess.run(
                [sys.executable, "-m", "plumbdoctor", "diagnose", path],
                cwd=REPO_ROOT,
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 1)
            from plumbdoctor.diagnose import diagnose, format_diagnosis

            failed = load_trace(path)
            diagnosis = diagnose(failed)
            expected = format_diagnosis(diagnosis)
            self.assertEqual(result.stdout, expected)
        finally:
            os.unlink(path)

    def test_cli_diagnose_missing_path_exits_2(self):
        result = subprocess.run(
            [sys.executable, "-m", "plumbdoctor", "diagnose", "missing.json"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("error: file not found: missing.json", result.stderr)

    if __name__ == "__main__":
        unittest.main()