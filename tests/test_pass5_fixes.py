"""Regression tests for the Pass 5 fixes."""

from __future__ import annotations

import json

import pytest

from plumbdoctor import cli


def test_an_empty_run_does_not_block_the_other_runs(tmp_path, capsys):
    path = tmp_path / "runs.json"
    path.write_text(json.dumps({"runs": [
        {"steps": [{"name": "a", "status": "ok"}]},
        {"steps": []},
        {"steps": [{"name": "c", "status": "ok"}]},
    ]}), encoding="utf-8")
    assert cli.main(["timeline", str(path), "--run", "3"]) == 0
    assert cli.main(["timeline", str(path)]) == 0
    capsys.readouterr()
    assert cli.main(["timeline", str(path), "--run", "2"]) == 2
    assert "run 2 of the trace has no steps" in capsys.readouterr().err


@pytest.mark.parametrize("value, shown", [("yes", True), ("true", True), ("0", False), ("", False)])
def test_plumb_debug_is_on_for_any_value_but_empty_or_0(value, shown, monkeypatch, capsys):
    def boom(_args):
        raise RuntimeError("bug")
    monkeypatch.setitem(cli.COMMANDS, "diagnose", boom)
    monkeypatch.setenv("PLUMB_DEBUG", value)
    assert cli.main(["diagnose", "x.json"]) == 3
    assert ("Traceback" in capsys.readouterr().err) is shown
