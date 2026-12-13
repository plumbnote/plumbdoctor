"""Use PlumbDoctor from AI clients: a stdio MCP server, client setup and the packaged Claude skill.

The server is newline-delimited JSON-RPC 2.0 on stdin/stdout, standard library only. Every tool
reads local trace files and writes nothing; no AI provider is ever called. Beside the tools it
serves resources (the guide, the agent workflow, the trace JSON Schema and the bundled examples),
prompts for the common jobs, and get_reference for clients that only support tools.
"""

import json
import os
import shutil
import sys
import tempfile

from . import __version__
from .cli import EXAMPLES, _classify, _load, _mappings, _Usage
from .diagnose import diagnose, format_diagnosis, format_timeline
from .guide import full_text
from .importers import FORMAT_LABELS
from .repair import format_verify, verify, verify_verdict
from .trace import load_document, redact

APP = "plumbdoctor"
PROTOCOL_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")  # the first is the default
SKILL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "skill", "SKILL.md")
TRACE_SCHEMA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "reference", "trace.schema.json")
INSTRUCTIONS = (
    "PlumbDoctor finds the first broken handoff in a failed automation run (n8n execution, Airflow "
    "task list, agent tool-call transcript or PlumbDoctor steps) and checks a field-mapping fix on "
    "recorded runs. Typical flow: diagnose_run (with a baseline run that worked, if there is one), "
    "take the top INFERRED candidate, verify_mapping with any older runs, then report the verdict "
    "and which findings are CONFIRMED vs INFERRED. No file yet? list_examples. Trace format and "
    "workflow: the plumbdoctor:// resources, or get_reference if resources are unavailable. "
    "Everything is local and read-only; nothing is re-run or sent anywhere."
)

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
    {"name": "get_reference",
     "description": "Read PlumbDoctor reference material as text: the step-by-step guide, the agent workflow, "
                    "the trace JSON Schema, or a bundled example trace (pass its file name from list_examples). "
                    "Same content as the plumbdoctor:// resources, for clients that only support tools.",
     "inputSchema": _schema(["topic"],
                            topic={"type": "string", "enum": ["guide", "workflow", "trace-schema", "example"],
                                   "description": "What to read."},
                            example={"type": "string",
                                     "description": "With topic example: a file name such as "
                                                    "n8n-crm-sync-failed.json."})},
]
for _tool in TOOLS:  # every tool only reads local files
    _tool["annotations"] = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
                            "openWorldHint": False}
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


# --- reference: resources, get_reference and prompts ----------------------------------------------

def _example_names():
    return sorted(n for n in os.listdir(EXAMPLES) if n.endswith(".json"))


def _read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


# topic -> (uri, title, mimeType, reader)
REFERENCES = {
    "guide": ("plumbdoctor://docs/guide", "PlumbDoctor guide: step-by-step tours", "text/markdown",
              full_text),
    "workflow": ("plumbdoctor://docs/workflow", "How an agent should use PlumbDoctor", "text/markdown",
                 lambda: _read(SKILL)),
    "trace-schema": ("plumbdoctor://schema/trace", "PlumbDoctor trace JSON Schema", "application/schema+json",
                     lambda: _read(TRACE_SCHEMA)),
}
_EXAMPLE_URI = "plumbdoctor://examples/"


def reference(topic, example=None):
    """(mimeType, text) of one reference topic. Raises _Usage for an unknown example."""
    if topic != "example":
        _uri, _title, mime, reader = REFERENCES[topic]
        return mime, reader()
    if example not in _example_names():  # also refuses paths: only bundled names are served
        raise _Usage(f"no example named {example!r}: use a file name from list_examples "
                     f"({', '.join(_example_names())})" if example else
                     "pass example: a file name from list_examples")
    return "application/json", _read(os.path.join(EXAMPLES, example))


def tool_get_reference(args):
    return reference(args["topic"], args.get("example"))[1]


def list_resources():
    resources = [{"uri": uri, "name": topic, "title": title, "mimeType": mime}
                 for topic, (uri, title, mime, _reader) in REFERENCES.items()]
    resources += [{"uri": _EXAMPLE_URI + name, "name": name, "title": f"Example trace {name}",
                   "mimeType": "application/json"} for name in _example_names()]
    return resources


def read_resource(uri):
    """The resources/read result for uri, or None when no such resource exists."""
    for topic, (known, *_rest) in REFERENCES.items():
        if uri == known:
            mime, text = reference(topic)
            return {"contents": [{"uri": uri, "mimeType": mime, "text": text}]}
    if isinstance(uri, str) and uri.startswith(_EXAMPLE_URI):
        name = uri[len(_EXAMPLE_URI):]
        if name in _example_names():
            mime, text = reference("example", name)
            return {"contents": [{"uri": uri, "mimeType": mime, "text": text}]}
    return None


