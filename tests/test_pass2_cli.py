"""`plumbdoctor examples`, help examples and the actionable error hints."""

import re
import shlex
import subprocess
import sys

from plumbdoctor.cli import EXAMPLES, main


def test_examples_lists_every_bundled_trace_with_its_format(capsys):
    assert main(["examples"]) == 0
    out = capsys.readouterr().out
    assert "agent-tool-calls-failed.json   OpenAI-style tool-call transcript, 1 run" in out
    assert "airflow-dag-run-failed.json    Airflow DAG run (task states only), 1 run" in out
    assert "n8n-crm-sync-regressions.json  n8n execution, 2 runs" in out
    assert f"Folder: {EXAMPLES}" in out


def test_every_suggested_command_runs_and_finds_the_broken_step(capsys):
    main(["examples"])
    lines = re.findall(r"^  plumbdoctor (diagnose .+)$", capsys.readouterr().out, re.M)
    assert len(lines) == 3
    for line in lines:
        # posix=False keeps Windows backslashes; strip the quotes ourselves.
        argv = [a.strip('"') for a in shlex.split(line, posix=False)]
        assert main(argv) == 1, line  # each sample is a broken run


def test_examples_rejects_arguments(capsys):
    assert main(["examples", "extra"]) == 2
    assert "unknown argument: extra" in capsys.readouterr().err


def test_examples_from_the_command_line():
    result = subprocess.run([sys.executable, "-m", "plumbdoctor", "examples"],
                            capture_output=True, text=True, timeout=60)
    assert result.returncode == 0
    assert "Try:" in result.stdout


def test_help_has_runnable_examples(capsys):
    assert main(["--help"]) == 0
    out = capsys.readouterr().out
    assert "\nexamples:\n" in out
    assert "plumbdoctor examples " in out
    assert "plumbdoctor diagnose run.json --baseline good.json" in out


def test_unknown_command_suggests_the_closest_one(capsys):
    assert main(["diagnos", "x.json"]) == 2
    err = capsys.readouterr().err
    assert err.startswith("plumbdoctor: error: unknown command: diagnos (did you mean 'diagnose'?")
    assert "plumbdoctor --help" in err


def test_unknown_command_without_a_close_match_points_to_help(capsys):
    assert main(["frobnicate"]) == 2
    assert "did you mean" not in capsys.readouterr().err


def test_missing_trace_and_missing_file_say_what_to_do(capsys):
    assert main(["diagnose"]) == 2
    assert "plumbdoctor examples" in capsys.readouterr().err
    assert main(["diagnose", "nope.json"]) == 2
    err = capsys.readouterr().err
    assert err.startswith("plumbdoctor: error: file not found: nope.json (check the path;")


def test_unsupported_object_names_the_supported_formats(tmp_path, capsys):
    path = tmp_path / "x.json"
    path.write_text('{"a": 1}', encoding="utf-8")
    assert main(["diagnose", str(path)]) == 2
    err = capsys.readouterr().err
    assert "not a supported trace" in err and "n8n execution" in err
