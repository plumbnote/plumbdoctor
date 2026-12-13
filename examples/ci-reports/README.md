# Reports for CI: Markdown, HTML, JSON and JUnit

The n8n run from [`../n8n-crm-sync`](../n8n-crm-sync/), written in every report format.
`--out` picks the format from the extension (`.md`, `.html`, `.json`, `.xml` for JUnit), or
give `--format`. Secrets are masked in every format.

## Run it

```sh
plumbdoctor diagnose ../n8n-crm-sync/failed.json --baseline ../n8n-crm-sync/good.json --out junit.xml
plumbdoctor diagnose ../n8n-crm-sync/failed.json --baseline ../n8n-crm-sync/good.json --format markdown --out summary.md
plumbdoctor report ../n8n-crm-sync/failed.json --baseline ../n8n-crm-sync/good.json --map contact_email=email --regression ../n8n-crm-sync/older-runs.json --out report.html
plumbdoctor report ../n8n-crm-sync/failed.json --map contact_email=email --format json --out report.json
```

## What you should see

- `junit.xml` holds one `<testcase>` per diagnosis finding, each a `<failure>` typed `CONFIRMED`
  or `INFERRED`, so a CI test view lists the evidence line by line. A healthy run is one passing
  test case. Both `diagnose` commands exit `1` because the run is broken.
- `summary.md` is what the [GitHub Action](../../docs/GITHUB_ACTION.md) adds to the job summary.
- `report.html` and `report.json` also include the verification of `contact_email -> email`; in
  JUnit (`report ... --out report.xml`) it becomes one more test case.
