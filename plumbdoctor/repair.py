"""Repair simulation: apply a field mapping to recorded runs and re-check them."""

import copy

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


def verify(failed_envelope, mappings, regressions, baseline=None):
    """Simulate a repair: apply mappings to copies of recorded runs and re-check
    their inputs. Nothing is re-run, so recorded errors are not re-evaluated.

    The failed trace passes when no required input is missing afterwards. A
    regression run passes when its inputs are satisfied afterwards and the
    mapping does not conflict with it: a run that already has both fields with
    different values shows the source is not a stand-in for the target.

    baseline, when given, is a successful run used the same way diagnose uses it.

    Returns a VerifyResult dict with keys: passed, nothing_to_fix, diagnosis,
    regressions.
    """
    def check(envelope):
        return diagnose(envelope, baseline, count_status=False)

    mapped_diagnosis = check(apply_mapping(failed_envelope, mappings))
    # A run with no missing input gives a mapping nothing to repair: never "verified".
    nothing_to_fix = check(failed_envelope)["ok"]
    passed = mapped_diagnosis["ok"] and not nothing_to_fix

    regression_results = []
    for i, reg in enumerate(regressions):
        # An inferred contract with no recorded error and no baseline has
        # nothing to check against: say so instead of calling it a pass.
        checked = not (
            reg.get("contract") == "inferred" and baseline is None
            and not any(step.get("status") == "failed" for step in reg["steps"])
        )
        before_ok = check(reg)["ok"]
        after_ok = check(apply_mapping(reg, mappings))["ok"]
        conflict = any(
            source in inputs and target in inputs and inputs[source] != inputs[target]
            for source, target in mappings
            for inputs in (step.get("inputs", {}) for step in reg["steps"])
        )
        if not checked:
            outcome = "no recorded error and no baseline to compare with"
        elif conflict:
            outcome = "conflict: source and target both present with different values"
        elif not after_ok:
            outcome = "still missing an input"
        else:
            outcome = "inputs already satisfied" if before_ok else "fixed by the mapping"
        reg_ok = checked and after_ok and not conflict  # an unchecked run cannot confirm a repair
        regression_results.append({
            "index": i,
            "checked": checked,
            "before_ok": before_ok,
            "after_ok": after_ok,
            "ok": reg_ok,
            "outcome": outcome,
        })
        passed = passed and reg_ok

    return {
        "passed": passed,
        "nothing_to_fix": nothing_to_fix,
        "diagnosis": mapped_diagnosis,
        "regressions": regression_results,
    }


SIMULATION_NOTE = (
    "Simulation only: the mapping was applied to a copy of the recorded step "
    "inputs. No workflow was re-run."
)


def verify_notes(result):
    """Plain-language limits of a VerifyResult, shared by CLI, GUI and reports."""
    notes = [SIMULATION_NOTE]
    diagnosis = result.get("diagnosis") or {}
    if diagnosis.get("error_step_name") is not None:
        notes.append(
            f"The error recorded at \"{diagnosis['error_step_name']}\" cannot be "
            "re-checked without re-running the workflow."
        )
    if not diagnosis.get("ok", True) and diagnosis.get("inferred_contract"):
        notes.append(
            f"This tool does not declare required inputs, so \"{diagnosis.get('missing_field')}\" "
            "was inferred from an expression. If it is optional, pass a successful "
            "run as the baseline: fields the good run also lacked are ignored."
        )
    if result.get("nothing_to_fix"):
        notes.append(
            "The failed run has no missing input for a mapping to fill, so the mapping "
            "cannot be verified as its repair (exit 1)."
        )
    regressions = result.get("regressions") or []
    if not regressions:
        notes.append("No regression runs were checked.")
    else:
        notes.append(
            "A mapping only adds fields, so a regression run fails only when it is "
            "still missing an input afterwards or already holds both fields with "
            "different values (a conflict). A run that worked cannot fail any other way."
        )
    unchecked = unchecked_count(result)
    if unchecked:
        notes.append(
            f"{unchecked} regression run(s) were not checked: the tool does not declare "
            "required inputs and the run recorded no error, so the repair is not verified (exit 1). "
            "Give a baseline run to compare them."
        )
    return notes


def unchecked_count(result):
    """How many regression runs had nothing to check against (they do not fail a pass)."""
    return sum(1 for reg in result.get("regressions") or [] if reg.get("checked") is False)


def regression_verdict(reg):
    """passed, failed or not checked, for display."""
    if reg.get("checked") is False:
        return "not checked"
    return "passed" if reg.get("ok") else "failed"


def verify_verdict(result):
    """verified, not verified (nothing failed, but some runs could not be
    checked or the failed run had nothing to fix) or rejected. The CLI, the
    report and the app all say this."""
    if result.get("passed"):
        return "verified"
    regressions = result.get("regressions") or []
    if ((unchecked_count(result) or result.get("nothing_to_fix"))
            and (result.get("diagnosis") or {}).get("ok")
            and all(r.get("ok") or r.get("checked") is False for r in regressions)):
        return "not verified"
    return "rejected"


def verdict_word(result):
    """Pass, Not verified or Fail: the short verdict the report and the app show."""
    return {"verified": "Pass", "not verified": "Not verified"}.get(verify_verdict(result), "Fail")


def format_verify(result):
    """Format a VerifyResult as a string with a trailing newline."""
    unchecked = unchecked_count(result)
    heading = f"Repair {verify_verdict(result)} (simulated)"
    if unchecked:
        heading += f"; {unchecked} regression run(s) not checked"
    lines = [heading]
    # The step walk is noise here: the verdict and what is still missing matter.
    lines.append(format_diagnosis(dict(result["diagnosis"], inspected_steps=[])).rstrip("\n"))

    for reg in result["regressions"]:
        lines.append(f"Regression {reg['index'] + 1} {regression_verdict(reg)}: {reg['outcome']}")
    lines += verify_notes(result)

    return "\n".join(lines) + "\n"
