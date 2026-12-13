---
name: plumbdoctor
description: Find why a failed automation run broke (n8n execution, Airflow task list, agent tool-call transcript or PlumbDoctor steps) and check a field-mapping fix on recorded runs. Use when the user shares a failed workflow run or trace file, asks which step broke or what input was missing, or wants to test a mapping such as contact_email=email before changing production.
---

# PlumbDoctor

PlumbDoctor walks a recorded workflow run in execution order, stops at the first step whose
input is missing (the first broken handoff), separates what the trace CONFIRMS from what it
INFERS, ranks the fields that most likely should have filled the gap, and simulates a mapping
fix on copies of recorded runs. Everything runs locally; nothing is re-run or sent anywhere.

## MCP tools (server: `plumbdoctor mcp`)

- `list_examples` - bundled sample traces with absolute paths. Use first when the user has no
  file yet, or to show how PlumbDoctor works.
- `diagnose_run` - `trace` (path), optional `run`, `baseline` (a run that worked),
  `baseline_run`, `format` (`text` or `json`). Use to find the broken step, its missing field,
  CONFIRMED vs INFERRED findings and mapping candidates.
- `show_timeline` - `trace`, optional `run`. Use to show every step with status and duration.
- `verify_mapping` - `trace`, `mappings` (`["SOURCE=TARGET"]`), optional `regressions`
  (paths of older runs), `baseline`, `run`, `baseline_run`. Use after diagnosing, to check the
  top candidate before recommending it. The first line is `Verdict: verified`, `not verified`
  or `rejected`.
- `get_reference` - `topic` (`guide`, `workflow`, `trace-schema` or `example` with `example`
  set to a file name from `list_examples`). The same text as the `plumbdoctor://` resources
  (guide, this workflow, the trace JSON Schema, the bundled examples), for tools-only clients.
  The server also offers prompts: `diagnose_failed_run`, `check_a_fix`, `try_an_example`.

Typical flow: `diagnose_run` (with a baseline if the user has a good run) -> take the highest
candidate -> `verify_mapping` with any older runs -> report the verdict and the findings.

## Same thing from the command line

- `plumbdoctor examples` - list the sample traces.
- `plumbdoctor diagnose run.json --baseline good.json` - exit 1 when a step is broken.
- `plumbdoctor timeline run.json` - the step timeline.
- `plumbdoctor verify run.json --map contact_email=email --regression older.json` - exit 0
  only when the repair is verified.
- `plumbdoctor report run.json --map contact_email=email --out report.html` - a report file.
- `plumbdoctor diagnose run.json --format junit --out junit.xml` - one JUnit test case per
  finding (also `markdown`, `html`, `json`).
- `plumbdoctor demo` - the whole journey on a bundled n8n run.
- `plumbdoctor guide` - step-by-step tours of the app.

## Rules for the agent

- Say which findings are CONFIRMED and which are INFERRED; never present an inferred mapping
  candidate as certain. Recommend a mapping only after `verify_mapping` says `verified`.
- A verified repair is a simulation on recorded inputs: say so. Recorded errors (an API's 400,
  say) cannot be re-checked without re-running the workflow.
- Never change the user's workflow, re-run it, or call its APIs on the strength of a diagnosis;
  propose the change and let the user apply it.
- Traces can hold customer data. Do not copy trace contents anywhere beyond what the user asked
  for; the tools already mask secrets in their output.
- Only pass paths the user gave you or paths from `list_examples`.
