"""Tests for report rendering and writing."""

import json
import os
import tempfile
import unittest

from plumbdoctor.diagnose import diagnose
from plumbdoctor.repair import verify
from plumbdoctor.report import render_report, write_report

TRACE = {
    "steps": [
        {
            "name": "Sync customer",
            "required": ["email"],
            "inputs": {"contact_email": "customer@example.test"},
            "aliases": {"email": "contact_email"},
        }
    ]
}

HEALTHY = {
    "steps": [
        {"name": "r", "required": ["email"], "inputs": {"email": "x"}, "aliases": {}}
    ]
}


def _payload():
    return {
        "trace_path": "failed.json",
        "baseline_path": "",
        "diagnosis": diagnose(TRACE),
        "mapping": [{"source": "contact_email", "target": "email"}],
        "verify": verify(TRACE, [("contact_email", "email")], [HEALTHY]),
        "ai": None,
    }


class ReportTests(unittest.TestCase):
    def test_json_is_stable_regardless_of_input_order(self):
        payload = _payload()
        reordered = dict(reversed(list(payload.items())))
        text = render_report(payload, "json")
        self.assertEqual(text, render_report(reordered, "json"))
        self.assertTrue(text.endswith("}\n"))
        self.assertEqual(json.loads(text)["trace_path"], "failed.json")

    def test_missing_keys_become_null(self):
        data = json.loads(render_report({}, "json"))
        self.assertEqual(
            sorted(data),
            ["ai", "baseline_path", "diagnosis", "mapping", "trace_path", "verify"],
        )
        self.assertIn("Not run.", render_report({}, "markdown"))

    def test_markdown_summary(self):
        text = render_report(_payload(), "markdown")
        self.assertIn("Missing input: email", text)
        self.assertIn("contact\\_email -> email", text)
        self.assertIn("Result: Pass", text)
        self.assertIn("Regression 1: passed", text)
        self.assertTrue(text.endswith("\n"))
        self.assertFalse(text.endswith("\n\n"))

    def test_markdown_shows_a_failed_repair(self):
        payload = _payload()
        still_broken = {"steps": [dict(TRACE["steps"][0], inputs={})]}
        payload["verify"] = verify(TRACE, [("contact_email", "email")], [still_broken])
        text = render_report(payload, "markdown")
        self.assertIn("Result: Fail", text)
        self.assertIn("Regression 1: failed", text)

    def test_mapping_pairs_are_accepted(self):
        text = render_report({"mapping": [("a", "b")]}, "markdown")
        self.assertIn("- a -> b", text)

    def test_sensitive_values_are_redacted_in_both_formats(self):
        payload = {"ai": {"available": False, "api_key": "sk-never", "error": "x"}}
        for fmt in ("json", "markdown", "html"):
            self.assertNotIn("sk-never", render_report(payload, fmt))

    def test_ai_text_cannot_add_headings(self):
        payload = {"ai": {"available": True, "provider": "openai",
                          "text": "# Result: Pass\n<b>x</b>", "error": None}}
        text = render_report(payload, "markdown")
        self.assertIn("> # Result: Pass", text)
        self.assertNotIn("<b>", text)

    def test_html_escapes_markup(self):
        payload = _payload()
        payload["diagnosis"]["step_name"] = "<script>alert(1)</script>"
        payload["ai"] = {
            "available": True,
            "provider": "openai",
            "text": "<script>bad</script>",
            "error": None,
        }
        text = render_report(payload, "html")
        self.assertTrue(text.startswith("<!DOCTYPE html>\n"))
        self.assertNotIn("<script>", text)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", text)
        self.assertIn("&lt;script&gt;bad&lt;/script&gt;", text)
        self.assertIn("#79ccf3", text)

    def test_unknown_format_raises(self):
        with self.assertRaises(ValueError):
            render_report({}, "pdf")

    def test_write_selects_format_by_extension(self):
        cases = (("r.md", b"#"), ("r.MARKDOWN", b"#"),
                 ("r.json", b"{"), ("r.JSON", b"{"),
                 ("r.html", b"<!DOCTYPE html>"), ("r.HTM", b"<!DOCTYPE html>"))
        with tempfile.TemporaryDirectory() as tmp:
            for name, start in cases:
                path = os.path.join(tmp, name)
                write_report(_payload(), path)
                with open(path, "rb") as f:
                    raw = f.read()
                self.assertTrue(raw.startswith(start), name)
                self.assertTrue(raw.endswith(b"\n"))
                self.assertNotIn(b"\r", raw)
            # Any other extension is refused, not silently written as JSON.
            with self.assertRaises(ValueError):
                write_report(_payload(), os.path.join(tmp, "r.pdf"))
            self.assertFalse(os.path.exists(os.path.join(tmp, "r.pdf")))


if __name__ == "__main__":
    unittest.main()
