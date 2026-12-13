# Your own steps: an invoice run in PlumbDoctor's format

When your tool has no importer (Make, Zapier, a home-grown job runner), write the run as a list
of steps: what each step **requires**, what it **received**, and optionally the **aliases** your
workflow declares. The schema is
[`plumbdoctor/reference/trace.schema.json`](../../plumbdoctor/reference/trace.schema.json).

`invoice-run.json` has three steps. **Create invoice** requires `amount`, received
`order_total`, and declares `"aliases": {"amount": "order_total"}`, but the mapping was never
applied, so the invoice API answered `422 Unprocessable Entity: amount is required`.

## Run it

```sh
plumbdoctor timeline invoice-run.json
plumbdoctor diagnose invoice-run.json
plumbdoctor verify invoice-run.json --map order_total=amount
```

## What you should see

- `diagnose` exits `1` and ranks `order_total -> amount` first with score 100, because the step
  declares that alias.
- `verify` prints `Repair verified (simulated)` and exits `0`. It also says the recorded 422
  cannot be re-checked without running the workflow again.
