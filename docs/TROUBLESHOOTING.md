# Troubleshooting

Every error is one line starting with `plumbdoctor: error:` and says what to do next. Add
`--debug` (or set `PLUMB_DEBUG=1`) to see the traceback behind it. Exit codes: `0` success,
`1` the check found something, `2` usage or input error, `3` runtime error, `130` interrupted.

## Error messages

**`file not found: run.json (check the path; 'plumbdoctor examples' lists sample traces to try)`**
The path is wrong, or relative to a different folder. Quote paths with spaces.

**`not a supported trace: expected a PlumbDoctor 'steps' list, an n8n execution, an Airflow task-instance list or an OpenAI-style tool-call transcript`**
The file is JSON but not a format PlumbDoctor knows. Check how to export your tool's run in
[Import formats](IMPORT-FORMATS.md). Make and Zapier runs are not imported: convert them to the
step format ([trace schema](../plumbdoctor/reference/trace.schema.json), example in
[`examples/custom-steps`](../examples/custom-steps/)).

**`the trace has no steps, so there is nothing to diagnose. Check that the export is complete.`**
The export is empty. For n8n, fetch the execution with `?includeData=true`.

**`invalid JSON: ...`** The file is cut off or is not JSON. Open it in an editor at the line and
column given.

**`--run must be between 1 and N for this file`** The file holds N runs; pick one of them.

**`report file name must end in .json, .md, .html or .xml (JUnit), or give --format`**
Use one of those extensions, or add `--format json|markdown|html|junit`.

**`warning: SOURCE 'x' does not occur in any step of the trace`** The left side of `--map` is
not a field the run received. Check the spelling against `Observed keys` in `diagnose`.

## The diagnosis looks wrong

1. Run `plumbdoctor import YOUR-RUN.json`: it prints the steps PlumbDoctor derived from your
   export, redacted. Most surprises come from an export read differently than you expected.
2. Give a baseline: `plumbdoctor diagnose failed.json --baseline good.json`. For n8n the required
   inputs are inferred from expressions, and a good run tells PlumbDoctor which fields are
   really optional.
3. Still wrong? Open an issue with a redacted, synthetic version of the trace.

## "Repair not verified" or "rejected"

- `rejected`: after the mapping the failed run is still missing an input (often the next field
  down the line). Run `diagnose` again and add a second `--map`.
- `not verified`: some regression runs could not be checked. For n8n, give `--baseline`;
  without one, a regression run with no recorded error cannot be checked.
- A recorded error (an API's 400) stays recorded: the report says it cannot be re-checked
  without re-running the workflow.

## The desktop app

- **`plumbdoctor-gui` says the gui extra is missing.** `pipx install "plumbdoctor[gui]"` (or
  `pip install "plumbdoctor[gui]"`).
- **"AI: off" in the sidebar.** The AI hook is optional and off until you set up a provider in
  PlumbCenter → Providers; click **turn on** next to it for the steps, or see the README,
  "Optional AI hook".
- **An update notice appears.** The app checks GitHub Releases at most once a day. Turn it off
  with `PLUMBDOCTOR_NO_UPDATE_CHECK=1` or **Turn the update check on or off** in the `Ctrl+K`
  palette. See [Privacy](PRIVACY.md).
- **Lost?** Click **Guide** in the sidebar (or press ? or F1) for guided tours, or run `plumbdoctor guide`.

## The MCP server

- **The client shows no PlumbDoctor tools.** Restart the client after `plumbdoctor mcp setup`.
  The config must point at a Python that has PlumbDoctor installed: `plumbdoctor mcp setup
  --client NAME --print` shows the command it will run.
- **The Claude Code plugin cannot start the server.** It runs `uvx`: install
  [uv](https://docs.astral.sh/uv/), or use `plumbdoctor mcp setup --client claude-code` instead.

## FAQ

**Does PlumbDoctor upload my traces?** No. Everything runs locally. The only network calls are
the optional AI hook, which you configure yourself, which asks before every request and only
receives the redacted diagnosis (which includes the recorded error text), and the desktop app's
daily update check, which sends no data. Details: [Privacy](PRIVACY.md).

**Which automation tools does it support?** n8n executions, Airflow task-instance lists (states
only) and OpenAI-style tool-call transcripts are read directly. Anything else needs converting to
the small step format. See [Import formats](IMPORT-FORMATS.md).

**Does "Repair verified" mean my workflow is fixed?** No. It means the mapping fills the missing
input in the recorded runs you gave it. You still make the change in your tool and run it.

**Can I use it in CI?** Yes. `plumbdoctor diagnose` exits `1` on a broken run and `2` on an empty
trace; `--format junit --out junit.xml` gives one JUnit test case per finding, and there is a
[GitHub Action](GITHUB_ACTION.md). See [Reports and CI](REPORTS_AND_CI.md).

**Why a desktop app instead of a web UI?** Traces often hold customer data. A native app with no
server and no web view keeps that data on your machine.
