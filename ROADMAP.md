# Roadmap

These are directions, not promises or dates. Open an issue to argue for or against any of them.

## Next

- **Make and Zapier importers.** Today they need converting to the step format
  ([trace format](plumbdoctor/reference/trace.schema.json)).
- **A code-signed Windows build**, so SmartScreen stops warning.
- **MCP Registry and Claude Code plugin listings** go live with the first release that contains
  `server.json` and `plugins/plumbdoctor` (see [docs/CONNECT_YOUR_AGENT.md](docs/CONNECT_YOUR_AGENT.md)).

## Later

- Check n8n inputs for every item a node received, not only the first.
- Follow `$('Node')` references to another node's output in n8n expressions.
- Repairs beyond a field mapping (a renamed nested path, a type conversion).

## Not planned

- A web UI or a hosted service: traces hold customer data and stay on your machine.
- Re-running your workflow. PlumbDoctor simulates a fix on recorded inputs only.
- Telemetry of any kind.
