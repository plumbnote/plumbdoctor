"""Repair verification."""

import copy
import json

from .diagnose import diagnose, format_diagnosis


def apply_mapping(envelope, mappings):
    """Deep-copy envelope and apply (source, target) mappings to every step.

    For each pair, if source is a key in that step's inputs and target is not,
    set inputs[target] to a deep copy of inputs[source]. Never delete source.
    Never overwrite an existing target.
    """
    result = copy.deepcopy(envelope)

    for source, target in mappings:
        for step in result["steps"]:
            inputs = step.get("inputs", {})
            if source in inputs and target not in inputs:
                inputs[target] = copy.deepcopy(inputs[source])

    return result


def _is_trace_list(data):
    """Return True if data is a list of step objects (one trace)."""
    if not data:
        return True
    first = data[0]
    if isinstance(first, list):
        return False
    if isinstance(first, dict):
        if "steps" in first:
            return False
        return True
    return False


def _normalize_step_from_trace(step):
    """Normalize a single step using the trace module's default rules."""
    from .trace import _normalize_step

    return _normalize_step(step)


def load_regressions(path):
    """Load regression traces from a JSON file.

    Accepts:
    - a single trace (list of steps or envelope object) -> one-item list
    - a JSON list of traces (each item is a list or envelope) -> many traces
    - an object {"traces": [trace, trace, ...]} -> many traces

    Each item is normalized with the same rules as load_trace.
    """
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)

    if isinstance(data, list):
        if _is_trace_list(data):
            steps = [_normalize_step_from_trace(s) for s in data]
            return [{"steps": steps}]
        result = []
        for item in data:
            if isinstance(item, list):
                steps = [_normalize_step_from_trace(s) for s in item]
                result.append({"steps": steps})
            elif isinstance(item, dict) and "steps" in item:
                steps = [_normalize_step_from_trace(s) for s in item["steps"]]
                result.append({"steps": steps})
            else:
                raise ValueError(
                    "trace must be a list of steps or an object with 'steps'"
                )
        return result

    if isinstance(data, dict) and "traces" in data:
        result = []
        for item in data["traces"]:
            if isinstance(item, list):
                steps = [_normalize_step_from_trace(s) for s in item]
                result.append({"steps": steps})
            elif isinstance(item, dict) and "steps" in item:
                steps = [_normalize_step_from_trace(s) for s in item["steps"]]
                result.append({"steps": steps})
            else:
                raise ValueError(
                    "trace must be a list of steps or an object with 'steps'"
                )
        return result

    # single trace (envelope with 'steps' list)
    if isinstance(data, dict) and "steps" in data:
        steps = [_normalize_step_from_trace(s) for s in data["steps"]]
        return [{"steps": steps}]

    raise ValueError("trace must be a list of steps or an object with 'steps'")


def verify(failed_envelope, mappings, regressions):
    """Verify that mappings fix the failed trace and don't break regressions.

    Returns a VerifyResult dict with keys: passed, diagnosis, regressions.
    """
    mapped_failed = apply_mapping(failed_envelope, mappings)
    mapped_diagnosis = diagnose(mapped_failed)

    passed = mapped_diagnosis["ok"]

    regression_results = []
    for i, reg in enumerate(regressions):
        before_ok = diagnose(reg)["ok"]
        mapped_reg = apply_mapping(reg, mappings)
        after_ok = diagnose(mapped_reg)["ok"]
        reg_ok = before_ok and after_ok

        regression_results.append({
            "index": i,
            "before_ok": before_ok,
            "after_ok": after_ok,
            "ok": reg_ok,
        })

        if not reg_ok:
            passed = False

    return {
        "passed": passed,
        "diagnosis": mapped_diagnosis,
        "regressions": regression_results,
    }


def format_verify(result):
    """Format a VerifyResult as a string with a trailing newline."""
    if result["passed"]:
        lines = ["Repair verified"]
    else:
        lines = ["Repair rejected"]

    lines.append(format_diagnosis(result["diagnosis"]).rstrip("\n"))

    for reg in result["regressions"]:
        if not reg["ok"]:
            lines.append(f"Regression {reg['index']} failed")

    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    pass