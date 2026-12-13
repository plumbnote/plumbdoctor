"""The MCP server (stdio), `mcp setup` for each client, and the packaged Claude skill."""

import json
import os
import subprocess
import sys

import pytest

from plumbdoctor import mcp
from plumbdoctor.cli import EXAMPLES, main

FAILED = os.path.join(EXAMPLES, "n8n-crm-sync-failed.json")
OK = os.path.join(EXAMPLES, "n8n-crm-sync-ok.json")
REGRESSIONS = os.path.join(EXAMPLES, "n8n-crm-sync-regressions.json")


def _rpc(ident, method, params=None):
    message = {"jsonrpc": "2.0", "id": ident, "method": method}
    if params is not None:
        message["params"] = params
    return json.dumps(message)


def _call(ident, name, arguments):
    return _rpc(ident, "tools/call", {"name": name, "arguments": arguments})


def test_stdio_round_trip():
    lines = [
        _rpc(1, "initialize", {"protocolVersion": "2025-03-26", "capabilities": {},
                               "clientInfo": {"name": "test", "version": "0"}}),
        json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
        _rpc(2, "tools/list"),
        _call(3, "diagnose_run", {"trace": FAILED, "baseline": OK, "format": "json"}),
        _call(4, "show_timeline", {"trace": os.path.join(EXAMPLES, "missing.json")}),
        "{not json",
        _rpc(5, "ping"),
        _rpc(6, "completion/complete"),
    ]
    proc = subprocess.run([sys.executable, "-m", "plumbdoctor", "mcp"], input="\n".join(lines) + "\n",
                          capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, proc.stderr
    answers = [json.loads(line) for line in proc.stdout.splitlines()]  # stdout is only JSON-RPC
    by_id = {a["id"]: a for a in answers}
    assert len(answers) == 7  # the notification gets no answer

    init = by_id[1]["result"]
    assert init["protocolVersion"] == "2025-03-26"
    assert init["capabilities"] == {"tools": {}, "resources": {}, "prompts": {}}
    assert "diagnose_run" in init["instructions"]
    assert init["serverInfo"]["name"] == "plumbdoctor"

    tools = {t["name"]: t for t in by_id[2]["result"]["tools"]}
    assert set(tools) == {"diagnose_run", "show_timeline", "list_examples", "verify_mapping", "get_reference"}
    for tool in tools.values():
        assert tool["description"]
        assert tool["inputSchema"]["additionalProperties"] is False
        assert "required" in tool["inputSchema"]

    result = by_id[3]["result"]
    assert result["isError"] is False
    diagnosis = json.loads(result["content"][0]["text"])
    assert diagnosis["missing_field"] == "email"
    assert diagnosis["candidates"][0]["source"] == "contact_email"

    assert by_id[4]["result"]["isError"] is True
    assert "file not found" in by_id[4]["result"]["content"][0]["text"]
    assert by_id[None]["error"]["code"] == -32700
    assert by_id[5]["result"] == {}
    assert by_id[6]["error"]["code"] == -32601


def test_initialize_falls_back_to_the_default_protocol():
    answer = mcp.handle(json.loads(_rpc(1, "initialize", {"protocolVersion": "1999-01-01"})))
    assert answer["result"]["protocolVersion"] == "2025-06-18"


@pytest.mark.parametrize("arguments, expected", [
    ({}, "missing required argument 'trace'"),
    ({"trace": FAILED, "extra": 1}, "unknown argument 'extra'"),
    ({"trace": FAILED, "run": "1"}, "run must be of type integer"),
    ({"trace": FAILED, "run": 0}, "run must be at least 1"),
    ({"trace": FAILED, "format": "xml"}, "format must be one of"),
    ({"trace": EXAMPLES}, "is not a file"),
])
def test_diagnose_run_rejects_bad_arguments(arguments, expected):
    result = mcp.call_tool("diagnose_run", arguments)
    assert result["isError"] is True
    assert expected in result["content"][0]["text"]


def test_verify_mapping_verdicts():
    good = mcp.call_tool("verify_mapping", {"trace": FAILED, "baseline": OK, "mappings": ["contact_email=email"],
                                            "regressions": [REGRESSIONS]})
    assert good["isError"] is False
    assert good["content"][0]["text"].startswith("Verdict: verified")

    wrong = mcp.call_tool("verify_mapping", {"trace": FAILED, "mappings": ["first_name=email"]})
    assert wrong["content"][0]["text"].startswith("Verdict: rejected")

    bad = mcp.call_tool("verify_mapping", {"trace": FAILED, "mappings": ["contact_email"]})
    assert bad["isError"] is True and "SOURCE=TARGET" in bad["content"][0]["text"]
    empty = mcp.call_tool("verify_mapping", {"trace": FAILED, "mappings": []})
    assert empty["isError"] is True


def test_list_examples_and_timeline():
    examples = json.loads(mcp.call_tool("list_examples", {})["content"][0]["text"])
    assert FAILED in [e["path"] for e in examples]
    assert all(os.path.isfile(e["path"]) for e in examples)
    timeline = mcp.call_tool("show_timeline", {"trace": FAILED})["content"][0]["text"]
    assert "first broken handoff" in timeline


@pytest.fixture
def home(tmp_path, monkeypatch):
    for name in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(name, str(tmp_path))
    monkeypatch.setenv("APPDATA", str(tmp_path / "AppData"))
    return tmp_path


def _config(client):
    return mcp.CLIENTS[client][1]()


@pytest.mark.parametrize("client", ["claude-desktop", "cursor", "gemini"])
def test_setup_writes_a_fresh_file_and_is_idempotent(home, client, capsys):
    path = _config(client)
    assert path.startswith(str(home))
    assert main(["mcp", "setup", "--client", client]) == 0
    assert "Restart" in capsys.readouterr().out
    with open(path, encoding="utf-8") as f:
        first = f.read()
    entry = json.loads(first)["mcpServers"]["plumbdoctor"]
    assert entry == {"command": sys.executable, "args": ["-m", "plumbdoctor", "mcp"]}
    assert main(["mcp", "setup", "--client", client]) == 0
    with open(path, encoding="utf-8") as f:
        assert f.read() == first


def test_setup_merge_keeps_other_servers_and_backs_up(home):
    path = _config("gemini")
    os.makedirs(os.path.dirname(path))
    original = {"theme": "dark", "mcpServers": {"other": {"command": "x"}}}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(original, f)
    assert main(["mcp", "setup", "--client", "gemini"]) == 0
    with open(path, encoding="utf-8") as f:
        merged = json.load(f)
    assert merged["theme"] == "dark"
    assert set(merged["mcpServers"]) == {"other", "plumbdoctor"}
    with open(path + ".bak", encoding="utf-8") as f:
        assert json.load(f) == original


@pytest.mark.parametrize("content", ["{broken", '{"mcpServers": []}', "[]"])
def test_setup_refuses_invalid_config(home, content, capsys):
    path = _config("cursor")
    os.makedirs(os.path.dirname(path))
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)
    assert main(["mcp", "setup", "--client", "cursor"]) == 2
    err = capsys.readouterr().err
    assert err.startswith("plumbdoctor: error:") and "nothing was changed" in err
    with open(path, encoding="utf-8") as f:
        assert f.read() == content
    assert not os.path.exists(path + ".bak")


