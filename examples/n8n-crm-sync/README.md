# n8n: a CRM sync that lost the email field

A nightly n8n workflow copies CRM contacts to Mailchimp. A CRM change renamed `email` to
`contact_email`, so the **Add Mailchimp subscriber** node failed with "Please provide a valid
email address". The error shows up at step 4; the cause is the field that never arrived there.

| File | What it is |
|---|---|
| `failed.json` | The failed n8n execution (from `GET /api/v1/executions/{id}?includeData=true`) |
| `good.json` | An earlier execution that worked: the baseline |
| `older-runs.json` | Two older executions, to check that a fix does not break them |

## Run it

```sh
plumbdoctor timeline failed.json
plumbdoctor diagnose failed.json --baseline good.json
plumbdoctor verify failed.json --map contact_email=email --baseline good.json --regression older-runs.json
```

## What you should see

- `timeline` marks step 4 as the first broken handoff: missing `"email"`.
- `diagnose` exits `1`. With the baseline it can say `[CONFIRMED] The baseline run did receive
  "email" at this step.` and ranks `contact_email -> email` first (score 80): `contact_email`
  holds the value the good run had in `email`.
- `verify` prints `Repair verified (simulated)`, with both older runs passing, and exits `0`.
  It is a simulation on recorded inputs: make the change in n8n and run the workflow to be sure.
