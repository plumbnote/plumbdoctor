"""Export a diagnosis session as a JSON, Markdown, or HTML report."""

import html
import json

from .repair import regression_verdict, unchecked_count, verdict_word, verify_notes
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


LEGEND = (
    "CONFIRMED findings are read directly from the trace. INFERRED findings "
    "are PlumbDoctor's reasoning: check them before you change a workflow."
)

# A report body is a list of (kind, text) lines: "p" paragraph, "li" bullet,
# "quote" untrusted model output. Both renderers escape text themselves.


def _diagnosis_lines(diagnosis):
    if not diagnosis:
        return [("p", "Not run.")]
    lines = [("p", f"Warning: {text}") for text in diagnosis.get("warnings") or []]
    if diagnosis.get("ok"):
        return [("p", "No broken handoff.")] + lines

    index = diagnosis.get("step_index")
    number = f" (step {index + 1})" if isinstance(index, int) else ""
    lines.append(("li", f"Broken step: {diagnosis.get('step_name')}{number}"))
    if diagnosis.get("missing_field") is not None:
        lines.append(("li", f"Missing input: {diagnosis.get('missing_field')}"))
    if diagnosis.get("error_step_name") is not None:
        lines.append(("li", f"Recorded error at {diagnosis.get('error_step_name')}: "
                            f"{diagnosis.get('error') or 'no error text'}"))
    observed = ", ".join(str(k) for k in diagnosis.get("observed_keys") or [])
    lines.append(("li", f"Observed keys: {observed or 'none'}"))
    for finding in diagnosis.get("findings") or []:
        lines.append(("li", f"{str(finding.get('level')).upper()}: {finding.get('text')}"))
    for cand in diagnosis.get("candidates") or []:
        lines.append(("li", f"Candidate (INFERRED): {cand.get('source')} -> "
                            f"{cand.get('target')} "
                            f"({cand.get('reason')}, score {cand.get('score')})"))
    return lines


def _mapping_lines(mapping):
    if not mapping:
        return [("p", "None applied.")]
    return [("li", "{} -> {}".format(*_mapping_pair(item))) for item in mapping]


def _verify_lines(result):
    if not result:
        return [("p", "Not run.")]
    unchecked = unchecked_count(result)
    note = f"; {unchecked} regression run(s) not checked" if unchecked else ""
    lines = [("p", f"Result: {verdict_word(result)} (simulation{note})")]
    after = result.get("diagnosis") or {}
    if after and not after.get("ok"):
        lines.append(("li", f"Failed trace still misses {after.get('missing_field')} "
                            f"in {after.get('step_name')}"))
    for reg in result.get("regressions") or []:
        outcome = f" ({reg['outcome']})" if reg.get("outcome") else ""
        index = reg.get("index")
        number = index + 1 if isinstance(index, int) else index
        lines.append(("li", f"Regression {number}: {regression_verdict(reg)}{outcome}"))
    return lines + [("li", note) for note in verify_notes(result)]


def _ai_lines(ai):
    if not ai:
        return [("p", "Not requested.")]
    if not ai.get("available"):
        return [("p", f"Unavailable: {ai.get('error') or 'not configured'}")]
    lines = [("p", f"Provider: {ai.get('provider')}. INFERRED: model output, not verified.")]
    return lines + [("quote", line) for line in str(ai.get("text") or "").strip().splitlines()]


def _sections(report):
    return (
        ("Diagnosis", _diagnosis_lines(report["diagnosis"])),
        ("Mapping", _mapping_lines(report["mapping"])),
        ("Verification", _verify_lines(report["verify"])),
        ("AI notes", _ai_lines(report["ai"])),
    )


def _markdown(report):
    out = [
        "# PlumbDoctor report",
        "",
        f"- Trace: {_inline(report['trace_path'] or 'not recorded')}",
        f"- Baseline: {_inline(report['baseline_path'] or 'none')}",
        "",
        LEGEND,
    ]
    for title, body in _sections(report):
        while out[-1] == "":
            out.pop()
        out += ["", f"## {title}", ""]
        for kind, text in body:
            if kind == "quote":
                # Quoted and escaped so model output cannot pose as report data,
                # HTML, a link or an image.
                text = text.replace("<", "&lt;")
                for char in "\\`[]":
                    text = text.replace(char, "\\" + char)
                out.append(f"> {text}".rstrip())
                continue
            text = _inline(text).replace(" -\\> ", " -> ")  # keep mapping arrows readable
            out += [f"- {text}"] if kind == "li" else [text, ""]
    return "\n".join(out).rstrip("\n") + "\n"


def _esc(value):
    return html.escape("" if value is None else str(value), quote=True)


def _html(report):
    """Standalone HTML report. Every interpolated value is escaped."""
    parts = [
        "<!DOCTYPE html>",
        '<html lang="en">',
        "<head>",
        '<meta charset="utf-8">',
        # No scripts, images or network: a trace value can never load anything.
        "<meta http-equiv=\"Content-Security-Policy\" "
        "content=\"default-src 'none'; style-src 'unsafe-inline'\">",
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
        f"<p>{_esc(LEGEND)}</p>",
    ]
    tags = {"p": "p", "li": "li", "quote": "pre"}
    for title, body in _sections(report):
        parts.append(f"<h2>{_esc(title)}</h2>")
        in_list = False
        for kind, text in body + [("p", None)]:  # the sentinel closes an open list
            if (kind == "li") != in_list:
                in_list = kind == "li"
                parts.append("<ul>" if in_list else "</ul>")
            if text is not None:
                parts.append(f"<{tags[kind]}>{_esc(text)}</{tags[kind]}>")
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
    """Write a UTF-8 report. The extension picks the format: .json, .md or .html."""
    lower = str(path).lower()
    if lower.endswith((".md", ".markdown")):
        fmt = "markdown"
    elif lower.endswith((".html", ".htm")):
        fmt = "html"
    elif lower.endswith(".json"):
        fmt = "json"
    else:
        raise ValueError("report file name must end in .json, .md or .html")
    text = render_report(payload, fmt)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
