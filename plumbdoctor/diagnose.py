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


REASONS = {
    "alias": "the step declares this field as an alias of the missing one",
    "baseline_value": "it holds the value the baseline run had in the missing field",
    "name_similarity": "the field names are similar",
    "unmapped_key": "the baseline run did not have this field at this step",
}


def _baseline_step(baseline_steps, name, index):
    """The baseline step with the same name, preferring the same position.

    None when no step shares the name: a different step at the same position
    says nothing about this one.
    """
    if baseline_steps is None:
        return None
    by_index = baseline_steps[index] if index < len(baseline_steps) else None
    if by_index is not None and by_index.get("name") == name:
        return by_index
    return next((s for s in baseline_steps if name and s.get("name") == name), None)


def _is_evidence(value):
    """A baseline value specific enough to identify a field: a non-empty string or a number."""
    if isinstance(value, bool):
        return False
    return isinstance(value, (int, float)) or (isinstance(value, str) and value != "")


def _rank_candidates(missing_field, inputs, aliases, baseline_step):
    """Rank candidate source keys for the missing field."""
    candidates = {}  # source -> (score, reason)

    def offer(source, score, reason):
        if source not in candidates or score > candidates[source][0]:
            candidates[source] = (score, reason)

    alias_source = aliases.get(missing_field)
    if alias_source is not None and alias_source in inputs:
        offer(alias_source, 100, "alias")

    baseline_inputs = baseline_step.get("inputs", {}) if baseline_step else None
    if baseline_inputs is not None and _is_evidence(baseline_inputs.get(missing_field)):
        expected = baseline_inputs[missing_field]
        for source_key, source_value in inputs.items():
            # Same type and value: None == None or True == 1 is no evidence.
            if type(source_value) is type(expected) and source_value == expected:
                offer(source_key, 80, "baseline_value")

    for source_key in inputs:
        if _names_similar(source_key, missing_field):
            offer(source_key, 60, "name_similarity")

    if baseline_inputs is not None:
        for source_key in inputs:
            if source_key not in baseline_inputs and source_key != missing_field:
                offer(source_key, 40, "unmapped_key")

    result = [
        {"source": source, "target": missing_field, "score": score, "reason": reason}
        for source, (score, reason) in candidates.items()
    ]
    result.sort(key=lambda c: (-c["score"], c["source"], c["reason"]))
    return result


def _findings(steps, broken, field, missing, error_index, baseline_step, candidates, inferred):
    """Explain the diagnosis as findings tagged confirmed (read from the trace)
    or inferred (PlumbDoctor's reasoning, not proven)."""
    findings = []

    def add(level, text):
        findings.append({"level": level, "text": text})

    def label(index):
        return f"Step {index + 1} \"{steps[index].get('name', '')}\""

    if field is not None:
        observed = ", ".join(steps[broken].get("inputs", {})) or "none"
        verb = "reads" if inferred else "requires"
        add("confirmed", f"{label(broken)} {verb} input \"{field}\", which it did not "
                         f"receive. Fields it received: {observed}.")
        others = [name for name in missing if name != field]
        if others:
            # For an inferred contract only the absence is a fact, not the need.
            add("inferred" if inferred else "confirmed",
                f"The same step is also missing: {', '.join(others)}.")
        if inferred and baseline_step is None:
            add("inferred", f"This tool does not declare required inputs: \"{field}\" is read "
                            "by an expression, so it may be optional. Give a successful run as "
                            "the baseline to tell.")
        if baseline_step is not None and field in baseline_step.get("inputs", {}):
            add("confirmed", f"The baseline run did receive \"{field}\" at this step.")
    if error_index is not None:
        text = steps[error_index].get("error") or "no error text recorded"
        add("confirmed", f"{label(error_index)} recorded an error: {text}")
    if field is not None and error_index is not None:
        where = "this step" if error_index == broken else label(error_index)
        add("inferred", f"The error at {where} is probably caused by the missing "
                        f"\"{field}\": it is the earliest input problem in the run.")
    if field is None and error_index is not None:
        add("inferred", "No checked input is missing, so the trace does not "
                        "show why this step failed. Check the tool's own log for it.")
    for cand in candidates[:1]:
        add("inferred", f"\"{cand['source']}\" probably should feed \"{field}\": "
                        f"{REASONS[cand['reason']]} (score {cand['score']}).")
    if field is not None and not candidates:
        add("inferred", f"No received field looks like \"{field}\". An upstream step "
                        "probably stopped producing it.")
    return findings


