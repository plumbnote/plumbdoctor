"""Export a diagnosis session as a JSON or Markdown report."""

import json

from .trace import redact

_KEYS = ("trace_path", "baseline_path", "diagnosis", "mapping", "verify", "ai")


def _clean(payload):
    """Return the report keys in order, with sensitive values redacted."""
    return redact({key: payload.get(key) for key in _KEYS})


def _inline(value):
    """Render a value as one line of literal Markdown text."""
    text = " ".join(str(value).split())
    for char in "\\`*_[]<>|#":
        text = text.replace(char, "\\" + char)
    return text


def _mapping_pair(item):
    """Accept {"source", "target"} dicts or (source, target) pairs."""
    if isinstance(item, dict):
        return item.get("source"), item.get("target")
    source, target = item
    return source, target


def _diagnosis_lines(diagnosis):
    if not diagnosis:
        return ["Not run."]
    if diagnosis.get("ok"):
        return ["No broken handoff."]

    index = diagnosis.get("step_index")
    number = f" (step {index + 1})" if isinstance(index, int) else ""
    observed = ", ".join(_inline(k) for k in diagnosis.get("observed_keys") or [])
    lines = [
        f"- Broken step: {_inline(diagnosis.get('step_name'))}{number}",
        f"- Missing input: {_inline(diagnosis.get('missing_field'))}",
        f"- Observed keys: {observed or 'none'}",
    ]
    for cand in diagnosis.get("candidates") or []:
        lines.append(
            f"- Candidate: {_inline(cand.get('source'))} -> "
            f"{_inline(cand.get('target'))} "
            f"({_inline(cand.get('reason'))}, score {_inline(cand.get('score'))})"
        )
    return lines


def _mapping_lines(mapping):
    if not mapping:
        return ["None applied."]
    lines = []
    for item in mapping:
        source, target = _mapping_pair(item)
        lines.append(f"- {_inline(source)} -> {_inline(target)}")
    return lines


def _verify_lines(result):
    if not result:
        return ["Not run."]
    lines = [f"Result: {'Pass' if result.get('passed') else 'Fail'}", ""]
    after = result.get("diagnosis") or {}
    if after and not after.get("ok"):
        lines.append(
            f"- Failed trace still misses {_inline(after.get('missing_field'))} "
            f"in {_inline(after.get('step_name'))}"
        )
    regressions = result.get("regressions") or []
    if not regressions:
        lines.append("- No regressions replayed")
    for reg in regressions:
        status = "pass" if reg.get("ok") else "fail"
        lines.append(f"- Regression {_inline(reg.get('index'))}: {status}")
    return lines


def _ai_lines(ai):
    if not ai:
        return ["Not requested."]
    if not ai.get("available"):
        return [f"Unavailable: {_inline(ai.get('error') or 'not configured')}"]
    lines = [f"Provider: {_inline(ai.get('provider'))}", ""]
    # Quoted and escaped so model output cannot pose as report data or HTML.
    for line in str(ai.get("text") or "").strip().splitlines():
        lines.append(f"> {line.replace('<', '&lt;')}".rstrip())
    return lines


def _markdown(report):
    lines = [
        "# PlumbDoctor report",
        "",
        f"- Trace: {_inline(report['trace_path'] or 'not recorded')}",
        f"- Baseline: {_inline(report['baseline_path'] or 'none')}",
    ]
    sections = (
        ("Diagnosis", _diagnosis_lines(report["diagnosis"])),
        ("Mapping", _mapping_lines(report["mapping"])),
        ("Verification", _verify_lines(report["verify"])),
        ("AI notes", _ai_lines(report["ai"])),
    )
    for title, body in sections:
        lines += ["", f"## {title}", ""] + body
    return "\n".join(lines).rstrip("\n") + "\n"


def render_report(payload, fmt):
    """Render payload as 'json' or 'markdown' text ending in one newline.

    Reads the keys trace_path, baseline_path, diagnosis, mapping, verify, ai.
    """
    if fmt == "json":
        return json.dumps(
            _clean(payload), indent=2, sort_keys=True, ensure_ascii=False
        ) + "\n"
    if fmt == "markdown":
        return _markdown(_clean(payload))
    raise ValueError("report format must be 'json' or 'markdown'")


def write_report(payload, path):
    """Write a UTF-8 report. .md/.markdown selects Markdown, otherwise JSON."""
    is_markdown = str(path).lower().endswith((".md", ".markdown"))
    text = render_report(payload, "markdown" if is_markdown else "json")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
