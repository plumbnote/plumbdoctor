"""Load, dump, and redact traces."""

import json
import math
import os
import re


# Largest trace file we read. Run exports are a few MB at most; this stops a
# mistaken or hostile file from exhausting memory.
MAX_TRACE_BYTES = 50 * 1024 * 1024
_MAX_DEPTH = 100

_SENSITIVE_PHRASES = [
    ["password"], ["passwd"], ["pwd"], ["passphrase"], ["secret"], ["secrets"],
    ["token"], ["api", "key"], ["apikey"], ["access", "key"], ["authorization"],
    ["auth"], ["bearer"], ["cookie"], ["cookies"], ["credential"], ["credentials"],
    ["jwt"], ["signature"], ["ssn"], ["social", "security"], ["credit", "card"],
    ["card", "number"], ["cvv"], ["cvc"], ["private", "key"],
    ["account", "key"], ["subscription", "key"], ["session", "id"], ["sessionid"],
    ["passcode"], ["otp"], ["dsn"], ["connection", "string"], ["connectionstring"],
]
# accessToken, refreshtoken, clientsecret, userpassword, xapikey ...
_SENSITIVE_SUFFIXES = ("token", "secret", "password", "passwd", "apikey")

# Secrets inside string values, whatever the key is called. Best effort: these
# are the well-known shapes, not every possible credential.
_VALUE_PATTERNS = [
    # A token has a digit or an inner capital; prose ("Basic authentication") has neither.
    (re.compile(r"\b((?i:Bearer|Basic))\s+(?=[A-Za-z0-9._~+/=-]*[0-9]|[A-Za-z0-9._~+/=-]+[A-Z])"
                r"[A-Za-z0-9._~+/=-]{8,}"), r"\1 [REDACTED]"),
    (re.compile(r"\beyJ[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]*"), "[REDACTED]"),
    # sk-..., sk_live_..., pk_test_..., with a digit: field names such as
    # pk_customer_account_id stay readable.
    (re.compile(r"\b(?:sk|pk|rk)(?:-|_(?:live|test)_)(?=[A-Za-z0-9_-]*[0-9])"
                r"[A-Za-z0-9_-]{16,}"), "[REDACTED]"),
    # OpenAI-style keys are long enough that a digit is not needed to tell them apart.
    (re.compile(r"\bsk-[A-Za-z0-9_-]{32,}"), "[REDACTED]"),
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)",
                re.S), "[REDACTED PRIVATE KEY]"),
    (re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|xox[abprs]-[A-Za-z0-9-]{10,}"
                r"|AKIA[0-9A-Z]{16}|AIza[0-9A-Za-z_-]{30,})"), "[REDACTED]"),
    # Up to the last "@": a password may itself hold "/" or "@". A port
    # (digits, then the path) is not a password.
    (re.compile(r"""://[^/\s:@]+:(?!\d+[/?#])[^\s"'<>]+@"""), "://[REDACTED]@"),
    (re.compile(r"([?&](?:api[_-]?key|key|token|access_token|secret|signature|sig"
                r"|password|auth)=)[^&\s#]+", re.I), r"\1[REDACTED]"),
]


def _segments(key):
    """Split a key into lowercase alphanumeric words, camelCase included."""
    key = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", str(key)).lower()
    return [part for part in re.split(r"[^a-z0-9]+", key) if part]


def is_sensitive_key(key):
    """Return True when the key names a secret (password, apiKey, auth_header...)."""
    segments = _segments(key)
    if any(seg.endswith(_SENSITIVE_SUFFIXES) for seg in segments):
        return True
    for phrase in _SENSITIVE_PHRASES:
        n = len(phrase)
        for i in range(len(segments) - n + 1):
            if segments[i:i + n] == phrase:
                return True
    return False


# name=value, name: value, "name": "value" inside text (headers, connection
# strings, JSON quoted in an error). Masked when the name is a sensitive key.
_ASSIGNMENT = re.compile(
    r"""(?<![\w-])(["']?)([A-Za-z][\w-]*)\1(\s*[:=]\s*["']?)([^\s"'&;,}\]]+)"""
)


