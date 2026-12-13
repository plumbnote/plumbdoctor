"""Command-line interface for PlumbDoctor."""

import difflib
import errno
import json
import os
import sys
import tempfile
import traceback
from importlib.util import find_spec

from .diagnose import diagnose, format_diagnosis, format_timeline
from .importers import FORMAT_LABELS
from .repair import format_verify, verify
from .report import FORMATS, format_for, render_report, write_report
from .trace import (
    EmptyTraceError, check_steps, dump_trace, load_document, redact, redact_trace,
)

USAGE = """usage: plumbdoctor COMMAND TRACE [options]

Find the first broken handoff in an automation workflow run.

commands:
  demo [--out PATH]                              run the bundled broken n8n example end to end
  examples                                       list the bundled sample traces, with commands to try
  import TRACE [--out PATH]                      print or write the redacted trace
  timeline TRACE                                 list the steps in execution order
  diagnose TRACE [--baseline PATH] [--format text|json|markdown|html|junit] [--out PATH]
                                                 report the first broken step (JUnit: one test
                                                 case per finding)
  verify TRACE --map SOURCE=TARGET [--map ...] [--baseline PATH] [--regression PATH ...]
                                                 simulate a mapping on recorded runs (exit 1 if rejected or not verified)
  report TRACE --out PATH [--format json|markdown|html|junit] [--baseline PATH]
         [--map SOURCE=TARGET ...] [--regression PATH ...]
                                                 write a report; without --format the extension
                                                 picks it: .json, .md, .html or .xml (JUnit)
  guide [TOUR]                                   step-by-step tours of the app (no TOUR: list them)
  mcp                                            run the MCP server (stdio) for Claude, Cursor, VS Code, ...
  mcp setup [--client CLIENT] [--print]          connect an AI client: claude-desktop, cursor, gemini,
                                                 claude-code, codex, opencode, vscode (no --client: list them)
  skill install | skill path                     install the Claude skill to ~/.claude/skills, or show its file

TRACE is a PlumbDoctor step file (.json/.jsonl), an n8n execution, an Airflow
task-instance list, or an OpenAI-style tool-call transcript. In a file with
several runs, --run N picks one and --baseline-run N picks the baseline run
(default 1).

Regression runs: a mapping only adds fields, so a regression run fails only
when it stays broken or conflicts with the mapping.

exit codes (shared by all Plumb apps):
  0    success: no broken handoff / repair verified
  1    the check ran and found something: broken handoff / repair rejected, or not
       verified because some regression runs could not be checked
  2    usage or input error: wrong command line, or a bad, missing, unreadable,
       empty (no steps) or corrupt file (the message says which)
  3    runtime error you did not cause: a write failed (disk full, ...) or an
       unexpected internal error
  130  interrupted (Ctrl-C)

examples:
  plumbdoctor demo                               see the whole journey first, no files needed
  plumbdoctor examples                           sample n8n, Airflow and tool-call traces to try
  plumbdoctor diagnose run.json                  find the first broken step (exit 1 if broken)
  plumbdoctor diagnose run.json --baseline good.json
                                                 compare with a run that worked
  plumbdoctor verify run.json --map contact_email=email --regression older-runs.json
                                                 check a fix on the failed run and older runs
  plumbdoctor report run.json --map contact_email=email --out report.html
  plumbdoctor diagnose run.json --format junit --out junit.xml
                                                 one JUnit test case per finding, for CI
  plumbdoctor mcp setup --client claude-desktop  use PlumbDoctor from Claude Desktop

Nothing is sent anywhere and no workflow is re-run: verify applies the mapping
to a copy of the recorded step inputs.

  -h, --help     show this help
  -V, --version  show the version
  --debug        show the traceback behind an error (or set PLUMB_DEBUG=1)

Desktop app: plumbdoctor-gui"""

EXAMPLES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "examples")


_TRY_EXAMPLES = "'plumbdoctor examples' lists sample traces to try"


class _Usage(Exception):
    """A command line the user has to fix. Exit code 2."""


class _RuntimeFailure(Exception):
    """A failure the user did not cause directly (I/O). Exit code 3."""


def _options(args, spec, trace=True):
    """Split args into (TRACE, {option: [values]}). spec maps option -> what it needs."""
    path = None
    if trace:
        if not args or args[0].startswith("--"):
            raise _Usage("missing TRACE argument: give the path of a run export "
                         f"(no trace yet? {_TRY_EXAMPLES})")
        path, args = args[0], args[1:]
    values = {name: [] for name in spec}
    for i in range(0, len(args), 2):
        if args[i] not in spec:
            raise _Usage(f"unknown argument: {args[i]} (see 'plumbdoctor --help')")
        if i + 1 >= len(args):
            raise _Usage(f"{args[i]} requires {spec[args[i]]}")
        values[args[i]].append(args[i + 1])
    return path, values


