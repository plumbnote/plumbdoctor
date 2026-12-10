"""Use PlumbDoctor from AI clients: a stdio MCP server, client setup and the packaged Claude skill.

The server is newline-delimited JSON-RPC 2.0 on stdin/stdout, standard library only. Every tool
reads local trace files and writes nothing; no AI provider is ever called.
"""

import json
import os
import shutil
import sys
import tempfile

from . import __version__
from .cli import EXAMPLES, _classify, _load, _mappings, _Usage
from .diagnose import diagnose, format_diagnosis, format_timeline
from .importers import FORMAT_LABELS
from .repair import format_verify, verify, verify_verdict
from .trace import load_document, redact

APP = "plumbdoctor"
PROTOCOL_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")  # the first is the default
SKILL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "skill", "SKILL.md")

_TRACE = {"type": "string", "description": "Path of the trace file (PlumbDoctor steps, n8n execution, "
                                           "Airflow task list or tool-call transcript)."}
_RUN = {"type": "integer", "minimum": 1, "description": "Which run, in a file with several runs (default 1)."}
_BASELINE = {"type": "string", "description": "Optional path of a run that worked, to compare against."}
_BASELINE_RUN = {"type": "integer", "minimum": 1, "description": "Which run of the baseline file (default 1)."}


def _schema(required, **properties):
    return {"type": "object", "properties": properties, "required": required, "additionalProperties": False}


TOOLS = [
    {"name": "diagnose_run",
     "description": "Find the first broken handoff in a failed automation run: the step that did not get an "
                    "input, findings labelled CONFIRMED (read from the trace) or INFERRED, and ranked mapping "
                    "candidates (SOURCE -> TARGET). Read-only; secrets are masked.",
     "inputSchema": _schema(["trace"], trace=_TRACE, run=_RUN, baseline=_BASELINE, baseline_run=_BASELINE_RUN,
                            format={"type": "string", "enum": ["text", "json"],
                                    "description": "text (default) or json."})},
    {"name": "show_timeline",
     "description": "List the steps of a run in execution order with status and duration, marking the first "
                    "broken handoff. Read-only.",
     "inputSchema": _schema(["trace"], trace=_TRACE, run=_RUN)},
    {"name": "list_examples",
     "description": "List the bundled sample traces (synthetic n8n, Airflow and tool-call runs) with their "
                    "absolute paths, so you can try the other tools with no file of your own.",
     "inputSchema": _schema([])},
    {"name": "verify_mapping",
     "description": "Simulate a field-mapping fix on recorded runs: apply SOURCE=TARGET to a copy of the failed "
                    "run (and optional older regression runs) and say whether the repair is verified. Nothing "
                    "is re-run or written.",
     "inputSchema": _schema(["trace", "mappings"], trace=_TRACE, run=_RUN, baseline=_BASELINE,
                            baseline_run=_BASELINE_RUN,
                            mappings={"type": "array", "minItems": 1, "items": {"type": "string"},
                                      "description": "Mappings as \"SOURCE=TARGET\", e.g. [\"contact_email=email\"]."},
                            regressions={"type": "array", "items": {"type": "string"},
                                         "description": "Optional paths of older runs to re-check."})},
]
_BY_NAME = {tool["name"]: tool for tool in TOOLS}
_KINDS = {"string": str, "integer": int, "array": list}


def check(arguments, schema):
    """Why arguments do not fit a tool's inputSchema, or None. Covers only what TOOLS use."""
    if not isinstance(arguments, dict):
        return "arguments must be an object"
    properties = schema["properties"]
    for key in schema["required"]:
        if key not in arguments:
            return f"missing required argument {key!r}"
    for key, value in arguments.items():
        spec = properties.get(key)
        if spec is None:
            return f"unknown argument {key!r} (allowed: {', '.join(properties) or 'none'})"
        if isinstance(value, bool) or not isinstance(value, _KINDS[spec["type"]]):
            return f"{key} must be of type {spec['type']}"
        if "enum" in spec and value not in spec["enum"]:
            return f"{key} must be one of {json.dumps(spec['enum'])}"
        if "minimum" in spec and value < spec["minimum"]:
            return f"{key} must be at least {spec['minimum']}"
        if spec["type"] == "array":
            if len(value) < spec.get("minItems", 0):
                return f"{key} must have at least {spec['minItems']} item(s)"
            if not all(isinstance(item, str) for item in value):
                return f"{key} must be a list of strings"
    return None


def _file(path):
    """A path argument resolved to an existing file; anything else is the caller's error."""
    full = os.path.abspath(os.path.expanduser(path))
    if not os.path.isfile(full):
        raise _Usage(f"file not found: {full}" if not os.path.exists(full) else f"{full} is not a file")
    return full


def _run(args):
    baseline = _load(_file(args["baseline"]), args.get("baseline_run")) if "baseline" in args else None
    if "baseline_run" in args and baseline is None:
        raise _Usage("baseline_run needs baseline")
    return _load(_file(args["trace"]), args.get("run")), baseline


