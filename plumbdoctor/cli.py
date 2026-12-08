"""Command-line interface for PlumbDoctor."""

import json
import os
import sys
import tempfile

from .diagnose import diagnose, format_diagnosis, format_timeline
from .importers import FORMAT_LABELS
from .repair import format_verify, load_regressions, verify
from .report import write_report
from .trace import dump_trace, load_document, redact, redact_trace

USAGE = """usage: plumbdoctor COMMAND TRACE [options]

Find the first broken handoff in an automation workflow run.

commands:
  demo [--out PATH]                              run the bundled broken n8n example end to end
  import TRACE [--out PATH]                      print or write the redacted trace
  timeline TRACE                                 list the steps in execution order
  diagnose TRACE [--baseline PATH] [--format text|json]
                                                 report the first broken step (exit 1 if broken)
  verify TRACE --map SOURCE=TARGET [--map ...] [--baseline PATH] [--regression PATH ...]
                                                 simulate a mapping on recorded runs (exit 1 if rejected)
  report TRACE --out PATH [--baseline PATH] [--map SOURCE=TARGET ...] [--regression PATH ...]
                                                 write a .json, .md or .html report

TRACE is a PlumbDoctor step file (.json/.jsonl), an n8n execution, an Airflow
task-instance list, or an OpenAI-style tool-call transcript. In a file with
several runs, --run N picks one (default 1).

Nothing is sent anywhere and no workflow is re-run: verify applies the mapping
to a copy of the recorded step inputs.

  -h, --help     show this help
  -V, --version  show the version

Desktop app: plumbdoctor-gui"""

EXAMPLES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "examples")


class _Usage(Exception):
    """A command line the user has to fix. Exit code 2."""


def _options(args, spec, trace=True):
    """Split args into (TRACE, {option: [values]}). spec maps option -> what it needs."""
    path = None
    if trace:
        if not args or args[0].startswith("--"):
            raise _Usage("missing TRACE argument")
        path, args = args[0], args[1:]
    values = {name: [] for name in spec}
    for i in range(0, len(args), 2):
        if args[i] not in spec:
            raise _Usage(f"unknown argument: {args[i]}")
        if i + 1 >= len(args):
            raise _Usage(f"{args[i]} requires {spec[args[i]]}")
        values[args[i]].append(args[i + 1])
    return path, values


def _last(values, default=None):
    return values[-1] if values else default


def _load(path, run=None):
    """One run of a trace file. run is the 1-based --run value, or None."""
    runs = load_document(path)
    try:
        index = int(run or 1)
    except ValueError:
        raise _Usage("--run requires a number") from None
    if not 1 <= index <= len(runs):
        raise _Usage(f"--run must be between 1 and {len(runs)} for this file")
    return runs[index - 1]


def _output(out, *inputs):
    """Refuse an --out that would overwrite one of the command's own input files."""
    for path in inputs:
        if path and os.path.exists(out) and os.path.samefile(out, path):
            raise _Usage(f"--out would overwrite the input file {path}")
    return out


def _mappings(pairs):
    mappings = []
    for pair in pairs:
        source, _, target = pair.partition("=")
        if pair.count("=") != 1 or not source or not target:
            raise _Usage("--map value must be SOURCE=TARGET")
        mappings.append((source, target))
    return mappings


def _regressions(paths):
    return [run for path in paths for run in load_regressions(path)]


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]

    if not argv:
        print("error: no command given", file=sys.stderr)
        print(USAGE, file=sys.stderr)
        return 2

    command = argv[0]
    if command in ("-h", "--help", "help"):
        print(USAGE)
        return 0
    if command in ("-V", "--version"):
        from . import __version__
        print(f"plumbdoctor {__version__}")
        return 0

    handler = COMMANDS.get(command)
    if handler is None:
        print(f"error: unknown command: {command}", file=sys.stderr)
        return 2

    # Trace files are untrusted input: every way they can be bad ends here as
    # one line on stderr and exit 2, never a traceback.
    try:
        return handler(argv[1:])
    except _Usage as e:
        message = str(e)
    except FileNotFoundError as e:
        message = f"file not found: {e.filename}"
    except OSError as e:
        message = f"cannot open {e.filename}: {e.strerror}"
    except json.JSONDecodeError as e:
        message = f"invalid JSON: {e}"
    except UnicodeDecodeError:
        message = "trace is not UTF-8 text"
    except ValueError as e:
        message = str(e)
    print(f"error: {message}", file=sys.stderr)
    return 2


def cmd_import(args):
    path, opts = _options(args, {"--out": "a PATH", "--run": "a number"})
    text = dump_trace(redact_trace(_load(path, _last(opts["--run"]))))
    out = _last(opts["--out"])
    if out is None:
        sys.stdout.write(text)
    else:
        with open(_output(out, path), "w", encoding="utf-8") as f:
            f.write(text)
    return 0


def cmd_timeline(args):
    path, opts = _options(args, {"--run": "a number"})
    envelope = _load(path, _last(opts["--run"]))
    sys.stdout.write(redact(format_timeline(envelope, diagnose(envelope))))
    return 0


