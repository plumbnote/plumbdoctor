# PlumbDoctor

![PlumbDoctor — Find the first broken handoff](assets/logo.png)

![workflow-automation](https://img.shields.io/badge/workflow--automation-F6A67A?style=flat-square) ![debugging](https://img.shields.io/badge/debugging-F6A67A?style=flat-square) ![data-contracts](https://img.shields.io/badge/data--contracts-F6A67A?style=flat-square)

**Failure diagnosis for automation workflows.** A CRM sync stops after a customer record changes shape. Walk the trace in execution order to find the first missing input and inspect the evidence for a repair.

## See it run

![Animated terminal output from the included PlumbDoctor demo](assets/preview.gif)

From the repository root, run the preview with Python 3.8 or newer. It uses the standard library and a local fixture.

```sh
python demo/run.py
```

<details>
<summary>Read the demo output</summary>

```text
Inspect Load record
Inspect Sync customer
Missing input: email
Observed keys: contact_email
Candidate mapping: contact_email -> email
```

</details>

## Explore the fixture

Inspect a CRM sync → Locate a missing field → Suggest a mapping change.

Rename contact_email to email in the failed step and rerun it. The missing-field report disappears once the input satisfies the contract. Suggested mappings come from aliases supplied in the trace.

[Edit the sample input](demo/fixture.json) · [Inspect the demo source](demo/run.py)

## Roadmap

The repository currently contains the standalone preview. Planned milestones follow in implementation order.

- [ ] **Trace import** — Read exported workflow runs and redact sensitive inputs.
- [ ] **Evidence-based diagnosis** — Compare failed runs with a successful baseline and rank likely causes.
- [ ] **Repair verification** — Replay a proposed mapping against a regression fixture.

Built by [Plumbnote](https://plumbnote.com).