# name -> (title, description, [(argument, description, required)], body(arguments))
PROMPTS = {
    "diagnose_failed_run": (
        "Diagnose a failed run",
        "Find the first broken handoff in a failed run and check the most likely fix.",
        [("trace", "Path of the failed run's export", True),
         ("baseline", "Optional path of a run that worked", False)],
        lambda a: (
            f"Diagnose the failed automation run in {a['trace']}"
            + (f", using {a['baseline']} as the baseline run that worked" if a.get("baseline") else "")
            + ".\n1. Call diagnose_run" + (" with the baseline" if a.get("baseline") else "")
            + ". Tell me the first broken step and the missing input, separating CONFIRMED findings "
              "from INFERRED ones.\n2. Take the highest-ranked candidate and call verify_mapping with it.\n"
              "3. Recommend the mapping only if the verdict is verified, and say that it is a simulation on "
              "recorded inputs, not a re-run. Do not change or re-run my workflow.")),
    "check_a_fix": (
        "Check a mapping fix",
        "Simulate a SOURCE=TARGET mapping on the failed run and older runs before changing the workflow.",
        [("trace", "Path of the failed run's export", True),
         ("mapping", "The mapping as SOURCE=TARGET, e.g. contact_email=email", True),
         ("regressions", "Optional path of a file with older runs to re-check", False)],
        lambda a: (
            f"Check whether mapping {a['mapping']} repairs the failed run in {a['trace']}"
            + (f" without breaking the older runs in {a['regressions']}" if a.get("regressions") else "")
            + ".\nCall verify_mapping and report the verdict line, which runs pass or fail, and anything "
              "not checked. If it is not verified, call diagnose_run and suggest the next candidate.")),
    "try_an_example": (
        "Try PlumbDoctor on an example",
        "Walk through a bundled failed n8n run: no file of your own needed.",
        [],
        lambda a: (
            "Show me how PlumbDoctor works on a bundled example.\n1. Call list_examples and pick the n8n "
            "run marked failed, with the n8n ok run as the baseline.\n2. Call show_timeline, then diagnose_run "
            "with the baseline.\n3. Call verify_mapping with the top candidate and the n8n regressions file.\n"
            "4. Explain each result in plain language.")),
}


def list_prompts():
    return [{"name": name, "title": title, "description": description,
             "arguments": [{"name": arg, "description": text, "required": required}
                           for arg, text, required in args]}
            for name, (title, description, args, _body) in PROMPTS.items()]


def get_prompt(ident, params):
    name = params.get("name")
    if name not in PROMPTS:
        return _error(ident, -32602, f"Unknown prompt: {name!r}")
    title, description, args, body = PROMPTS[name]
    given = params.get("arguments") or {}
    if not isinstance(given, dict) or not all(isinstance(v, str) for v in given.values()):
        return _error(ident, -32602, "arguments must be an object of strings")
    missing = [arg for arg, _text, required in args if required and not given.get(arg)]
    if missing:
        return _error(ident, -32602, f"missing required argument(s): {', '.join(missing)}")
    return _ok(ident, {"description": description,
                       "messages": [{"role": "user", "content": {"type": "text", "text": body(given)}}]})


HANDLERS = {"diagnose_run": tool_diagnose_run, "show_timeline": tool_show_timeline,
            "list_examples": tool_list_examples, "verify_mapping": tool_verify_mapping,
            "get_reference": tool_get_reference}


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
                           "capabilities": {"tools": {}, "resources": {}, "prompts": {}},
                           "serverInfo": {"name": APP, "title": "PlumbDoctor", "version": __version__},
                           "instructions": INSTRUCTIONS})
    if method == "ping":
        return _ok(ident, {})
    if method == "tools/list":
        return _ok(ident, {"tools": TOOLS})
    if method == "tools/call":
        name = params.get("name")
        if name not in HANDLERS:
            return _error(ident, -32602, f"Unknown tool: {name!r}")
        return _ok(ident, call_tool(name, params.get("arguments") or {}))
    if method == "resources/list":
        return _ok(ident, {"resources": list_resources()})
    if method == "resources/templates/list":
        return _ok(ident, {"resourceTemplates": [{
            "uriTemplate": _EXAMPLE_URI + "{name}", "name": "example", "title": "Bundled example trace",
            "mimeType": "application/json"}]})
    if method == "resources/read":
        result = read_resource(params.get("uri"))
        if result is None:
            return _error(ident, -32002, f"Resource not found: {params.get('uri')!r}")
        return _ok(ident, result)
    if method == "prompts/list":
        return _ok(ident, {"prompts": list_prompts()})
    if method == "prompts/get":
        return get_prompt(ident, params)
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
