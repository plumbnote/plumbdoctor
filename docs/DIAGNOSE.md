# Diagnose a failed run

`diagnose` walks the steps of a run in execution order and stops at the **first broken
handoff**: the earliest step that did not receive an input it needs, or the first step the tool
marked failed, whichever comes first.

## Get the run out of your tool

| Tool | Export |
|---|---|
| n8n | `GET /api/v1/executions/{id}?includeData=true` |
| Airflow | `GET /api/v1/dags/{dag_id}/dagRuns/{dag_run_id}/taskInstances` (task states only) |
| Agent tool calls | the chat-completions request and replies as `{"messages": [...], "tools": [...]}` |
| Anything else | write the steps yourself: [trace schema](../plumbdoctor/reference/trace.schema.json) |

Details per format: [Import formats](IMPORT-FORMATS.md). To check how PlumbDoctor read a file:

```sh
plumbdoctor import run.json
```

## Read the timeline first

```sh
plumbdoctor timeline run.json
```

One line per step with status and duration. The first broken handoff is marked
`<- first broken handoff: missing "email"` (or `: recorded error`).

## Diagnose

```sh
plumbdoctor diagnose run.json
plumbdoctor diagnose run.json --baseline good.json
```

A file with several runs: `--run N` picks the run to diagnose and `--baseline-run N` the run of
the baseline file (both default to 1).

The result:

- **Missing input** and **Observed keys**: what the step needed and what it actually received.
- **Findings**, each labelled. `CONFIRMED` is read from the trace ("the baseline run did receive
  "email" at this step"). `INFERRED` is reasoning ("the error is probably caused by the missing
  field"). Treat inferred findings as leads.
- **Candidate mappings** `SOURCE -> TARGET`, ranked by evidence: a declared alias (100), the value
  the baseline had in the missing field (80), a similar name (60), a field the baseline did not
  have (40).

Exit code `1` means broken, `0` means no broken handoff, `2` means the file could not be used.

## Machine-readable output

```sh
plumbdoctor diagnose run.json --format json
plumbdoctor diagnose run.json --format junit --out junit.xml
```

Formats: `text` (default), `json`, `markdown`, `html`, `junit`. With `--out` the extension picks
the format when `--format` is not given. See [Reports and CI](REPORTS_AND_CI.md).

## Limits

- n8n does not declare required inputs, so PlumbDoctor infers them from `$json.field`
  expressions. A missing field only counts near a recorded failure; a baseline settles which
  fields are optional.
- Airflow exports carry task states, not inputs or logs: PlumbDoctor points at the failed task
  and tells you to read its log.
- A failure with another cause (a timeout, an expired credential) is pointed at, but its cause is
  not in the trace, and the diagnosis says so.
