# Quickstart

From nothing to a diagnosed run and a checked fix, in about five minutes. You need Python 3.11
or newer.

## 1. Install

```sh
pipx install "plumbdoctor[gui]"
```

No pipx? `pip install "plumbdoctor[gui]"` works too, or use the one-line installers in the
[README](../README.md#install). Leave out `[gui]` for the command line only (no dependencies).
Check it:

```sh
plumbdoctor --version
```

## 2. See it work on a bundled run

```sh
plumbdoctor demo
```

No account, key or config. It runs the real engine on a synthetic n8n run: it finds the step
that lost its `email` field, proposes `contact_email -> email`, simulates that fix on the failed
run and two older runs, and writes an HTML report to a temp file (the last lines say where).

## 3. Diagnose a failed run

Export the run from your tool (how: [Import formats](IMPORT-FORMATS.md)), then:

```sh
plumbdoctor diagnose failed-run.json
```

No export yet? `plumbdoctor examples` lists the bundled n8n, Airflow and tool-call traces with a
ready command for each, and [`examples/`](../examples/) has runnable cases.

Read the output top to bottom:

- `Inspect ...` lines: the steps checked, in execution order.
- `Missing input: email`: the first step that did not get an input it needs. That is the
  **first broken handoff**, which is often earlier than the step that shows the error.
- `[CONFIRMED]` findings are read straight from the trace. `[INFERRED]` findings are
  PlumbDoctor's reasoning: check them.
- `Candidate mapping: SOURCE -> TARGET`: fields that probably should have filled the gap, ranked.

The exit code is `1` when the run is broken and `0` when it is not.

## 4. Compare with a run that worked

Export a successful run of the same workflow and pass it as the baseline. Evidence gets much
stronger: a field that holds the value the good run had in the missing field ranks first.

```sh
plumbdoctor diagnose failed-run.json --baseline good-run.json
```

## 5. Check the fix before you change the workflow

```sh
plumbdoctor verify failed-run.json --map contact_email=email --baseline good-run.json --regression older-runs.json
```

`Repair verified (simulated)` and exit `0` mean the mapping fills the missing input in the failed
run and breaks none of the older runs. It is a simulation on a copy of the recorded inputs:
nothing is re-run. Make the change in your tool, then run the workflow.

## 6. Keep a report

```sh
plumbdoctor report failed-run.json --map contact_email=email --out report.html
```

`.md`, `.json` and `.xml` (JUnit) work too. See [Reports and CI](REPORTS_AND_CI.md).

## 7. Or do it all in the desktop app

```sh
plumbdoctor-gui failed-run.json
```

Click through **Trace → Evidence → Repair**. Press **?** for guided tours of each screen; the
same tours are in the terminal:

```sh
plumbdoctor guide start
```

## Next

- [Diagnose a failed run](DIAGNOSE.md) and [Verify a repair](REPAIR.md) in depth.
- [Connect your agent](CONNECT_YOUR_AGENT.md): use PlumbDoctor from Claude, Cursor or VS Code.
- [Troubleshooting](TROUBLESHOOTING.md) when something does not look right.
