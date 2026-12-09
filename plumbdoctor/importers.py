"""Convert run exports from other tools into PlumbDoctor's step format.

Supported, each tested against a fixture in plumbdoctor/examples:

- n8n: one execution with its run data, as returned by the n8n REST API
  (``GET /executions/{id}?includeData=true``).
- Airflow: the task-instance list of one DAG run
  (``GET /dags/{dag_id}/dagRuns/{run_id}/taskInstances``). Task states only.
- OpenAI-style chat transcripts: ``{"messages": [...], "tools": [...]}`` with
  assistant ``tool_calls``. One step per tool call.

Make and Zapier are not supported: see docs/IMPORT-FORMATS.md.
"""

import json
import re
from datetime import datetime, timezone

_MAX_ERROR_CHARS = 500
# $json.x, $json["x"], and the same on $input.item / $input.first() / $input.last():
# all read the node's own input. $('Other node')... reads another node's output,
# which is not this node's input, so it is not checked.
_JSON_REF = re.compile(
    r"""(?:\$json|\$input\.(?:item|first\(\)|last\(\))\.json)"""
    r"""(?:\.([A-Za-z_]\w*)|\[\s*["']([^"']+)["']\s*\])"""
)
# A tool result in plain text that reports a failure ("Error: upstream 500").
_TEXT_ERROR = re.compile(r"\s*(?:Error|Exception|Traceback)\b")

FORMAT_LABELS = {
    "n8n": "n8n execution",
    "airflow": "Airflow DAG run (task states only)",
    "openai-chat": "OpenAI-style tool-call transcript",
}


def detect(data):
    """Return "n8n", "airflow", "openai-chat", or None for anything else."""
    if not isinstance(data, dict) or "steps" in data:
        return None
    inner = data.get("data")
    result = inner.get("resultData") if isinstance(inner, dict) else None
    if isinstance(result, dict) and isinstance(result.get("runData"), dict):
        return "n8n"
    if isinstance(data.get("task_instances"), list):
        return "airflow"
    if isinstance(data.get("messages"), list):
        return "openai-chat"
    return None


def convert(data):
    """Return a native envelope for a recognized export, else None."""
    fmt = detect(data)
    if fmt is None:
        return None
    reader = {"n8n": _from_n8n, "airflow": _from_airflow, "openai-chat": _from_chat}[fmt]
    try:
        return reader(data)
    except (KeyError, IndexError, TypeError, AttributeError, OverflowError, OSError):
        # Untrusted input: any odd shape becomes one clear message, not a traceback.
        raise ValueError(f"malformed {FORMAT_LABELS[fmt]}") from None


def _error_text(error):
    if isinstance(error, dict):
        parts = [error.get("message"), error.get("description")]
        error = ": ".join(str(p) for p in parts if p) or "error recorded without a message"
    return str(error)[:_MAX_ERROR_CHARS]


def _json_refs(value, found):
    """Collect top-level $json fields that n8n expressions inside value need.

    An expression with a fallback or a guard (``a || b``, ``??``, ``?.``, a
    ternary) can work without any one of its fields, so it adds none.
    """
    if isinstance(value, dict):
        value = list(value.values())
    if isinstance(value, list):
        for item in value:
            _json_refs(item, found)
    elif isinstance(value, str) and value.startswith("="):
        for expression in re.findall(r"\{\{(.*?)\}\}", value, re.S) or [value]:
            if "||" in expression or "?" in expression:
                continue
            for dotted, bracketed in _JSON_REF.findall(expression):
                found[dotted or bracketed] = None
    return found


def _n8n_input(run_data, task):
    """The JSON of the first item the node received from its first source."""
    # shortcut: only item 0 of the first input is checked; a failure that only
    # affects a later item is missed. Upgrade when item-level diagnosis exists.
    try:
        source = task["source"][0]
        previous = run_data[source["previousNode"]][source.get("previousNodeRun") or 0]
        item = previous["data"]["main"][source.get("previousNodeOutput") or 0][0]["json"]
    except (KeyError, IndexError, TypeError):
        return {}
    return item if isinstance(item, dict) else {}