def _mask_assignment(match):
    quote, key, separator, value = match.groups()
    # "Authorization: Bearer x": the scheme stays, the token rule masks x.
    if (value.lower() in ("bearer", "basic") or value.startswith("[REDACTED")
            or not is_sensitive_key(key)):
        return match.group(0)
    return f"{quote}{key}{quote}{separator}[REDACTED]"


def scrub_text(text):
    """Mask secret-shaped substrings: bearer tokens, JWTs, key prefixes, URL
    credentials, and values assigned to a sensitive name."""
    for pattern, replacement in _VALUE_PATTERNS:
        text = pattern.sub(replacement, text)
    return _ASSIGNMENT.sub(_mask_assignment, text)


def redact(value):
    """Deep-copy value, redacting sensitive keys with [REDACTED].

    Never mutates the input. Values under a sensitive key are replaced whole;
    every other string has secret-shaped substrings masked by scrub_text.
    Numbers, booleans, and null pass through unchanged.
    """
    if isinstance(value, dict):
        result = {}
        # Header lists (n8n, HAR): {"name": "X-API-Key", "value": "..."}.
        named = next((value[n] for n in ("name", "key") if isinstance(value.get(n), str)), "")
        for k, v in value.items():
            if is_sensitive_key(k) or (k == "value" and is_sensitive_key(named)):
                result[k] = "[REDACTED]"
            else:
                result[k] = redact(v)
        return result
    if isinstance(value, list):
        return [redact(item) for item in value]
    if isinstance(value, str):
        return scrub_text(value)
    return value


_OPTIONAL_STEP_FIELDS = {
    "status": str,       # "ok", "failed", or the tool's own state name
    "error": str,        # error text the tool recorded for this step
    "started_at": str,   # ISO 8601
    "duration_ms": (int, float),
}


def _normalize_step(step):
    """Apply defaults and validate a single step dict."""
    if not isinstance(step, dict):
        raise ValueError("step must be an object")

    result = {
        "name": step.get("name", ""),
        "required": step.get("required", []),
        "inputs": step.get("inputs", {}),
        "aliases": step.get("aliases", {}),
    }
    if not isinstance(result["name"], str):
        raise ValueError("step name must be a string")
    # A bare string would otherwise be read as a list of one-letter fields.
    if not isinstance(result["required"], list):
        raise ValueError("step required must be a list")
    if not isinstance(result["inputs"], dict):
        raise ValueError("step inputs must be an object")
    if not isinstance(result["aliases"], dict):
        raise ValueError("step aliases must be an object")
    result["required"] = list(result["required"])
    result["inputs"] = dict(result["inputs"])
    result["aliases"] = dict(result["aliases"])

    for item in result["required"]:
        if not isinstance(item, str):
            raise ValueError("required items must be strings")

    for _key, value in result["aliases"].items():
        if not isinstance(value, str):
            raise ValueError("alias values must be strings")

    for field, kind in _OPTIONAL_STEP_FIELDS.items():
        if step.get(field) is not None:
            if not isinstance(step[field], kind) or isinstance(step[field], bool):
                raise ValueError(f"step {field} has the wrong type")
            if field == "duration_ms" and not math.isfinite(step[field]):
                raise ValueError("step duration_ms must be a finite number")
            result[field] = step[field]

    return result


def _normalize_envelope(data):
    """Normalize parsed JSON into an envelope dict with defaulted steps."""
    if isinstance(data, list):
        return {"steps": [_normalize_step(s) for s in data]}

    if isinstance(data, dict):
        if "steps" not in data:
            raise ValueError(
                "not a supported trace: expected a PlumbDoctor 'steps' list, an n8n "
                "execution, an Airflow task-instance list or an OpenAI-style tool-call "
                "transcript"
            )
        if not isinstance(data["steps"], list):
            raise ValueError("trace 'steps' must be a list")
        steps = [_normalize_step(s) for s in data["steps"]]
        result = dict(data)
        result["steps"] = steps
        return result

    raise ValueError("trace must be a list of steps or an object with 'steps'")


