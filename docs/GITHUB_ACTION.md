# GitHub Action

The PlumbDoctor Action ([`action.yml`](../action.yml)) installs PlumbDoctor from PyPI, runs
`plumbdoctor diagnose` on a run export, writes Markdown, HTML, JUnit and JSON reports, adds the
Markdown to the job summary, uploads the reports as an artifact and can post one results comment
on the pull request (updated in place on later pushes).

## Use it

```yaml
name: Diagnose the nightly run
on:
  workflow_dispatch:
  pull_request:
permissions:
  contents: read
  pull-requests: write   # only for the pull request comment
jobs:
  diagnose:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
      - uses: plumbnote/plumbdoctor@main
        with:
          trace: runs/failed.json
          baseline: runs/good.json
```

Pin `@main` to a release tag once a release containing `action.yml` exists. The Action is a
composite action and runs on Linux, Windows and macOS runners.

## Inputs

| Input | Default | What it does |
|---|---|---|
| `trace` | required | The run export to diagnose |
| `baseline` | | A run that worked, to compare against |
| `run` | | Which run, in a file with several (default 1) |
| `out` | `plumbdoctor-report` | Directory for `report.md`, `report.html`, `junit.xml`, `report.json` |
| `summary` | `true` | Add the Markdown report to the job summary |
| `comment` | `auto` | Pull request comment: `auto` (pull request events only), `true` or `false` |
| `github-token` | `github.token` | Token for the comment |
| `upload` | `true` | Upload the report directory as an artifact |
| `artifact-name` | `plumbdoctor-report` | Artifact name; also keys the comment, so two jobs keep two comments |
| `fail-on-broken` | `true` | Fail the step on a broken handoff; `false` only reports |
| `package` | `plumbdoctor` | What pip installs, e.g. `plumbdoctor==1.3.0` |
| `python-version` | `3.12` | Python for PlumbDoctor (3.11 or later) |

## Outputs

| Output | Value |
|---|---|
| `broken` | `true` when the run has a broken handoff |
| `exit-code` | `0` no broken handoff, `1` broken, `2` bad input, `3` internal error |
| `report-dir` | The `out` directory |

A bad or missing trace (exit `2` or `3`) always fails the step.

## Notes

- On pull requests from forks the token is read-only: the Action prints a warning instead of a
  comment, and the job is not failed for it.
- Reports mask secrets but contain your trace data; the comment and artifact are visible to
  everyone who can read the repository.
- The `--out` and `--format junit` options the Action uses arrive in the release after 1.2.0.
  Until that is on PyPI, set `package` to this repository:
  `package: "plumbdoctor @ git+https://github.com/plumbnote/plumbdoctor"`.
- This repository tests the Action on every pull request: [`.github/workflows/action.yml`](../.github/workflows/action.yml).
