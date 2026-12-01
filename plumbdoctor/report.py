"""Export a diagnosis session as a JSON, Markdown, or HTML report."""

import html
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


def _esc(value):
    return html.escape("" if value is None else str(value), quote=True)


def _html(report):
    """Standalone HTML report. Every interpolated value is escaped."""
    diagnosis = report.get("diagnosis") or {}
    verify = report.get("verify") or {}
    parts = [
        "<!DOCTYPE html>",
        '<html lang="en">',
        "<head>",
        '<meta charset="utf-8">',
        "<title>PlumbDoctor report</title>",
        "<style>",
        "body{font-family:Segoe UI,sans-serif;background:#1a1d23;color:#e8eaed;margin:32px;}",
        "h1{color:#79ccf3;font-size:22px;} h2{font-size:16px;} ",
        "code,pre{background:#23272f;padding:8px;white-space:pre-wrap;}",
        "</style>",
        "</head>",
        "<body>",
        "<h1>PlumbDoctor report</h1>",
        f"<p>Trace: {_esc(report.get('trace_path') or 'not recorded')}</p>",
        f"<p>Baseline: {_esc(report.get('baseline_path') or 'none')}</p>",
        "<h2>Diagnosis</h2>",
    ]
    if not diagnosis:
        parts.append("<p>Not run.</p>")
    elif diagnosis.get("ok"):
        parts.append("<p>No broken handoff.</p>")
    else:
        parts.append(
            "<ul>"
            f"<li>Broken step: {_esc(diagnosis.get('step_name'))}</li>"
            f"<li>Missing input: {_esc(diagnosis.get('missing_field'))}</li>"
            f"<li>Observed keys: {_esc(', '.join(diagnosis.get('observed_keys') or []) or 'none')}</li>"
            "</ul>"
        )
        for cand in diagnosis.get("candidates") or []:
            parts.append(
                "<p>"
                f"{_esc(cand.get('source'))} -&gt; {_esc(cand.get('target'))} "
                f"({_esc(cand.get('reason'))}, score {_esc(cand.get('score'))})"
                "</p>"
            )
    parts.append("<h2>Mapping</h2>")
    mapping = report.get("mapping") or []
    if not mapping:
        parts.append("<p>None applied.</p>")
    else:
        parts.append("<ul>")
        for item in mapping:
            source, target = _mapping_pair(item)
            parts.append(f"<li>{_esc(source)} -&gt; {_esc(target)}</li>")
        parts.append("</ul>")
    parts.append("<h2>Verification</h2>")
    if not verify:
        parts.append("<p>Not run.</p>")
    else:
        parts.append(f"<p>Result: {'Pass' if verify.get('passed') else 'Fail'}</p>")
        parts.append("<ul>")
        for reg in verify.get("regressions") or []:
            status = "pass" if reg.get("ok") else "fail"
            parts.append(f"<li>Regression {_esc(reg.get('index'))}: {status}</li>")
        parts.append("</ul>")
    parts.append("<h2>AI notes</h2>")
    ai = report.get("ai")
    if not ai:
        parts.append("<p>Not requested.</p>")
    elif not ai.get("available"):
        parts.append(f"<p>Unavailable: {_esc(ai.get('error') or 'not configured')}</p>")
    else:
        parts.append(f"<p>Provider: {_esc(ai.get('provider'))}</p>")
        parts.append(f"<pre>{_esc(ai.get('text') or '')}</pre>")
    parts.append("</body></html>")
    return "\n".join(parts) + "\n"


def render_report(payload, fmt):
    """Render payload as 'json', 'markdown', or 'html' text ending in one newline.

    Reads the keys trace_path, baseline_path, diagnosis, mapping, verify, ai.
    """
    cleaned = _clean(payload)
    if fmt == "json":
        return json.dumps(
            cleaned, indent=2, sort_keys=True, ensure_ascii=False
        ) + "\n"
    if fmt == "markdown":
        return _markdown(cleaned)
    if fmt == "html":
        return _html(cleaned)
    raise ValueError("report format must be 'json', 'markdown', or 'html'")


def write_report(payload, path):
    """Write a UTF-8 report. .md selects Markdown, .html selects HTML, else JSON."""
    lower = str(path).lower()
    if lower.endswith((".md", ".markdown")):
        fmt = "markdown"
    elif lower.endswith((".html", ".htm")):
        fmt = "html"
    else:
        fmt = "json"
    text = render_report(payload, fmt)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