def _one(opts, name, default=None):
    """The value of an option that may be given at most once."""
    values = opts[name]
    if len(values) > 1:
        raise _Usage(f"{name} given more than once")
    return values[0] if values else default


def _load(path, run=None, flag="--run"):
    """One run of a trace file. run is the 1-based --run value, or None."""
    if os.path.isdir(path):
        raise _Usage(f"{path} is a folder, not a trace file")
    runs = load_document(path, require_steps=False)  # an empty run 2 must not block run 3
    try:
        index = int(run or 1)
    except ValueError:
        raise _Usage(f"{flag} requires a number") from None
    if not 1 <= index <= len(runs):
        raise _Usage(f"{flag} must be between 1 and {len(runs)} for this file")
    check_steps(runs[index - 1], index, len(runs))
    return runs[index - 1]


def _baseline(opts):
    path = _one(opts, "--baseline")
    run = _one(opts, "--baseline-run")
    if run is not None and path is None:
        raise _Usage("--baseline-run needs --baseline")
    return _load(path, run, "--baseline-run") if path else None


def _write(out, write):
    """Run write(); a failure names the output file, not an input."""
    try:
        write()
    except PermissionError as e:
        if os.path.isdir(out):  # Windows reports a folder as --out as access denied
            raise _Usage(f"cannot write {out}: it is a folder") from None
        # Access denied is the environment (permissions, a locked file), not the command line.
        raise _RuntimeFailure(f"cannot write {out}: {e.strerror}") from None
    except (FileNotFoundError, IsADirectoryError, NotADirectoryError) as e:
        # The --out path itself is wrong: the user can fix it.
        reason = "the folder does not exist" if isinstance(e, FileNotFoundError) else e.strerror
        raise _Usage(f"cannot write {out}: {reason}") from None
    except OSError as e:
        if e.errno in (errno.EINVAL, errno.ENAMETOOLONG) and e.filename is not None:
            # A name the OS refuses ("rep?.json" on Windows): the user can fix it.
            raise _Usage(f"cannot write {out}: {e.strerror}") from None
        # disk full, device error, ...
        raise _RuntimeFailure(f"cannot write {out}: {e.strerror or e}") from None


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


def _warn_unknown_sources(envelope, mappings):
    for source, _target in mappings:
        if not any(source in step.get("inputs", {}) for step in envelope["steps"]):
            print(f"warning: SOURCE '{source}' does not occur in any step of the trace",
                  file=sys.stderr)


def _regressions(paths):
    return [run for path in paths for run in load_document(path)]


def _classify(e):
    """(exit code, one-line message) for an error that ended a command."""
    if isinstance(e, (_Usage, EmptyTraceError)):
        return 2, str(e)
    if isinstance(e, _RuntimeFailure):
        return 3, str(e)
    if isinstance(e, FileNotFoundError):
        return 2, f"file not found: {e.filename} (check the path; {_TRY_EXAMPLES})"
    if isinstance(e, OSError) and e.filename is not None:
        return 2, f"cannot open {e.filename}: {e.strerror}"
    if isinstance(e, json.JSONDecodeError):
        return 2, f"invalid JSON: {e}"
    if isinstance(e, UnicodeDecodeError):
        return 2, "trace is not UTF-8 text"
    if isinstance(e, ValueError):  # the loaders' "this file is wrong" errors
        return 2, str(e)
    return 3, (f"unexpected internal error: {type(e).__name__}: {e} "
               "(run with --debug or PLUMB_DEBUG=1 for the traceback)")


def main(argv=None):
    """Run one command and return its exit code (see USAGE). Never raises."""
    if argv is None:
        argv = sys.argv[1:]
    debug = "--debug" in argv or os.environ.get("PLUMB_DEBUG", "") not in ("", "0")
    argv = [arg for arg in argv if arg != "--debug"]
    try:
        code = _run(argv, debug)
        sys.stdout.flush()  # a closed pipe shows here, not at interpreter exit
        return code
    except KeyboardInterrupt:
        print("interrupted", file=sys.stderr)
        return 130
    except OSError as e:
        if not _pipe_closed(e):
            print(f"plumbdoctor: error: cannot write the output: {e}", file=sys.stderr)
            return 3
        # Whoever read our output went away (| head). Point stdout at devnull
        # so the interpreter's final flush does not fail again.
        devnull = os.open(os.devnull, os.O_WRONLY)
        os.dup2(devnull, sys.stdout.fileno())
        return 3


