"""MCP resources, prompts, instructions and get_reference (in-process and over real stdio)."""

import json
import subprocess
import sys

from plumbdoctor import mcp


def rpc(ident, method, params=None):
    message = {"jsonrpc": "2.0", "id": ident, "method": method}
    if params is not None:
        message["params"] = params
    return mcp.handle(message)


def test_resources_cover_docs_schema_and_every_example():
    uris = {r["uri"] for r in rpc(1, "resources/list")["result"]["resources"]}
    assert {"plumbdoctor://docs/guide", "plumbdoctor://docs/workflow", "plumbdoctor://schema/trace"} <= uris
    assert "plumbdoctor://examples/n8n-crm-sync-failed.json" in uris
    for uri in uris:
        content = rpc(2, "resources/read", {"uri": uri})["result"]["contents"][0]
        assert content["uri"] == uri and content["text"]
    template = rpc(3, "resources/templates/list")["result"]["resourceTemplates"][0]
    assert template["uriTemplate"] == "plumbdoctor://examples/{name}"


def test_trace_schema_resource_is_json_schema():
    text = rpc(1, "resources/read", {"uri": "plumbdoctor://schema/trace"})["result"]["contents"][0]["text"]
    schema = json.loads(text)
    assert schema["$schema"].startswith("https://json-schema.org/")
    assert set(schema["$defs"]["step"]["properties"]) >= {"name", "required", "inputs", "aliases", "status"}


def test_unknown_or_escaping_resource_is_not_found():
    for uri in ("plumbdoctor://examples/../cli.py", "plumbdoctor://examples/nope.json", "file:///etc/passwd", None):
        assert rpc(1, "resources/read", {"uri": uri})["error"]["code"] == -32002


def test_get_reference_matches_the_resources():
    guide = mcp.call_tool("get_reference", {"topic": "guide"})
    assert guide["isError"] is False
    assert guide["content"][0]["text"] == mcp.read_resource("plumbdoctor://docs/guide")["contents"][0]["text"]
    example = mcp.call_tool("get_reference", {"topic": "example", "example": "airflow-dag-run-failed.json"})
    assert "task_instances" in example["content"][0]["text"]


def test_get_reference_refuses_paths_and_missing_names():
    for arguments in ({"topic": "example"}, {"topic": "example", "example": "../cli.py"},
                      {"topic": "example", "example": "n8n-crm-sync-failed.json/.."}):
        result = mcp.call_tool("get_reference", arguments)
        assert result["isError"] is True
        assert "list_examples" in result["content"][0]["text"]
    assert mcp.call_tool("get_reference", {"topic": "secrets"})["isError"] is True


def test_prompts_list_and_get():
    prompts = {p["name"]: p for p in rpc(1, "prompts/list")["result"]["prompts"]}
    assert set(prompts) == {"diagnose_failed_run", "check_a_fix", "try_an_example"}
    text = rpc(2, "prompts/get", {"name": "check_a_fix", "arguments": {
        "trace": "run.json", "mapping": "contact_email=email", "regressions": "old.json"}})
    body = text["result"]["messages"][0]["content"]["text"]
    assert "contact_email=email" in body and "old.json" in body and "verify_mapping" in body
    assert rpc(3, "prompts/get", {"name": "try_an_example"})["result"]["messages"]


def test_prompt_errors():
    assert rpc(1, "prompts/get", {"name": "nope"})["error"]["code"] == -32602
    missing = rpc(2, "prompts/get", {"name": "diagnose_failed_run", "arguments": {}})
    assert "trace" in missing["error"]["message"]
    bad = rpc(3, "prompts/get", {"name": "diagnose_failed_run", "arguments": {"trace": 3}})
    assert bad["error"]["code"] == -32602


def test_every_tool_is_marked_read_only():
    for tool in mcp.TOOLS:
        assert tool["annotations"]["readOnlyHint"] is True


def test_stdio_serves_instructions_resources_and_prompts():
    lines = [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
             {"jsonrpc": "2.0", "id": 2, "method": "resources/read", "params": {"uri": "plumbdoctor://docs/workflow"}},
             {"jsonrpc": "2.0", "id": 3, "method": "prompts/get", "params": {"name": "try_an_example"}},
             {"jsonrpc": "2.0", "id": 4, "method": "tools/call",
              "params": {"name": "get_reference", "arguments": {"topic": "trace-schema"}}}]
    proc = subprocess.run([sys.executable, "-m", "plumbdoctor", "mcp"],
                          input="\n".join(json.dumps(m) for m in lines) + "\n",
                          capture_output=True, text=True, encoding="utf-8", timeout=60)
    by_id = {a["id"]: a for a in map(json.loads, proc.stdout.splitlines())}
    init = by_id[1]["result"]
    assert init["instructions"] == mcp.INSTRUCTIONS
    assert init["capabilities"]["resources"] == {} and init["capabilities"]["prompts"] == {}
    assert "name: plumbdoctor" in by_id[2]["result"]["contents"][0]["text"]
    assert by_id[3]["result"]["messages"][0]["role"] == "user"
    assert json.loads(by_id[4]["result"]["content"][0]["text"])["title"].startswith("PlumbDoctor trace")