def cmd_diagnose(args):
    path, opts = _options(
        args, {"--baseline": "a PATH", "--format": "a value", "--run": "a number"}
    )
    fmt = _last(opts["--format"], "text")
    if fmt not in ("text", "json"):
        raise _Usage("--format must be 'text' or 'json'")
    baseline = _last(opts["--baseline"])
    diagnosis = diagnose(
        _load(path, _last(opts["--run"])),
        _load(baseline) if baseline else None,
    )
    # Step names and error text come from the trace: mask secrets before printing.
    shown = redact(diagnosis)
    if fmt == "json":
        sys.stdout.write(json.dumps(shown, indent=2, ensure_ascii=False) + "\n")
    else:
        sys.stdout.write(format_diagnosis(shown))
    return 0 if diagnosis["ok"] else 1


def _verify(path, opts):
    mappings = _mappings(opts["--map"])
    baseline = _last(opts["--baseline"])
    return verify(
        _load(path, _last(opts["--run"])),
        mappings,
        _regressions(opts["--regression"]),
        _load(baseline) if baseline else None,
    )


_VERIFY_OPTIONS = {
    "--map": "SOURCE=TARGET",
    "--regression": "a PATH",
    "--baseline": "a PATH",
    "--run": "a number",
}


def cmd_verify(args):
    path, opts = _options(args, _VERIFY_OPTIONS)
    if not opts["--map"]:
        raise _Usage("--map requires at least one SOURCE=TARGET pair")
    result = _verify(path, opts)
    sys.stdout.write(format_verify(redact(result)))
    return 0 if result["passed"] else 1


def cmd_report(args):
    path, opts = _options(args, dict(_VERIFY_OPTIONS, **{"--out": "a PATH"}))
    out = _last(opts["--out"])
    if out is None:
        raise _Usage("report requires --out PATH")
    baseline = _last(opts["--baseline"])
    _output(out, path, baseline, *opts["--regression"])
    write_report(
        {
            "trace_path": path,
            "baseline_path": baseline or "",
            "diagnosis": diagnose(
                _load(path, _last(opts["--run"])),
                _load(baseline) if baseline else None,
            ),
            "mapping": [{"source": s, "target": t} for s, t in _mappings(opts["--map"])],
            "verify": _verify(path, opts) if opts["--map"] else None,
            "ai": None,
        },
        out,
    )
    print(f"Report written to {out}")
    return 0


def cmd_demo(args):
    """The whole journey on the bundled example: import, diagnose, repair, verify, report."""
    _, opts = _options(args, {"--out": "a PATH"}, trace=False)
    out = _last(opts["--out"])
    failed_path = os.path.join(EXAMPLES, "n8n-crm-sync-failed.json")
    baseline_path = os.path.join(EXAMPLES, "n8n-crm-sync-ok.json")
    regression_path = os.path.join(EXAMPLES, "n8n-crm-sync-regressions.json")

    def heading(text):
        print(f"\n== {text}")

    print("PlumbDoctor demo: a nightly n8n CRM sync that started failing.")
    print("Bundled example with synthetic data. Nothing leaves this machine.")

    failed = _load(failed_path)
    heading(f"1. Import {os.path.basename(failed_path)}")
    print(f"Recognized as: {FORMAT_LABELS[failed['source']]}, {len(failed['steps'])} steps run")
    first_diagnosis = diagnose(failed)
    sys.stdout.write(format_timeline(failed, first_diagnosis))

    baseline = _load(baseline_path)
    diagnosis = diagnose(failed, baseline)
    heading(f"2. Diagnose against the last good run ({os.path.basename(baseline_path)})")
    sys.stdout.write(format_diagnosis(redact(diagnosis)))
    if diagnosis["ok"] or not diagnosis["candidates"]:
        print("Demo failed: no broken handoff or no repair candidate found.")
        return 1

    best = diagnosis["candidates"][0]
    mappings = [(best["source"], best["target"])]
    heading("3. Proposed repair (INFERRED, highest-ranked candidate)")
    print(f"Map {best['source']} -> {best['target']} ({best['reason']}, score {best['score']})")

    regressions = load_regressions(regression_path)
    result = verify(failed, mappings, regressions, baseline)
    heading(f"4. Simulate the repair on the failed run and {len(regressions)} regression runs")
    sys.stdout.write(format_verify(redact(result)))

    if out is None:
        # A fresh private file: a fixed name in the shared temp folder could be
        # a link someone else planted.
        handle, out = tempfile.mkstemp(prefix="plumbdoctor-demo-", suffix=".html")
        os.close(handle)
    write_report(
        {
            "trace_path": os.path.basename(failed_path),
            "baseline_path": os.path.basename(baseline_path),
            "diagnosis": diagnosis,
            "mapping": [{"source": s, "target": t} for s, t in mappings],
            "verify": result,
            "ai": None,
        },
        out,
    )
    heading("5. Report")
    print(f"Written to {out}")
    print(f"\nOpen the same run in the desktop app: plumbdoctor-gui \"{failed_path}\"")
    return 0 if result["passed"] else 1


COMMANDS = {
    "demo": cmd_demo,
    "import": cmd_import,
    "timeline": cmd_timeline,
    "diagnose": cmd_diagnose,
    "verify": cmd_verify,
    "report": cmd_report,
}