def _pipe_closed(e):
    """True when stdout's reader went away. Windows reports EINVAL, not EPIPE."""
    return isinstance(e, BrokenPipeError) or (
        isinstance(e, OSError) and e.filename is None and e.errno in (errno.EPIPE, errno.EINVAL))


def _run(argv, debug):
    if not argv:
        print("plumbdoctor: error: no command given", file=sys.stderr)
        print(USAGE, file=sys.stderr)
        return 2

    command = argv[0]
    if command == "help" or "-h" in argv or "--help" in argv:
        print(USAGE)
        return 0
    if command in ("-V", "--version"):
        from . import __version__
        print(f"plumbdoctor {__version__}")
        return 0

    handler = COMMANDS.get(command)
    if handler is None:
        close = difflib.get_close_matches(command, COMMANDS, n=1)
        hint = f"did you mean '{close[0]}'? " if close else ""
        print(f"plumbdoctor: error: unknown command: {command} ({hint}see 'plumbdoctor --help')",
              file=sys.stderr)
        return 2

    # Trace files are untrusted input: every way they can be bad ends here as
    # one line on stderr and exit 2; anything else is exit 3. No traceback
    # unless --debug or PLUMB_DEBUG=1.
    try:
        return handler(argv[1:])
    except Exception as e:
        if _pipe_closed(e):
            raise
        code, message = _classify(e)
        if debug:
            traceback.print_exc()
        print(f"plumbdoctor: error: {message}", file=sys.stderr)
        return code


def cmd_import(args):
    path, opts = _options(args, {"--out": "a PATH", "--run": "a number"})
    text = dump_trace(redact_trace(_load(path, _one(opts, "--run"))))
    out = _one(opts, "--out")
    if out is None:
        sys.stdout.write(text)
    else:
        def write():
            with open(_output(out, path), "w", encoding="utf-8") as f:
                f.write(text)
        _write(out, write)
    return 0


def cmd_timeline(args):
    path, opts = _options(args, {"--run": "a number"})
    envelope = _load(path, _one(opts, "--run"))
    sys.stdout.write(redact(format_timeline(envelope, diagnose(envelope))))
    return 0


_DIAGNOSE_FORMATS = ("text", "json", "markdown", "html", "junit")