def _from_n8n(execution):
    run_data = execution["data"]["resultData"]["runData"]
    workflow = execution.get("workflowData")
    workflow = workflow if isinstance(workflow, dict) else {}
    parameters = {
        node.get("name"): node.get("parameters")
        for node in workflow.get("nodes") or []
        if isinstance(node, dict)
    }

    tasks = [
        (node, index, task)
        for node, runs in run_data.items()
        if isinstance(runs, list)
        for index, task in enumerate(runs)
        if isinstance(task, dict)
    ]

    def start(entry):
        value = entry[2].get("startTime")
        return value if isinstance(value, (int, float)) else 0

    tasks.sort(key=start)  # stable: ties keep the export's order

    steps = []
    for node, index, task in tasks:
        failed = task.get("error") is not None or task.get("executionStatus") == "error"
        step = {
            "name": node if index == 0 else f"{node} (run {index + 1})",
            # Fields the node's expressions read. n8n does not declare required
            # inputs, so this contract is inferred (see "contract" below).
            "required": list(_json_refs(parameters.get(node), {})),
            "inputs": _n8n_input(run_data, task),
            "status": "failed" if failed else "ok",
        }
        if failed:
            step["error"] = _error_text(task.get("error") or "node failed")
        if start((node, index, task)):
            step["started_at"] = datetime.fromtimestamp(
                start((node, index, task)) / 1000, timezone.utc
            ).isoformat(timespec="milliseconds")
        duration = task.get("executionTime")
        if isinstance(duration, (int, float)) and not isinstance(duration, bool):
            step["duration_ms"] = duration
        steps.append(step)

    # The execution failed as a whole (timeout, crash, error outside a node):
    # it must not read as a clean run just because no node recorded an error.
    result = execution["data"]["resultData"]
    status = execution.get("status")
    if (result.get("error") is not None or status in ("error", "crashed")) and not any(
        step["status"] == "failed" for step in steps
    ):
        last = str(result.get("lastNodeExecuted") or "")
        named = [step for step in steps if step["name"].split(" (run ")[0] == last]
        if not named and not steps:
            steps.append({"name": last or "(execution)", "required": [], "inputs": {}})
        (named or steps)[-1].update(
            status="failed",
            error=_error_text(result.get("error") or f"n8n marked the execution {status}"),
        )

    return {
        "source": "n8n",
        "contract": "inferred",
        "name": str(workflow.get("name") or ""),
        "steps": steps,
    }


def _from_airflow(data):
    tasks = [t for t in data["task_instances"] if isinstance(t, dict)]
    tasks.sort(key=lambda t: (t.get("start_date") is None, str(t.get("start_date") or "")))
    steps = []
    for task in tasks:
        state = task.get("state")
        name = str(task.get("task_id") or "")
        if isinstance(task.get("map_index"), int) and task["map_index"] >= 0:
            name += f"[{task['map_index']}]"
        step = {
            "name": name,
            "status": {"success": "ok", "failed": "failed"}.get(state, str(state or "not run")),
        }
        if state == "failed":
            step["error"] = (
                f"Airflow marked this task failed (try {task.get('try_number', '?')}). "
                "The export carries no error text; read the task log."
            )
        if isinstance(task.get("start_date"), str):
            step["started_at"] = task["start_date"]
        duration = task.get("duration")
        if isinstance(duration, (int, float)) and not isinstance(duration, bool):
            step["duration_ms"] = round(duration * 1000)
        steps.append(step)
    envelope = {"source": "airflow", "name": str(tasks[0].get("dag_id") or "") if tasks else "", "steps": steps}
    total = data.get("total_entries")
    if isinstance(total, int) and not isinstance(total, bool) and total > len(tasks):
        # The API pages its results: the failed task may be on a page not exported.
        envelope["warnings"] = [
            f"Partial export: {len(tasks)} of {total} task instances. A task that "
            "is not in this file may have failed; export every page before trusting the result."
        ]
    return envelope


def _tool_error(content, message=None):
    """Error text when a tool result is a JSON object with a truthy "error",
    is marked is_error, or is plain text that starts with Error/Exception."""
    if isinstance(content, list):
        # Content blocks ([{"type": "text", "text": ...}]): their text, not a Python repr.
        content = "\n".join(
            str(block.get("text")) for block in content
            if isinstance(block, dict) and block.get("text") is not None
        )
    if isinstance(message, dict) and message.get("is_error") is True:
        return _error_text(content or "tool result marked is_error")
    if isinstance(content, str) and _TEXT_ERROR.match(content):
        return _error_text(content.strip())
    try:
        parsed = json.loads(content)
    except (TypeError, ValueError):
        return None
    if isinstance(parsed, dict) and parsed.get("error"):
        return _error_text(parsed["error"])
    return None


def _from_chat(data):
    messages = [m for m in data["messages"] if isinstance(m, dict)]
    required = {}
    for tool in data.get("tools") or []:
        function = tool.get("function") if isinstance(tool, dict) else None
        if isinstance(function, dict):
            schema = function.get("parameters")
            required[function.get("name")] = (
                schema.get("required") or [] if isinstance(schema, dict) else []
            )
    results = {m.get("tool_call_id"): m for m in messages if m.get("role") == "tool"}

    steps = []
    for message in messages:
        if message.get("role") != "assistant":
            continue
        for call in message.get("tool_calls") or []:
            function = call.get("function") if isinstance(call, dict) else None
            if not isinstance(function, dict):
                continue
            name = str(function.get("name") or "")
            step = {"name": name, "required": required.get(name, []), "status": "ok"}
            try:
                step["inputs"] = json.loads(function.get("arguments") or "{}")
            except (TypeError, ValueError):
                step["inputs"] = None
            if not isinstance(step["inputs"], dict):
                step.update(inputs={}, status="failed",
                            error="tool call arguments are not a JSON object")
            result = results.get(call.get("id")) or {}
            error = _tool_error(result.get("content"), result)
            if error:
                step.update(status="failed", error=error)
            steps.append(step)
    return {"source": "openai-chat", "steps": steps}
