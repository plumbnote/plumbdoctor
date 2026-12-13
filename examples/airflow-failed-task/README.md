# Airflow: a failed task with no error text

`dag-run.json` is an Airflow task-instance list
(`GET /api/v1/dags/{dag_id}/dagRuns/{dag_run_id}/taskInstances`). The `validate_schema` task
failed on its third try, and two downstream tasks were marked `upstream_failed`.

## Run it

```sh
plumbdoctor timeline dag-run.json
plumbdoctor diagnose dag-run.json
```

## What you should see

- `timeline` marks `validate_schema` as the first broken handoff (a recorded error) and shows the
  downstream tasks as `upstream_failed`, so you look at the right task first.
- `diagnose` exits `1` and is honest about its limits: the Airflow API exports task states, not
  inputs or log text, so it says `No checked input is missing, so the trace does not show why
  this step failed. Check the tool's own log for it.`
