"""Command-line interface for PlumbDoctor."""

import json
import sys

USAGE = """usage: plumbdoctor COMMAND TRACE [options]

Find the first broken handoff in an automation workflow run.

commands:
  import TRACE [--out PATH]                      print or write the redacted trace
  diagnose TRACE [--baseline PATH] [--format text|json]
                                                 report the first broken step (exit 1 if broken)
  verify TRACE --map SOURCE=TARGET [--map ...] [--regression PATH]
                                                 replay a mapping and check regressions

  -h, --help     show this help
  -V, --version  show the version

Desktop app: plumbdoctor-gui"""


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

    if command == "import":
        return cmd_import(argv[1:])
    elif command == "diagnose":
        return cmd_diagnose(argv[1:])
    elif command == "verify":
        return cmd_verify(argv[1:])
    else:
        print(f"error: unknown command: {command}", file=sys.stderr)
        return 2


def cmd_import(args):
    if len(args) < 1:
        print("error: missing TRACE argument", file=sys.stderr)
        return 2
    
    trace_path = args[0]
    try:
        from .trace import load_trace, dump_trace, redact_trace
    except Exception as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    
    try:
        envelope = load_trace(trace_path)
        redacted = redact_trace(envelope)
        if len(args) > 1 and args[1] == "--out":
            # --out is specified
            if len(args) < 3:
                print("error: --out requires a PATH", file=sys.stderr)
                return 2
            out_path = args[2]
            with open(out_path, "w", encoding="utf-8") as f:
                f.write(dump_trace(redacted))
        else:
            # No --out, just write via sys.stdout.write
            sys.stdout.write(dump_trace(redacted))
    except FileNotFoundError as e:
        print(f"error: file not found: {e.filename}", file=sys.stderr)
        return 2
    except json.JSONDecodeError as e:
        print(f"error: invalid JSON: {e}", file=sys.stderr)
        return 2
    except ValueError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    
    return 0


def cmd_diagnose(args):
    if len(args) < 1:
        print("error: missing TRACE argument", file=sys.stderr)
        return 2
    
    trace_path = args[0]
    baseline_path = None
    fmt = "text"
    
    # Parse arguments (skip the trace path itself)
    i = 1
    while i < len(args):
        if args[i] == "--baseline":
            if i + 1 >= len(args):
                print("error: --baseline requires a PATH", file=sys.stderr)
                return 2
            baseline_path = args[i + 1]
            i += 2
        elif args[i] == "--format":
            if i + 1 >= len(args):
                print("error: --format requires a value", file=sys.stderr)
                return 2
            fmt = args[i + 1]
            if fmt not in ["text", "json"]:
                print("error: --format must be 'text' or 'json'", file=sys.stderr)
                return 2
            i += 2
        else:
            print(f"error: unknown argument: {args[i]}", file=sys.stderr)
            return 2
    
    try:
        from .trace import load_trace
        from .diagnose import diagnose, format_diagnosis
    except Exception as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    
    try:
        failed_envelope = load_trace(trace_path)
        baseline_envelope = None
        if baseline_path:
            baseline_envelope = load_trace(baseline_path)
    except FileNotFoundError as e:
        print(f"error: file not found: {e.filename}", file=sys.stderr)
        return 2
    except json.JSONDecodeError as e:
        print(f"error: invalid JSON: {e}", file=sys.stderr)
        return 2
    except ValueError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    
    diagnosis = diagnose(failed_envelope, baseline_envelope)
    
    if fmt == "json":
        output = json.dumps(diagnosis, indent=2, ensure_ascii=False) + "\n"
        sys.stdout.write(output)
    else:
        # text format: use format_diagnosis directly
        sys.stdout.write(format_diagnosis(diagnosis))
    
    return 0 if diagnosis["ok"] else 1


def cmd_verify(args):
    # Parse: verify TRACE [--map SOURCE=TARGET ...] [--regression PATH]
    if len(args) < 1:
        print("error: missing TRACE argument", file=sys.stderr)
        return 2
    
    trace_path = args[0]
    mappings = []
    regression_path = None
    
    i = 1
    while i < len(args):
        if args[i] == "--map":
            if i + 1 >= len(args):
                print("error: --map requires SOURCE=TARGET", file=sys.stderr)
                return 2
            pair = args[i + 1]
            if pair.count("=") != 1:
                print("error: --map value must contain one =", file=sys.stderr)
                return 2
            parts = pair.split("=", 1)
            if not parts[0] or not parts[1]:
                print("error: --map value must have non-empty sides", file=sys.stderr)
                return 2
            mappings.append((parts[0], parts[1]))
            i += 2
        elif args[i] == "--regression":
            if i + 1 >= len(args):
                print("error: --regression requires a PATH", file=sys.stderr)
                return 2
            regression_path = args[i + 1]
            i += 2  # consume --regression and its PATH value
        else:
            print(f"error: unknown argument: {args[i]}", file=sys.stderr)
            return 2
    
    if len(mappings) == 0:
        print("error: --map requires at least one SOURCE=TARGET pair", file=sys.stderr)
        return 2
    
    try:
        from .trace import load_trace
        from .diagnose import diagnose
        from .repair import apply_mapping, load_regressions, format_verify, verify
    except Exception as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    
    try:
        failed_envelope = load_trace(trace_path)
    except FileNotFoundError as e:
        print(f"error: file not found: {e.filename}", file=sys.stderr)
        return 2
    except json.JSONDecodeError as e:
        print(f"error: invalid JSON: {e}", file=sys.stderr)
        return 2
    except ValueError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    
    # Apply mappings to failed trace
    mapped_failed = apply_mapping(failed_envelope, mappings)
    mapped_diagnosis = diagnose(mapped_failed)
    
    if regression_path:
        try:
            regressions = load_regressions(regression_path)
        except FileNotFoundError as e:
            print(f"error: file not found: {e.filename}", file=sys.stderr)
            return 2
        except json.JSONDecodeError as e:
            print(f"error: invalid JSON: {e}", file=sys.stderr)
            return 2
        except ValueError as e:
            print(f"error: {e}", file=sys.stderr)
            return 2
    else:
        regressions = []
    
    result = verify(failed_envelope, mappings, regressions)
    
    # Write exact format_verify output
    sys.stdout.write(format_verify(result))
    
    return 0 if result["passed"] else 1