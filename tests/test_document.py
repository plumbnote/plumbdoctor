"""Tests for multi-run trace documents."""

import json
import os
import tempfile
import unittest

from plumbdoctor.trace import load_document, load_trace

STEP = {"name": "s", "required": ["id"], "inputs": {"id": 1}, "aliases": {}}


def _run(name):
    return {"run_id": name, "steps": [dict(STEP, name=name)]}


class DocumentTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)

    def _write(self, name, text, encoding="utf-8"):
        path = os.path.join(self._tmp.name, name)
        with open(path, "w", encoding=encoding) as f:
            f.write(text)
        return path

    def test_step_list_is_one_run(self):
        runs = load_document(self._write("a.json", json.dumps([STEP])))
        self.assertEqual(len(runs), 1)
        self.assertEqual(runs[0]["steps"][0]["name"], "s")

    def test_envelope_is_one_run_and_keeps_metadata(self):
        runs = load_document(self._write("a.json", json.dumps(_run("one"))))
        self.assertEqual([r["run_id"] for r in runs], ["one"])

    def test_runs_object_returns_every_run_and_load_trace_the_first(self):
        data = {"runs": [_run("one"), _run("two"), [STEP]]}
        path = self._write("a.json", json.dumps(data))
        runs = load_document(path)
        self.assertEqual(len(runs), 3)
        self.assertEqual(runs[1]["run_id"], "two")
        self.assertEqual(load_trace(path)["run_id"], "one")

    def test_envelope_with_steps_and_runs_metadata_stays_one_run(self):
        data = dict(_run("one"), runs=7)
        runs = load_document(self._write("a.json", json.dumps(data)))
        self.assertEqual(runs[0]["runs"], 7)

    def test_jsonl_skips_blank_lines(self):
        text = json.dumps(_run("one")) + "\n\n   \n" + json.dumps([STEP]) + "\n"
        path = self._write("a.JSONL", text)
        self.assertEqual(len(load_document(path)), 2)
        self.assertEqual(load_trace(path)["run_id"], "one")

    def test_jsonl_keeps_unicode_line_separator_inside_a_value(self):
        run = {"steps": [dict(STEP, name="a b")]}
        path = self._write("a.jsonl", json.dumps(run, ensure_ascii=False) + "\n")
        self.assertEqual(load_document(path)[0]["steps"][0]["name"], "a b")

    def test_jsonl_error_names_the_line(self):
        path = self._write("a.jsonl", json.dumps([STEP]) + "\n{bad\n")
        with self.assertRaises(json.JSONDecodeError) as caught:
            load_document(path)
        self.assertIn("line 2", str(caught.exception))

    def test_byte_order_mark_is_accepted(self):
        path = self._write("a.json", json.dumps([STEP]), encoding="utf-8-sig")
        self.assertEqual(len(load_document(path)), 1)

    def test_bad_shapes_raise_value_error(self):
        cases = {
            "empty.jsonl": "\n",
            "noruns.json": '{"runs": []}',
            "badruns.json": '{"runs": 3}',
            "badsteps.json": '{"steps": 3}',
            "badfield.json": '[{"required": 3}]',
            "badinputs.json": '[{"inputs": [1]}]',
        }
        for name, text in cases.items():
            with self.subTest(name=name), self.assertRaises(ValueError):
                load_document(self._write(name, text))


if __name__ == "__main__":
    unittest.main()