def _check_depth(value, depth=0):
    if depth > _MAX_DEPTH:
        raise ValueError(f"trace is nested more than {_MAX_DEPTH} levels deep")
    if isinstance(value, dict):
        value = value.values()
    elif not isinstance(value, list):
        return
    for item in value:
        _check_depth(item, depth + 1)


class EmptyTraceError(ValueError):
    """A run with no steps: nothing to diagnose. The CLI exits 2 for it (an input error)."""


def _is_run(value):
    """True for something that is one run on its own, not a list of steps."""
    from .importers import detect

    return (
        isinstance(value, list)
        or (isinstance(value, dict) and "steps" in value)
        or detect(value) is not None
    )


def _split_runs(data):
    """Return the runs held by one parsed JSON value, converting foreign exports."""
    from .importers import convert

    converted = convert(data)
    if converted is not None:
        return [converted]
    if isinstance(data, dict) and "steps" not in data:
        # "data" is how the n8n API wraps a list of executions.
        for key in ("runs", "traces", "data"):
            if isinstance(data.get(key), list):
                return [run for item in data[key] for run in _split_runs(item)]
            if key in data and key != "data":
                raise ValueError(f"trace '{key}' must be a list")
    if isinstance(data, list) and data and all(_is_run(item) for item in data):
        return [run for item in data for run in _split_runs(item)]
    return [data]


def _read_jsonl(f):
    """Parse one JSON value per non-empty line, reporting the failing line."""
    values = []
    for number, line in enumerate(f, start=1):
        if not line.strip():
            continue
        try:
            values.append(json.loads(line))
        except json.JSONDecodeError as e:
            raise json.JSONDecodeError(
                f"line {number}: {e.msg}", e.doc, e.pos
            ) from None
    return values


def load_document(path, require_steps=True):
    """One file, many runs. Return a list of normalized envelopes.

    ``.json`` accepts a step list, one envelope, a list of runs, or
    ``{"runs": [...]}`` / ``{"traces": [...]}``. ``.jsonl`` accepts one JSON
    value per non-empty line. Runs exported by a supported tool (see
    plumbdoctor.importers) are converted. A file with no runs, a file over
    MAX_TRACE_BYTES, or one nested too deeply raises ValueError; a run with no
    steps raises EmptyTraceError unless require_steps is False.
    """
    if os.path.getsize(path) > MAX_TRACE_BYTES:
        raise ValueError(
            f"trace file is larger than {MAX_TRACE_BYTES // (1024 * 1024)} MB"
        )
    try:
        # utf-8-sig also accepts the byte order mark some Windows tools write.
        with open(path, "r", encoding="utf-8-sig") as f:
            if str(path).lower().endswith(".jsonl"):
                values = _read_jsonl(f)
            else:
                values = [json.load(f)]
    except RecursionError:
        raise ValueError(
            f"trace is nested more than {_MAX_DEPTH} levels deep"
        ) from None
    _check_depth(values)

    runs = [run for value in values for run in _split_runs(value)]
    if not runs:
        raise ValueError("trace file has no runs")

    envelopes = [_normalize_envelope(run) for run in runs]
    if require_steps:
        for number, envelope in enumerate(envelopes, start=1):
            check_steps(envelope, number, len(envelopes))
    return envelopes


def check_steps(envelope, number=1, total=1):
    """Raise EmptyTraceError for run `number` of `total` when it has no steps."""
    if not envelope["steps"]:
        # An empty or truncated export must never read as a healthy run.
        where = f"run {number} of the trace" if total > 1 else "the trace"
        raise EmptyTraceError(
            f"{where} has no steps, so there is nothing to diagnose. "
            "Check that the export is complete."
        )


def load_trace(path):
    """Read a trace file and return one normalized envelope.

    A file holding several runs yields the first one; see load_document.
    """
    return load_document(path)[0]


def dump_trace(envelope):
    """Return JSON with indent=2, ensure_ascii=False, single trailing newline."""
    return json.dumps(envelope, indent=2, ensure_ascii=False) + "\n"


def redact_trace(envelope):
    """A redacted copy of the envelope (redact never mutates its input)."""
    return redact(envelope)
