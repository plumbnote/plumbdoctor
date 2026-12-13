# Agent tool calls: the wrong argument name

`transcript.json` is an OpenAI-style chat transcript with tool definitions. The agent called
`create_refund` with `order` where the tool's schema requires `order_id`, and the tool returned
`missing required argument: order_id`. PlumbDoctor reads each tool's `required` parameters from
the definitions and checks every call against them.

## Run it

```sh
plumbdoctor timeline transcript.json
plumbdoctor diagnose transcript.json
plumbdoctor verify transcript.json --map order=order_id
```

## What you should see

- `diagnose` exits `1`: step 2 `create_refund` is missing `order_id`, and the candidate
  `order -> order_id` is ranked by name similarity (INFERRED).
- `verify` simulates the rename on the recorded call. The fix belongs in the agent's prompt or
  tool description; PlumbDoctor never re-runs the agent.