def test_setup_print_and_command_clients_write_nothing(home, capsys):
    assert main(["mcp", "setup"]) == 0
    listing = capsys.readouterr().out
    for client in mcp.CLIENTS:
        assert f"--client {client}" in listing
    assert main(["mcp", "setup", "--client", "claude-desktop", "--print"]) == 0
    assert json.loads(capsys.readouterr().out)["mcpServers"]["plumbdoctor"]["args"] == ["-m", "plumbdoctor", "mcp"]
    for client, start in [("claude-code", "claude mcp add --scope user plumbdoctor -- "),
                          ("codex", "codex mcp add plumbdoctor -- "),
                          ("opencode", "opencode mcp add plumbdoctor -- ")]:
        assert main(["mcp", "setup", "--client", client]) == 0
        line = capsys.readouterr().out.strip()
        assert line.startswith(start) and line.endswith("-m plumbdoctor mcp")
    assert main(["mcp", "setup", "--client", "vscode"]) == 0
    snippet = capsys.readouterr().out.split("\n", 1)[1]
    assert json.loads(snippet)["servers"]["plumbdoctor"]["type"] == "stdio"
    assert list(home.iterdir()) == []  # nothing written anywhere
    assert main(["mcp", "setup", "--client", "chatgpt"]) == 2


def test_packaged_skill_has_valid_frontmatter():
    with open(mcp.SKILL, encoding="utf-8") as f:
        text = f.read()
    assert text.startswith("---\n")
    front, body = text[4:].split("\n---\n", 1)
    fields = dict(line.split(": ", 1) for line in front.splitlines())
    assert fields["name"] == "plumbdoctor"
    assert len(fields["description"]) > 40
    assert len(body.splitlines()) <= 80
    for tool in mcp.HANDLERS:
        assert f"`{tool}`" in body


def test_skill_install_and_path(home, capsys):
    assert main(["skill", "path"]) == 0
    assert capsys.readouterr().out.strip() == mcp.SKILL
    assert main(["skill", "install"]) == 0
    target = home / ".claude" / "skills" / "plumbdoctor" / "SKILL.md"
    with open(mcp.SKILL, encoding="utf-8") as f:
        assert target.read_text(encoding="utf-8") == f.read()
    target.write_text("old", encoding="utf-8")
    assert main(["skill", "install"]) == 0
    assert (target.parent / "SKILL.md.bak").read_text(encoding="utf-8") == "old"
    assert main(["skill", "nope"]) == 2
