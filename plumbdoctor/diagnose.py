"""Evidence-based failure diagnosis."""

import re


def _names_similar(name1, name2):
    """Return True when both names (>=3 alnum chars) contain each other."""
    def normalize(n):
        n = n.lower()
        n = re.sub(r"[^a-z0-9]", "", n)
        return n

    n1 = normalize(name1)
    n2 = normalize(name2)

    if len(n1) < 3 or len(n2) < 3:
        return False

    return n1 in n2 or n2 in n1


def _rank_candidates(missing_field, inputs, aliases, baseline_steps, step_index):
    """Rank candidate source keys for the missing field."""
    candidates = {}  # source -> (score, reason)

    # Rule 1: alias, score 100
    alias_source = aliases.get(missing_field)
    if alias_source is not None and alias_source in inputs:
        candidates[alias_source] = (100, "alias")

    # Rule 2: baseline_value, score 80
    if baseline_steps is not None and step_index < len(baseline_steps):
        baseline_step = baseline_steps[step_index]
        baseline_inputs = baseline_step.get("inputs", {})
        if missing_field in baseline_inputs:
            baseline_value = baseline_inputs[missing_field]
            for source_key, source_value in inputs.items():
                if source_value == baseline_value:
                    existing = candidates.get(source_key)
                    if existing is None or 80 > existing[0]:
                        candidates[source_key] = (80, "baseline_value")

    # Rule 3: name_similarity, score 60
    for source_key in inputs:
        if _names_similar(source_key, missing_field):
            existing = candidates.get(source_key)
            if existing is None or 60 > existing[0]:
                candidates[source_key] = (60, "name_similarity")

    # Rule 4: unmapped_key, score 40
    if baseline_steps is not None and step_index < len(baseline_steps):
        baseline_step = baseline_steps[step_index]
        baseline_inputs = baseline_step.get("inputs", {})
        for source_key in inputs:
            if source_key not in baseline_inputs and source_key != missing_field:
                existing = candidates.get(source_key)
                if existing is None or 40 > existing[0]:
                    candidates[source_key] = (40, "unmapped_key")

    result = []
    for source, (score, reason) in candidates.items():
        result.append({
            "source": source,
            "target": missing_field,
            "score": score,
            "reason": reason,
        })

    result.sort(key=lambda c: (-c["score"], c["source"], c["reason"]))
    return result


def diagnose(failed_envelope, baseline_envelope=None):
    """Diagnose the first broken handoff in a failed trace.

    Returns a Diagnosis dict with keys: ok, step_index, step_name,
    missing_field, observed_keys, candidates, inspected_steps.
    """
    steps = failed_envelope["steps"]
    baseline_steps = baseline_envelope["steps"] if baseline_envelope is not None else None

    inspected_steps = []

    for index, step in enumerate(steps):
        name = step.get("name", "")
        inspected_steps.append(name)

        required = step.get("required", [])
        inputs = step.get("inputs", {})
        aliases = step.get("aliases", {})

        for field in required:
            if field not in inputs:
                observed_keys = list(inputs.keys())
                candidates = _rank_candidates(
                    field, inputs, aliases, baseline_steps, index
                )
                return {
                    "ok": False,
                    "step_index": index,
                    "step_name": name,
                    "missing_field": field,
                    "observed_keys": observed_keys,
                    "candidates": candidates,
                    "inspected_steps": inspected_steps,
                }

    return {
        "ok": True,
        "step_index": None,
        "step_name": None,
        "missing_field": None,
        "observed_keys": [],
        "candidates": [],
        "inspected_steps": inspected_steps,
    }


def format_diagnosis(diagnosis):
    """Format a Diagnosis dict as a string with a trailing newline."""
    lines = []
    for name in diagnosis["inspected_steps"]:
        lines.append(f"Inspect {name}")

    if diagnosis["ok"]:
        lines.append("No broken handoff")
    else:
        lines.append(f"Missing input: {diagnosis['missing_field']}")
        if diagnosis["observed_keys"]:
            lines.append(f"Observed keys: {', '.join(diagnosis['observed_keys'])}")
        else:
            lines.append("Observed keys:")
        for cand in diagnosis["candidates"]:
            lines.append(
                f"Candidate mapping: {cand['source']} -> {cand['target']} "
                f"({cand['reason']}, score {cand['score']})"
            )

    return "\n".join(lines) + "\n"


def diagnosis_to_dict(diagnosis):
    """Convert a Diagnosis to a JSON-serializable dict."""
    return {
        "ok": diagnosis["ok"],
        "step_index": diagnosis["step_index"],
        "step_name": diagnosis["step_name"],
        "missing_field": diagnosis["missing_field"],
        "observed_keys": diagnosis["observed_keys"],
        "candidates": diagnosis["candidates"],
        "inspected_steps": diagnosis["inspected_steps"],
    }
