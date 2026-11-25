"""Tests for trace import, redaction, and loading."""

import json
import os
import subprocess
import sys
import tempfile
import unittest

from plumbdoctor.trace import (
    is_sensitive_key,
    redact,
    load_trace,
    dump_trace,
    redact_trace,
    _normalize_envelope,
)

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class CLIImportTests(unittest.TestCase):
    def test_cli_import_redacts_secret(self):
        envelope = {
            "steps": [
                {
                    "name": "step1",
                    "required": ["password"],
                    "inputs": {"password": "secret123", "email": "a@b.com"},
                    "aliases": {},
                }
            ]
        }
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            json.dump(envelope, f)
            path = f.name
        try:
            result = subprocess.run(
                [sys.executable, "-m", "plumbdoctor", "import", path],
                cwd=REPO_ROOT,
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 0)
            self.assertIn("[REDACTED]", result.stdout)
            self.assertIn("a@b.com", result.stdout)
        finally:
            os.unlink(path)

    def test_cli_import_stdout_exact_match(self):
        envelope = {
            "steps": [
                {
                    "name": "step1",
                    "required": ["id"],
                    "inputs": {"id": 317},
                    "aliases": {},
                }
            ]
        }
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            json.dump(envelope, f)
            path = f.name
        try:
            result = subprocess.run(
                [sys.executable, "-m", "plumbdoctor", "import", path],
                cwd=REPO_ROOT,
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 0)
            # stdout should exactly equal dump_trace(redacted) including newline
            from plumbdoctor.trace import load_trace, dump_trace, redact_trace

            envelope2 = load_trace(path)
            redacted = redact_trace(envelope2)
            expected = dump_trace(redacted)
            self.assertEqual(result.stdout, expected)
        finally:
            os.unlink(path)


class RedactionTests(unittest.TestCase):
    def test_sensitive_keys(self):
        sensitive = [
            "password",
            "passwd",
            "secret",
            "token",
            "api_key",
            "apikey",
            "access_key",
            "authorization",
            "auth_header",
            "ssn",
            "social_security",
            "credit_card",
            "card_number",
            "cvv",
            "cvc",
            "private_key",
            "client_secret",
            "user_password",
            "API-Key",
            "access_token",
        ]
        for key in sensitive:
            self.assertTrue(is_sensitive_key(key), f"Expected sensitive: {key}")

    def test_non_sensitive_keys(self):
        non_sensitive = [
            "email",
            "id",
            "contact_email",
            "name",
            "tokenism",
            "key",
        ]
        for key in non_sensitive:
            self.assertFalse(is_sensitive_key(key), f"Expected non-sensitive: {key}")

    def test_redact_dict(self):
        data = {
            "password": "secret123",
            "email": "user@example.com",
            "nested": {
                "api_key": "sk-12345",
                "id": 42,
            },
        }
        redacted = redact(data)
        self.assertEqual(redacted["password"], "[REDACTED]")
        self.assertEqual(redacted["email"], "user@example.com")
        self.assertEqual(redacted["nested"]["api_key"], "[REDACTED]")
        self.assertEqual(redacted["nested"]["id"], 42)
        # Original not mutated
        self.assertEqual(data["password"], "secret123")

    def test_redact_list_with_secret(self):
        data = [
            {"client_secret": "abc", "name": "test"},
            "plain string",
            123,
        ]
        redacted = redact(data)
        self.assertEqual(redacted[0]["client_secret"], "[REDACTED]")
        self.assertEqual(redacted[0]["name"], "test")
        self.assertEqual(redacted[1], "plain string")
        self.assertEqual(redacted[2], 123)

    def test_redact_non_sensitive_types(self):
        data = {
            "email": "a@b.com",
            "count": 100,
            "active": True,
            "note": None,
            "name": "Alice",
        }
        redacted = redact(data)
        self.assertEqual(redacted, data)

    def test_redact_trace(self):
        envelope = {
            "run_id": "abc-123",
            "steps": [
                {
                    "name": "test",
                    "required": ["email"],
                    "inputs": {"email": "user@example.com", "password": "secret"},
                    "aliases": {},
                }
            ],
        }
        redacted = redact_trace(envelope)
        self.assertEqual(redacted["run_id"], "abc-123")
        self.assertEqual(redacted["steps"][0]["inputs"]["password"], "[REDACTED]")
        self.assertEqual(redacted["steps"][0]["inputs"]["email"], "user@example.com")
        # Original not mutated
        self.assertEqual(envelope["steps"][0]["inputs"]["password"], "secret")


class LoadTraceTests(unittest.TestCase):
    def test_load_bare_list(self):
        data = [
            {"name": "step1", "required": ["id"], "inputs": {"id": 1}, "aliases": {}}
        ]
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            json.dump(data, f)
            path = f.name
        try:
            envelope = load_trace(path)
            self.assertEqual(envelope["steps"][0]["name"], "step1")
            self.assertEqual(envelope["steps"][0]["inputs"]["id"], 1)
        finally:
            os.unlink(path)

    def test_load_envelope(self):
        data = {
            "run_id": "abc",
            "status": "failed",
            "steps": [
                {"name": "step1", "required": ["id"], "inputs": {"id": 1}, "aliases": {}}
            ],
        }
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            json.dump(data, f)
            path = f.name
        try:
            envelope = load_trace(path)
            self.assertEqual(envelope["run_id"], "abc")
            self.assertEqual(envelope["status"], "failed")
            self.assertEqual(envelope["steps"][0]["name"], "step1")
        finally:
            os.unlink(path)

    def test_invalid_json(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            f.write("{invalid json")
            path = f.name
        try:
            with self.assertRaises(json.JSONDecodeError):
                load_trace(path)
        finally:
            os.unlink(path)

    def test_non_object_step(self):
        data = ["not an object"]
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            json.dump(data, f)
            path = f.name
        try:
            with self.assertRaises(ValueError):
                load_trace(path)
        finally:
            os.unlink(path)


class DumpTraceTests(unittest.TestCase):
    def test_dump_trace(self):
        envelope = {
            "steps": [
                {"name": "test", "required": [], "inputs": {}, "aliases": {}}
            ]
        }
        output = dump_trace(envelope)
        self.assertTrue(output.endswith("\n"))
        # Parse back
        parsed = json.loads(output)
        self.assertEqual(parsed, envelope)


if __name__ == "__main__":
    unittest.main()