def tool_diagnose_run(args):
    failed, baseline = _run(args)
    shown = redact(diagnose(failed, baseline))  # step names and errors come from the trace
    if args.get("format") == "json":
        return json.dumps(shown, indent=2, ensure_ascii=False)
    return format_diagnosis(shown)


def tool_show_timeline(args):
    envelope = _load(_file(args["trace"]), args.get("run"))
    return redact(format_timeline(envelope, diagnose(envelope)))


def tool_list_examples(args):
    examples = []
    for name in sorted(n for n in os.listdir(EXAMPLES) if n.endswith(".json")):
        runs = load_document(os.path.join(EXAMPLES, name))
        examples.append({"path": os.path.join(EXAMPLES, name),
                         "format": FORMAT_LABELS.get(runs[0].get("source"), "PlumbDoctor steps"),
                         "runs": len(runs), "failed": name.endswith("-failed.json")})
    return json.dumps(examples, indent=2)


def tool_verify_mapping(args):
    failed, baseline = _run(args)
    try:
        mappings = _mappings(args["mappings"])
    except _Usage:
        raise _Usage("each mapping must be \"SOURCE=TARGET\", e.g. \"contact_email=email\"") from None
    regressions = [run for path in args.get("regressions", []) for run in load_document(_file(path))]
    result = verify(failed, mappings, regressions, baseline)
    lines = [f"Warning: SOURCE {source!r} does not occur in any step of the trace" for source, _ in mappings
             if not any(source in step.get("inputs", {}) for step in failed["steps"])]
    return f"Verdict: {verify_verdict(result)}\n" + "\n".join(lines + [format_verify(redact(result))])


HANDLERS = {"diagnose_run": tool_diagnose_run, "show_timeline": tool_show_timeline,
            "list_examples": tool_list_examples, "verify_mapping": tool_verify_mapping}


def call_tool(name, arguments):
    """Run one tool; every failure becomes an isError result, never an exception."""
    problem = check(arguments, _BY_NAME[name]["inputSchema"])
    if problem:
        return _result(f"Invalid arguments: {problem}", True)
    try:
        return _result(HANDLERS[name](arguments), False)
    except Exception as e:  # one bad file must not end the client's session
        code, message = _classify(e)
        if code == 3:
            print(f"{APP}: internal error in {name}: {e!r}", file=sys.stderr)
        return _result(message, True)


def handle(message):
    """The answer to one JSON-RPC message, or None for notifications and responses."""
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0" or not isinstance(message.get("method"), str):
        if isinstance(message, dict) and "method" not in message and ("result" in message or "error" in message):
            return None  # a response from the client
        return _error(None, -32600, "Invalid request")
    if "id" not in message:
        return None  # notifications/initialized, notifications/cancelled, ...
    ident, method, params = message["id"], message["method"], message.get("params") or {}
    if not isinstance(params, dict):
        return _error(ident, -32602, "params must be an object")
    if method == "initialize":
        wanted = params.get("protocolVersion")
        return _ok(ident, {"protocolVersion": wanted if wanted in PROTOCOL_VERSIONS else PROTOCOL_VERSIONS[0],
                           "capabilities": {"tools": {}}, "serverInfo": {"name": APP, "version": __version__}})
    if method == "ping":
        return _ok(ident, {})
    if method == "tools/list":
        return _ok(ident, {"tools": TOOLS})
    if method == "tools/call":
        name = params.get("name")
        if name not in HANDLERS:
            return _error(ident, -32602, f"Unknown tool: {name!r}")
        return _ok(ident, call_tool(name, params.get("arguments") or {}))
    return _error(ident, -32601, f"Method not found: {method}")


def serve(stdin, stdout):
    """Answer newline-delimited JSON-RPC from stdin until it closes. Only JSON-RPC goes to stdout."""
    for line in stdin:
        if not line.strip():
            continue
        try:
            message = json.loads(line)
        except (ValueError, RecursionError):
            answer = _error(None, -32700, "Parse error")
        else:
            try:
                answer = handle(message)
            except Exception as e:  # a bug must not end the session
                print(f"{APP}: internal error: {e!r}", file=sys.stderr)
                answer = _error(message.get("id") if isinstance(message, dict) else None, -32603, "Internal error")
        if answer is not None:
            stdout.write(json.dumps(answer).encode("utf-8") + b"\n")
            stdout.flush()


def _result(text, is_error):
    return {"content": [{"type": "text", "text": text}], "isError": is_error}


def _ok(ident, result):
    return {"jsonrpc": "2.0", "id": ident, "result": result}


def _error(ident, code, message):
    return {"jsonrpc": "2.0", "id": ident, "error": {"code": code, "message": message}}


# --- client setup ---------------------------------------------------------------------------------

def launch():
    """(command, args) that start this server. Clients start it without the shell PATH: absolute Python."""
    if getattr(sys, "frozen", False):  # the PyInstaller build: the exe takes the command directly
        return sys.executable, ["mcp"]
    return sys.executable, ["-m", APP, "mcp"]


def _claude_desktop_path():
    if sys.platform == "win32":
        return os.path.join(os.environ.get("APPDATA") or os.path.expanduser(r"~\AppData\Roaming"),
                            "Claude", "claude_desktop_config.json")
    if sys.platform == "darwin":
        return os.path.expanduser("~/Library/Application Support/Claude/claude_desktop_config.json")
    return os.path.expanduser("~/.config/Claude/claude_desktop_config.json")