def cmd_diagnose(args):
    path, opts = _options(args, {
        "--baseline": "a PATH", "--baseline-run": "a number",
        "--format": "a value", "--run": "a number", "--out": "a PATH",
    })
    out = _one(opts, "--out")
    fmt = _one(opts, "--format") or (out and format_for(out)) or "text"
    if fmt not in _DIAGNOSE_FORMATS:
        raise _Usage(f"--format must be one of: {', '.join(_DIAGNOSE_FORMATS)}")
    if out is not None:
        _output(out, path, _one(opts, "--baseline"))
    diagnosis = diagnose(_load(path, _one(opts, "--run")), _baseline(opts))
    # Step names and error text come from the trace: mask secrets before printing.
    shown = redact(diagnosis)
    if fmt == "json":
        text = json.dumps(shown, indent=2, ensure_ascii=False) + "\n"
    elif fmt == "text":
        text = format_diagnosis(shown)
    else:
        text = render_report({"trace_path": path, "baseline_path": _one(opts, "--baseline") or "",
                              "diagnosis": diagnosis, "mapping": [], "verify": None, "ai": None}, fmt)
    if out is None:
        sys.stdout.write(text)
    else:
        def write():
            with open(out, "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
        _write(out, write)
        print(f"Diagnosis written to {out}", file=sys.stderr)
    return 0 if diagnosis["ok"] else 1


def _inputs(path, opts):
    """(failed run, baseline run or None, regression runs): every file loaded once."""
    return _load(path, _one(opts, "--run")), _baseline(opts), _regressions(opts["--regression"])


def _verify(failed, baseline, regressions, opts):
    mappings = _mappings(opts["--map"])
    _warn_unknown_sources(failed, mappings)  # after every file loaded: one error line, no warning
    return verify(failed, mappings, regressions, baseline)


_VERIFY_OPTIONS = {
    "--map": "SOURCE=TARGET",
    "--regression": "a PATH",
    "--baseline": "a PATH",
    "--baseline-run": "a number",
    "--run": "a number",
}


def cmd_verify(args):
    path, opts = _options(args, _VERIFY_OPTIONS)
    if not opts["--map"]:
        raise _Usage("--map requires at least one SOURCE=TARGET pair")
    result = _verify(*_inputs(path, opts), opts)
    sys.stdout.write(format_verify(redact(result)))
    return 0 if result["passed"] else 1


def cmd_report(args):
    path, opts = _options(args, dict(_VERIFY_OPTIONS, **{"--out": "a PATH", "--format": "a value"}))
    out = _one(opts, "--out")
    if out is None:
        raise _Usage("report requires --out PATH")
    fmt = _one(opts, "--format")
    if fmt is not None and fmt not in FORMATS:
        raise _Usage(f"--format must be one of: {', '.join(FORMATS)}")
    if opts["--regression"] and not opts["--map"]:
        raise _Usage("--regression needs --map SOURCE=TARGET: regression runs check a mapping")
    baseline_path = _one(opts, "--baseline")
    _output(out, path, baseline_path, *opts["--regression"])
    failed, baseline, regressions = _inputs(path, opts)
    payload = {
        "trace_path": path,
        "baseline_path": baseline_path or "",
        "diagnosis": diagnose(failed, baseline),
        "mapping": [{"source": s, "target": t} for s, t in _mappings(opts["--map"])],
        "verify": _verify(failed, baseline, regressions, opts) if opts["--map"] else None,
        "ai": None,
    }
    _write(out, lambda: write_report(payload, out, fmt))
    print(f"Report written to {out}")
    return 0


def cmd_demo(args):
    """The whole journey on the bundled example: import, diagnose, repair, verify, report."""
    _, opts = _options(args, {"--out": "a PATH"}, trace=False)
    out = _one(opts, "--out")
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
    sys.stdout.write(redact(format_timeline(failed, first_diagnosis)))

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

    regressions = load_document(regression_path)
    result = verify(failed, mappings, regressions, baseline)
    heading(f"4. Simulate the repair on the failed run and {len(regressions)} regression runs")
    sys.stdout.write(format_verify(redact(result)))

    if out is None:
        # A fresh private file: a fixed name in the shared temp folder could be
        # a link someone else planted.
        handle, out = tempfile.mkstemp(prefix="plumbdoctor-demo-", suffix=".html")
        os.close(handle)
    payload = {
        "trace_path": os.path.basename(failed_path),
        "baseline_path": os.path.basename(baseline_path),
        "diagnosis": diagnosis,
        "mapping": [{"source": s, "target": t} for s, t in mappings],
        "verify": result,
        "ai": None,
    }
    _write(out, lambda: write_report(payload, out))
    heading("5. Report")
    print(f"Written to {out}")
    if find_spec("PySide6") is not None:
        print(f"\nOpen the same run in the desktop app: plumbdoctor-gui \"{failed_path}\"")
    else:
        print("\nThe desktop app needs the gui extra: pip install "
              '"plumbdoctor[gui] @ git+https://github.com/plumbnote/plumbdoctor"')
    print("Next: 'plumbdoctor examples' for n8n, Airflow and tool-call samples, "
          "or 'plumbdoctor diagnose YOUR-RUN.json'.")
    return 0 if result["passed"] else 1


def cmd_examples(args):
    """List the bundled sample traces with a command to try on each."""
    _options(args, {}, trace=False)
    names = sorted(n for n in os.listdir(EXAMPLES) if n.endswith(".json"))
    print("Bundled sample traces (synthetic data, nothing leaves this machine):\n")
    width = max(map(len, names))
    for name in names:
        runs = load_document(os.path.join(EXAMPLES, name))
        label = FORMAT_LABELS.get(runs[0].get("source"), "PlumbDoctor steps")
        count = f"{len(runs)} runs" if len(runs) > 1 else "1 run"
        print(f"  {name:<{width}}  {label}, {count}")
    print(f"\nFolder: {EXAMPLES}\n\nTry:")
    for name in names:
        if name.endswith("-failed.json"):
            print(f'  plumbdoctor diagnose "{os.path.join(EXAMPLES, name)}"')
    print("  plumbdoctor demo   (the n8n run end to end: diagnose, repair, verify, report)")
    return 0


def cmd_guide(args):
    """guide [TOUR]: the same step-by-step tours as the desktop app's ? key."""
    from .guide import TOURS, overview, tour_text
    if not args:
        sys.stdout.write(overview())
        return 0
    if len(args) != 1 or args[0] not in TOURS:
        raise _Usage(f"unknown tour: {' '.join(args)} (tours: {', '.join(TOURS)})")
    sys.stdout.write(tour_text(args[0]))
    return 0


def cmd_mcp(args):
    from .mcp import command
    return command(args)


def cmd_skill(args):
    from .mcp import skill
    return skill(args)


COMMANDS = {
    "demo": cmd_demo,
    "examples": cmd_examples,
    "import": cmd_import,
    "timeline": cmd_timeline,
    "diagnose": cmd_diagnose,
    "verify": cmd_verify,
    "report": cmd_report,
    "guide": cmd_guide,
    "mcp": cmd_mcp,
    "skill": cmd_skill,
}
