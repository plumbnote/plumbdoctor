# Reports and CI

## Report formats

| Format | `--format` | Extension | For |
|---|---|---|---|
| Markdown | `markdown` | `.md` | job summaries, pull request comments, tickets |
| HTML | `html` | `.html` | a standalone page; escaped, no scripts, loads nothing |
| JSON | `json` | `.json` | other tools |
| JUnit XML | `junit` | `.xml` | CI test views |

Two commands write them:

```sh
plumbdoctor diagnose run.json --baseline good.json --out junit.xml
plumbdoctor report run.json --map contact_email=email --format markdown --out report.md
```

`diagnose --out` writes the diagnosis (also `--format text` to stdout, the default). `report`
adds the mapping and its verification when you give `--map`. With `--out`, the extension picks
the format unless `--format` is given.

## JUnit: one finding, one test case

Each diagnosis finding becomes one `<testcase>`. In a broken run every finding is a `<failure>`
whose `type` is `CONFIRMED` or `INFERRED` and whose message is the finding, so a CI test view
lists the evidence line by line. A run with no broken handoff is one passing test case
(`No broken handoff`). `report` with `--map` adds one test case for the repair, failing unless
it is verified. Import warnings go to `<system-out>`.

## Exit codes

| Code | `diagnose` | `verify` |
|---|---|---|
| 0 | no broken handoff | repair verified |
| 1 | broken handoff | rejected, or not verified |
| 2 | usage or input error (bad, empty or missing file) | same |
| 3 | runtime error (a write failed, an internal error) | same |

Writing a report does not change the exit code: `diagnose --out junit.xml` on a broken run still
exits `1`, after writing the file.

## GitHub Actions

Use the [PlumbDoctor Action](GITHUB_ACTION.md): it installs from PyPI, writes all four reports,
adds the Markdown to the job summary and can comment on the pull request. Elsewhere:

```sh
pip install plumbdoctor
plumbdoctor diagnose run.json --out junit.xml   # exits 1 when the run is broken
```
