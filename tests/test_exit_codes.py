"""The suite exit-code convention: one test per code the CLI and the app can produce."""

from __future__ import annotations

import errno
import os
import subprocess
import sys
from pathlib import Path

import pytest

from plumbdoctor import cli
from plumbdoctor.cli import main

ROOT = Path(__file__).resolve().parent.parent
FIXTURE = str(ROOT / "demo" / "fixture.json")
EXAMPLES = ROOT / "plumbdoctor" / "examples"


def test_0_success():
    assert main(["verify", FIXTURE, "--map", "contact_email=email"]) == 0


def test_1_problem_found():
    assert main(["diagnose", FIXTURE]) == 1


@pytest.mark.parametrize("argv", [
    [], ["nope"], ["diagnose"], ["diagnose", FIXTURE, "--format", "xml"],
    ["diagnose", "missing.json"],
])
def test_2_usage_or_input_error(argv, capsys):
    assert main(argv) == 2
    err = capsys.readouterr().err
    assert err.startswith("plumbdoctor: error:") and "Traceback" not in err


def test_2_empty_trace(tmp_path, capsys):
    empty = tmp_path / "empty.json"
    empty.write_text("[]", encoding="utf-8")
    assert main(["diagnose", str(empty)]) == 2
    err = capsys.readouterr().err
    assert err.count("\n") == 1 and "no steps" in err


def test_3_unexpected_error_is_one_line(monkeypatch, capsys):
    def boom(_args):
        raise RuntimeError("bug")
    monkeypatch.setitem(cli.COMMANDS, "diagnose", boom)
    monkeypatch.delenv("PLUMB_DEBUG", raising=False)
    assert main(["diagnose", FIXTURE]) == 3
    err = capsys.readouterr().err
    assert err.count("\n") == 1 and "unexpected internal error: RuntimeError: bug" in err
    assert "Traceback" not in err


@pytest.mark.parametrize("how", ["flag", "env"])
def test_debug_shows_the_traceback(how, monkeypatch, capsys):
    def boom(_args):
        raise RuntimeError("bug")
    monkeypatch.setitem(cli.COMMANDS, "diagnose", boom)
    argv = ["diagnose", FIXTURE]
    if how == "flag":
        argv.append("--debug")
    else:
        monkeypatch.setenv("PLUMB_DEBUG", "1")
    assert main(argv) == 3
    assert "Traceback" in capsys.readouterr().err


def test_debug_flag_is_not_a_command_argument():
    assert main(["--debug", "diagnose", FIXTURE]) == 1


def test_3_write_failure_not_caused_by_the_path(monkeypatch, tmp_path, capsys):
    def full(_payload, _path, _fmt=None):
        raise OSError(errno.ENOSPC, "No space left on device")
    monkeypatch.setattr(cli, "write_report", full)
    assert main(["report", FIXTURE, "--out", str(tmp_path / "r.html")]) == 3
    assert "No space left" in capsys.readouterr().err


def test_130_interrupted(monkeypatch, capsys):
    def interrupted(_args):
        raise KeyboardInterrupt
    monkeypatch.setitem(cli.COMMANDS, "diagnose", interrupted)
    assert main(["diagnose", FIXTURE]) == 130
    assert capsys.readouterr().err == "interrupted\n"


def test_broken_pipe_is_quiet():
    # The reader closes the pipe after one line; no traceback, exit 3.
    code = ("import sys\n"
            "from plumbdoctor import cli\n"
            "def flood(_args):\n"
            "    for _ in range(200000):\n"
            "        sys.stdout.write('x' * 80 + chr(10))\n"
            "    return 0\n"
            "cli.COMMANDS['diagnose'] = flood\n"
            "sys.exit(cli.main(['diagnose', 'x']))\n")
    proc = subprocess.Popen([sys.executable, "-c", code], cwd=ROOT,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    proc.stdout.readline()
    proc.stdout.close()
    err = proc.stderr.read().decode()
    assert proc.wait(timeout=60) == 3
    assert err == "", err


def test_gui_unexpected_start_error_exits_3(monkeypatch, capsys):
    pytest.importorskip("PySide6")
    import plumbdoctor.gui.app as app

    def boom(_argv=None):
        raise RuntimeError("no display")
    monkeypatch.setattr(app, "main", boom)
    monkeypatch.delenv("PLUMB_DEBUG", raising=False)
    from plumbdoctor.gui import main as gui_main
    assert gui_main(["plumbdoctor-gui"]) == 3
    err = capsys.readouterr().err
    assert "could not start: RuntimeError: no display" in err and "Traceback" not in err


def test_gui_interrupted_exits_130(monkeypatch):
    pytest.importorskip("PySide6")
    import plumbdoctor.gui.app as app

    def interrupted(_argv=None):
        raise KeyboardInterrupt
    monkeypatch.setattr(app, "main", interrupted)
    from plumbdoctor.gui import main as gui_main
    assert gui_main(["plumbdoctor-gui"]) == 130


def test_python_m_returns_the_code():
    env = dict(os.environ, PYTHONPATH=str(ROOT))
    result = subprocess.run([sys.executable, "-m", "plumbdoctor", "diagnose", FIXTURE],
                            cwd=ROOT, capture_output=True, timeout=60, env=env)
    assert result.returncode == 1
