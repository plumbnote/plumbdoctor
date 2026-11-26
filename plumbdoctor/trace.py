"""Load, dump, and redact traces."""

import copy
import json
import re


_SENSITIVE_PHRASES = [
    ["password"],
    ["passwd"],
    ["secret"],
    ["token"],
    ["api", "key"],
    ["apikey"],
    ["access", "key"],
    ["authorization"],
    ["auth", "header"],
    ["ssn"],
    ["social", "security"],
    ["credit", "card"],
    ["card", "number"],
    ["cvv"],
    ["cvc"],
    ["private", "key"],
    ["client", "secret"],
]


def _normalize_key(key):
    """Normalize a key into lowercase alphanumeric segments."""
    key = key.lower()
    key = re.sub(r"[^a-z0-9]+", "_", key)
    key = key.strip("_")
    return key.split("_")


def _normalize_phrase(phrase):
    """Normalize a phrase into lowercase alphanumeric segments."""
    phrase = phrase.lower()
    phrase = re.sub(r"[^a-z0-9]+", "_", phrase)
    phrase = phrase.strip("_")
    if phrase == "":
        return []
    return phrase.split("_")


def is_sensitive_key(key):
    """Return True when the normalized key contains a sensitive phrase."""
    segments = _normalize_key(key)
    for phrase in _SENSITIVE_PHRASES:
        phrase_segments = _normalize_phrase("_".join(phrase))
        n = len(phrase_segments)
        for i in range(len(segments) - n + 1):
            if segments[i:i + n] == phrase_segments:
                return True
    return False


def redact(value):
    """Deep-copy value, redacting sensitive keys with [REDACTED].

    Never mutates the input. Strings, numbers, booleans, and null pass through
    unchanged.
    """
    if isinstance(value, dict):
        result = {}
        for k, v in value.items():
            if is_sensitive_key(k):
                result[k] = "[REDACTED]"
            else:
                result[k] = redact(v)
        return result
    if isinstance(value, list):
        return [redact(item) for item in value]
    return value


def _normalize_step(step):
    """Apply defaults and validate a single step dict."""
    if not isinstance(step, dict):
        raise ValueError("step must be an object")

    try:
        result = {
            "name": step.get("name", ""),
            "required": list(step.get("required", [])),
            "inputs": dict(step.get("inputs", {})),
            "aliases": dict(step.get("aliases", {})),
        }
    except TypeError as e:
        raise ValueError(f"invalid step field: {e}") from None

    if not isinstance(result["name"], str):
        raise ValueError("step name must be a string")
    if not isinstance(result["required"], list):
        raise ValueError("step required must be a list")
    if not isinstance(result["inputs"], dict):
        raise ValueError("step inputs must be an object")
    if not isinstance(result["aliases"], dict):
        raise ValueError("step aliases must be an object")

    for item in result["required"]:
        if not isinstance(item, str):
            raise ValueError("required items must be strings")

    for _key, value in result["aliases"].items():
        if not isinstance(value, str):
            raise ValueError("alias values must be strings")

    return result


def _normalize_envelope(data):
    """Normalize parsed JSON into an envelope dict with defaulted steps."""
    if isinstance(data, list):
        return {"steps": [_normalize_step(s) for s in data]}

    if isinstance(data, dict):
        if "steps" not in data:
            raise ValueError("trace object must have a 'steps' list")
        if not isinstance(data["steps"], list):
            raise ValueError("trace 'steps' must be a list")
        steps = [_normalize_step(s) for s in data["steps"]]
        result = dict(data)
        result["steps"] = steps
        return result

    raise ValueError("trace must be a list of steps or an object with 'steps'")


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


def load_document(path):
    """One file, many runs. Return a list of normalized envelopes.

    ``.json`` accepts a step list, one envelope, or ``{"runs": [trace, ...]}``.
    ``.jsonl`` accepts one JSON value per non-empty line. Each value is
    normalized like load_trace. A file with no runs raises ValueError.
    """
    # utf-8-sig also accepts the byte order mark some Windows tools write.
    with open(path, "r", encoding="utf-8-sig") as f:
        if str(path).lower().endswith(".jsonl"):
            values = _read_jsonl(f)
        else:
            data = json.load(f)
            if isinstance(data, dict) and "runs" in data and "steps" not in data:
                values = data["runs"]
                if not isinstance(values, list):
                    raise ValueError("trace 'runs' must be a list")
            else:
                values = [data]

    if not values:
        raise ValueError("trace file has no runs")

    return [_normalize_envelope(value) for value in values]


def load_trace(path):
    """Read a trace file and return one normalized envelope.

    A file holding several runs yields the first one; see load_document.
    """
    return load_document(path)[0]


def dump_trace(envelope):
    """Return JSON with indent=2, ensure_ascii=False, single trailing newline."""
    return json.dumps(envelope, indent=2, ensure_ascii=False) + "\n"


def redact_trace(envelope):
    """Deep-copy envelope and redact every sensitive value in the document."""
    return redact(copy.deepcopy(envelope))