# client -> (display name, config file to write or None to print a command/snippet)
CLIENTS = {
    "claude-desktop": ("Claude Desktop", _claude_desktop_path),
    "cursor": ("Cursor", lambda: os.path.expanduser(os.path.join("~", ".cursor", "mcp.json"))),
    "gemini": ("Gemini CLI", lambda: os.path.expanduser(os.path.join("~", ".gemini", "settings.json"))),
    "claude-code": ("Claude Code", None),
    "codex": ("Codex CLI", None),
    "opencode": ("OpenCode", None),
    "vscode": ("VS Code", None),
}


def _quote(arg):
    return f'"{arg}"' if any(c in arg for c in ' "\'&()') else arg


def instructions(client):
    """What to run or paste for a client that this command does not write to."""
    command, args = launch()
    line = " ".join(_quote(a) for a in [command, *args])
    if client == "claude-code":
        return f"claude mcp add --scope user {APP} -- {line}"
    if client in ("codex", "opencode"):
        return f"{client} mcp add {APP} -- {line}"
    snippet = {"servers": {APP: {"type": "stdio", "command": command, "args": args}}}
    return "Add to .vscode/mcp.json in your project:\n" + json.dumps(snippet, indent=2)


def _entry():
    command, args = launch()
    return {"command": command, "args": args}


def _atomic_write(path, text):
    """Write text to path via a temp file in the same folder, after copying an existing file to .bak."""
    folder = os.path.dirname(path)
    os.makedirs(folder, exist_ok=True)
    if os.path.exists(path):
        shutil.copyfile(path, path + ".bak")
    handle, temp = tempfile.mkstemp(dir=folder, prefix=".plumbdoctor-", suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        os.replace(temp, path)
    except BaseException:
        os.unlink(temp)
        raise


def write_config(path):
    """Merge this server into mcpServers of a JSON config, keeping everything else. Returns the new text."""
    config, old = {}, None
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8-sig") as f:
                old = f.read()
            config = json.loads(old)
        except (ValueError, UnicodeDecodeError):
            raise _Usage(f"{path} is not valid JSON; fix or move it, then run this again (nothing was changed)") from None
        if not isinstance(config, dict) or not isinstance(config.setdefault("mcpServers", {}), dict):
            raise _Usage(f"{path} has no mcpServers object; fix it by hand, then run this again "
                         "(nothing was changed)")
    config.setdefault("mcpServers", {})[APP] = _entry()
    text = json.dumps(config, indent=2, ensure_ascii=False) + "\n"
    if text != old:  # a second run leaves the file (and its .bak) alone
        _atomic_write(path, text)
    return text


def setup(args):
    """mcp setup [--client NAME] [--print]. Without --client: show every client and change nothing."""
    printing = "--print" in args
    rest = [a for a in args if a != "--print"]
    if not rest:
        print(f"Connect {APP} to an AI client with one of:\n")
        for client, (label, path) in CLIENTS.items():
            what = (f"writes {path()}" if path else
                    "prints the .vscode/mcp.json snippet" if client == "vscode" else "prints the command to run")
            print(f"  {APP} mcp setup --client {client:<15} {label}: {what}")
        print("\nAdd --print to see the JSON without writing anything.")
        return 0
    if len(rest) != 2 or rest[0] != "--client":
        raise _Usage("usage: plumbdoctor mcp setup [--client CLIENT] [--print]")
    client = rest[1]
    if client not in CLIENTS:
        raise _Usage(f"unknown client {client!r}: use one of {', '.join(CLIENTS)}")
    label, path = CLIENTS[client]
    if path is None:
        print(instructions(client))
        return 0
    if printing:
        print(json.dumps({"mcpServers": {APP: _entry()}}, indent=2))
        return 0
    write_config(path())
    print(f"Wrote the {APP} server to {path()}\nRestart {label} to load it.")
    return 0


# --- skill ---------------------------------------------------------------------------------------

def skill(args):
    """skill install | skill path."""
    if args == ["path"]:
        print(SKILL)
        return 0
    if args != ["install"]:
        raise _Usage("usage: plumbdoctor skill install | plumbdoctor skill path")
    target = os.path.expanduser(os.path.join("~", ".claude", "skills", APP, "SKILL.md"))
    with open(SKILL, encoding="utf-8") as f:
        text = f.read()
    old = None
    if os.path.exists(target):
        with open(target, encoding="utf-8") as f:
            old = f.read()
    if text != old:
        _atomic_write(target, text)
    print(f"Installed the {APP} skill to {target}\nClaude Code picks it up in its next session.")
    return 0


def command(args):
    """plumbdoctor mcp [setup ...]."""
    if not args:
        serve(sys.stdin.buffer, sys.stdout.buffer)
        return 0
    if args[0] == "setup":
        return setup(args[1:])
    raise _Usage("usage: plumbdoctor mcp | plumbdoctor mcp setup [--client CLIENT] [--print]")
