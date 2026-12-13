# Verify a repair

PlumbDoctor's repair is a **field mapping**: `SOURCE=TARGET` copies the value the step received
as `SOURCE` into the missing `TARGET`. `verify` applies it to a *copy* of the recorded inputs and
diagnoses the run again. Your workflow is never re-run and its APIs are never called.

## Check the fix on the failed run

```sh
plumbdoctor verify failed.json --map contact_email=email
```

- `Repair verified (simulated)`, exit `0`: the mapping fills the gap and no other input is missing.
- `Repair rejected (simulated)`, exit `1`: the run is still broken; the output shows the next
  missing input. Add another `--map` for it.

## Check it does not break older runs

```sh
plumbdoctor verify failed.json --map contact_email=email --baseline good.json --regression older-runs.json
```

`--regression` takes a file of older runs and can be repeated. Each run reports `fixed`,
`already satisfied`, `still missing`, `conflict` (it holds both fields with different values) or
`not checked`. A mapping only adds fields, so a run can only fail by staying broken or by a
conflict. For n8n, give `--baseline`: without it, a regression run with no recorded error
cannot be checked, and the repair is `not verified` (exit `1`).

## Keep the evidence

```sh
plumbdoctor report failed.json --map contact_email=email --regression older-runs.json --out report.html
```

The report holds the diagnosis, the mapping and the verification. Formats: `.html`, `.md`,
`.json`, `.xml` (JUnit), or `--format`. Secrets are masked; personal data is not, so read a
report before you share it.

## In the desktop app

On the **Repair** screen: **Simulate mapping**, then **Choose regression runs…** and **Check
regression runs**, then export. `plumbdoctor guide repair` (or **?** in the app) walks through it.

## What "verified" does not mean

It does not mean the workflow is fixed. A recorded error (an API's 400) cannot be re-checked
without running the workflow again; the output says so. Make the change in your tool and run it.
