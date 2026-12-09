"""CLI help/version, GUI trace argument, and the one-line installers."""

import os
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

from plumbdoctor import __version__
from plumbdoctor.cli import main

ROOT = Path(__file__).resolve().parent.parent


def test_version_flag_matches_package_and_pyproject(capsys):
    assert main(["--version"]) == 0
    assert capsys.readouterr().out.strip() == f"plumbdoctor {__version__}"
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    # One source of truth: the package version is read from plumbdoctor/__init__.py.
    assert pyproject["project"]["dynamic"] == ["version"]
    assert pyproject["tool"]["setuptools"]["dynamic"]["version"] == {
        "attr": "plumbdoctor.__version__"}


def test_help_lists_every_command(capsys):
    assert main(["--help"]) == 0
    out = capsys.readouterr().out
    for command in ("import", "diagnose", "verify", "plumbdoctor-gui"):
        assert command in out


def test_no_command_prints_usage_and_exits_2(capsys):
    assert main([]) == 2
    assert "usage: plumbdoctor" in capsys.readouterr().err


def test_gui_trace_argument_picks_first_existing_trace(tmp_path):
    pytest.importorskip("PySide6")
    from plumbdoctor.gui.app import trace_argument

    trace = tmp_path / "run.jsonl"
    trace.write_text("[]\n", encoding="utf-8")
    assert trace_argument(["prog", str(tmp_path / "missing.json"), "-x", str(trace)]) == str(trace)
    assert trace_argument(["prog", str(tmp_path)]) is None
    assert trace_argument([str(trace)]) is None  # argv[0] is the program, never a trace


@pytest.mark.parametrize("name", ["install.sh", "install.ps1"])
def test_installers_target_this_repo_with_the_gui_extra(name):
    text = (ROOT / name).read_text(encoding="utf-8")
    assert "plumbnote/plumbdoctor" in text
    assert "plumbdoctor[gui] @" in text
    assert "3, 11" in text  # same floor as requires-python


def test_install_sh_is_lf_so_curl_pipe_sh_works():
    assert b"\r\n" not in (ROOT / "install.sh").read_bytes()
    assert "*.sh text eol=lf" in (ROOT / ".gitattributes").read_text(encoding="utf-8")


@pytest.mark.skipif(shutil.which("sh") is None, reason="needs a POSIX sh")
def test_install_sh_dry_run_plans_a_venv_install(tmp_path):
    env = dict(
        os.environ,
        PLUMBDOCTOR_INSTALL_DRY_RUN="1",
        PLUMBDOCTOR_METHOD="venv",
        PLUMBDOCTOR_PYTHON=Path(sys.executable).as_posix(),
        PLUMBDOCTOR_INSTALL_DIR=tmp_path.as_posix(),
        PLUMBDOCTOR_REF="v9.9.9",
    )
    result = subprocess.run(["sh", "install.sh"], cwd=ROOT, env=env, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert "archive/v9.9.9.tar.gz" in result.stdout
    assert "dry-run:" in result.stdout and "-m venv" in result.stdout
    assert not (tmp_path / "venv").exists()


@pytest.mark.skipif(shutil.which("sh") is None, reason="needs a POSIX sh")
def test_install_sh_rejects_unknown_method():
    env = dict(os.environ, PLUMBDOCTOR_METHOD="bogus")
    result = subprocess.run(["sh", "install.sh"], cwd=ROOT, env=env, capture_output=True, text=True)
    assert result.returncode == 1
    assert "must be auto, pipx, uv or venv" in result.stderr


GUI_WITH_BAD_TRACE = """
import sys
from PySide6.QtWidgets import QApplication, QMessageBox
from plumbdoctor.gui import app
QMessageBox.warning = lambda *a: print("WARNED", a[2])
QApplication.exec = lambda self: 0
raise SystemExit(app.main(["prog", sys.argv[1]]))
"""


def test_gui_survives_a_malformed_trace_argument(tmp_path):
    pytest.importorskip("PySide6")
    bad = tmp_path / "bad.json"
    bad.write_text("{broken", encoding="utf-8")
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
    result = subprocess.run(
        [sys.executable, "-c", GUI_WITH_BAD_TRACE, str(bad)],
        cwd=ROOT, env=env, capture_output=True, text=True, timeout=60,
    )
    assert result.returncode == 0, result.stderr
    assert "WARNED Could not open" in result.stdout and "bad.json" in result.stdout
