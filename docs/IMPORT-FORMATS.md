# Import formats

PlumbDoctor detects the format from the file content. `plumbdoctor import FILE` shows the steps
it derived, redacted, so you can check the conversion before trusting a diagnosis.

Every importer below is tested against a fixture in [`plumbdoctor/examples`](../plumbdoctor/examples).
Those fixtures are hand-built to the documented export shapes with synthetic data. They were not
captured from live instances, so a field your version names differently is possible: please open
an issue with a redacted sample.

## Supported

### n8n execution

- **Get it:** the public REST API, `GET /api/v1/executions/{id}?includeData=true`. A list response
  (`{"data": [execution, ...]}`) or a JSON list of executions loads as several runs.
- **Recognized by:** `data.resultData.runData`.
- **Steps:** one per node run, ordered by `startTime`.
- **Status, error, timing:** `executionStatus`, `error.message` + `error.description`,
  `startTime`, `executionTime`.
- **Inputs:** the JSON of the first item the node received from its first source node
  (`source[0].previousNode`).
- **Required inputs:** n8n does not declare them. PlumbDoctor reads `$json.field`,
  `$json["field"]` and the same on `$input.item.json`, `$input.first().json` and
  `$input.last().json` in the node's expression parameters (from `workflowData.nodes`) and
  treats those top-level fields as inputs the node reads. References to another node's output
  (`$('Node').item.json.x`, `$node["Node"].json.x`) are not checked, because that output is not
  necessarily this node's input. Because that contract is inferred:
  - a missing field only counts when the run has a recorded error at or after that node;
  - when a repair is simulated with a baseline run, every node of a regression run is compared
    with it; without a baseline, a regression run with no recorded error is reported as
    "not checked";
  - with a baseline run, a field the good run also lacked is treated as optional;
  - a field in an expression with a fallback or a guard (`||`, `??`, `?.`, a ternary) is
    optional and never counts.
- **Failed executions:** when the execution has `status` `error` or `crashed`, or
  `data.resultData.error`, and no node recorded an error, the step named by
  `lastNodeExecuted` (else the last step) is marked failed with that message.
- **Limits:** only item 0 of the first input; no `$('Node').item`, `$node[...]` or `$input`
  references; code inside Code nodes is not analysed; binary data is ignored.

### OpenAI-style tool-call transcript

- **Get it:** log the request you send to a chat-completions API together with the messages that
  came back: `{"messages": [...], "tools": [...]}`.
- **Recognized by:** a top-level `messages` list (and no `steps`).
- **Steps:** one per entry in an assistant message's `tool_calls`, in order.
- **Required inputs:** `function.parameters.required` of the matching tool. This contract is
  declared, not inferred.
- **Inputs:** the call's `arguments`, parsed as JSON. Unparseable arguments mark the step failed.
- **Errors:** a `tool` message for that call whose content is a JSON object with a truthy `error`.
- **Limits:** Anthropic-style `tool_use` / `tool_result` content blocks and framework-specific
  traces (LangSmith, OpenTelemetry) are not read. Only `required` is checked, not types.

### Airflow DAG run (task states only)

- **Get it:** the stable REST API,
  `GET /api/v1/dags/{dag_id}/dagRuns/{dag_run_id}/taskInstances`.
- **Recognized by:** a top-level `task_instances` list.
- **Steps:** one per task instance, ordered by `start_date` (tasks that never started come last).
- **Status, timing:** `state`, `start_date`, `duration`.
- **Partial exports:** the API pages its results. When `total_entries` is larger than the
  number of task instances in the file, every result carries a "Partial export" warning.
- **Limits:** this export carries no task inputs, outputs or error text. PlumbDoctor shows the
  timeline and the first failed task, and says the cause is not in the trace. There are no
  candidate mappings and nothing to simulate. Read the task log for the error.

## Not supported

- **Make.** We have not found a documented export of a scenario run with each module's input and
  output bundles, so there is nothing to test an importer against. A blueprint export describes
  the scenario, not a run.
- **Zapier.** As far as we know, a Zap history export lists runs and their status without the
  data each step received, so there is no handoff to check.

For these and for home-grown pipelines, write the run in the step format from the README
(`name`, `required`, `inputs`, optional `aliases`, `status`, `error`, `started_at`,
`duration_ms`). A converter is usually a few lines of script. Contributions of importers with a
realistic fixture are welcome.