def diagnose(failed_envelope, baseline_envelope=None, count_status=True):
    """Diagnose the first broken handoff in a failed trace.

    A handoff is broken when a step did not receive an input it requires. A
    step the tool itself marked failed also makes the run not ok, unless
    count_status is False (used when simulating a repair: a recorded error
    cannot change without re-running the workflow).

    For a trace whose required inputs were inferred from expressions
    ("contract": "inferred"), a missing input only counts when the run has a
    recorded failure at or after that step (or, when count_status is False,
    a baseline is given) and the baseline, if given, did receive the field.
    Otherwise an optional reference would look like a break.

    When the broken step misses several inputs, missing_field is the one with
    the strongest candidate (ties: the first required), and missing_fields
    lists them all.

    Returns a Diagnosis dict with keys: ok, step_index, step_name,
    missing_field, missing_fields, inferred_contract, observed_keys, candidates,
    inspected_steps, error_step_index, error_step_name, error, findings.
    """
    steps = failed_envelope["steps"]
    baseline_steps = baseline_envelope["steps"] if baseline_envelope is not None else None
    inferred = failed_envelope.get("contract") == "inferred"
    error_index = next(
        (i for i, step in enumerate(steps) if step.get("status") == "failed"), None
    )
    # Steps whose inputs are worth checking.
    if inferred and error_index is not None:
        check_until = error_index
    elif inferred:
        # No recorded failure: without a good run to compare with, a field an
        # expression reads may be optional, so nothing is checked. When
        # simulating against a baseline, every step is compared with it.
        check_until = len(steps) - 1 if not count_status and baseline_steps is not None else -1
    elif count_status and error_index is not None:
        check_until = error_index
    else:
        check_until = len(steps) - 1

    inspected_steps = []
    broken = field = baseline_step = None
    missing, candidates = [], []
    for index, step in enumerate(steps):
        inspected_steps.append(step.get("name", ""))
        if index <= check_until:
            inputs = step.get("inputs", {})
            baseline_step = _baseline_step(baseline_steps, step.get("name", ""), index)
            baseline_inputs = baseline_step.get("inputs", {}) if baseline_step else None
            missing = [
                required for required in step.get("required", [])
                if required not in inputs
                # inferred contract and the good run lacked it too: an optional reference
                and not (inferred and baseline_inputs is not None
                         and required not in baseline_inputs)
            ]
            if missing:
                ranked = [
                    _rank_candidates(name, inputs, step.get("aliases", {}), baseline_step)
                    for name in missing
                ]
                best = max(range(len(missing)),
                           key=lambda i: ranked[i][0]["score"] if ranked[i] else 0)
                broken, field, candidates = index, missing[best], ranked[best]
        if broken is not None or (count_status and index == error_index):
            break

    failed = count_status and error_index is not None
    at = broken if broken is not None else (error_index if failed else None)
    warnings = failed_envelope.get("warnings")
    return {
        # Set by an importer when the export is incomplete: shown with every result.
        "warnings": [str(w) for w in warnings] if isinstance(warnings, list) else [],
        "ok": at is None,
        "step_index": at,
        "step_name": steps[at].get("name", "") if at is not None else None,
        "missing_field": field,
        "missing_fields": missing if broken is not None else [],
        "inferred_contract": inferred,
        "observed_keys": list(steps[at].get("inputs", {})) if at is not None else [],
        "candidates": candidates,
        "inspected_steps": inspected_steps,
        "error_step_index": error_index,
        "error_step_name": steps[error_index].get("name", "") if error_index is not None else None,
        "error": steps[error_index].get("error", "") if error_index is not None else None,
        "findings": _findings(
            steps, broken, field, missing, error_index if count_status else None,
            baseline_step if broken is not None else None, candidates, inferred,
        ) if at is not None else [],
    }


def format_findings(diagnosis):
    """One "[CONFIRMED] ..." or "[INFERRED] ..." line per finding."""
    return [f"[{f['level'].upper()}] {f['text']}" for f in diagnosis.get("findings") or []]


def format_diagnosis(diagnosis):
    """Format a Diagnosis dict as a string with a trailing newline."""
    lines = []
    for name in diagnosis["inspected_steps"]:
        lines.append(f"Inspect {name}")

    if diagnosis["ok"]:
        lines.append("No broken handoff")
    else:
        if diagnosis["missing_field"] is None:
            lines.append(f"Recorded error at: {diagnosis['step_name']}")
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
        lines += format_findings(diagnosis)
    lines += [f"Warning: {text}" for text in diagnosis.get("warnings") or []]

    return "\n".join(lines) + "\n"


def format_duration(ms):
    """412 ms, 12.3 s, 4 min 5 s, 1 h 2 min: never scientific notation."""
    if ms < 1000:
        return f"{ms:g} ms"
    seconds = ms / 1000
    if seconds < 60:
        return f"{seconds:.1f} s"
    minutes, seconds = divmod(round(seconds), 60)
    if minutes < 60:
        return f"{minutes} min {seconds} s"
    hours, minutes = divmod(minutes, 60)
    return f"{hours} h {minutes} min"


def format_timeline(envelope, diagnosis=None):
    """The run as a table: one line per step in execution order."""
    diagnosis = diagnosis or {}
    lines = [" #  Status           Time      Step"]
    for index, step in enumerate(envelope["steps"]):
        status = step.get("status") or "-"
        duration = step.get("duration_ms")
        took = format_duration(duration) if duration is not None else "-"
        note = ""
        if not diagnosis.get("ok", True) and index == diagnosis.get("step_index"):
            field = diagnosis.get("missing_field")
            note = "   <- first broken handoff" + (
                f": missing \"{field}\"" if field is not None else ": recorded error"
            )
        lines.append(
            f"{index + 1:>2}  {status.upper() if status == 'failed' else status:<15}  "
            f"{took:<8}  {step.get('name', '')}{note}"
        )
    lines += [f"Warning: {text}" for text in diagnosis.get("warnings") or []]
    return "\n".join(lines) + "\n"
