# PlumbDoctor

PlumbDoctor finds the **first broken handoff** in a failed automation run (n8n, Airflow, agent
tool calls or its own step format) and checks a field-mapping fix on recorded runs, all on your
machine. Command line, native desktop app, MCP server for AI clients, and a GitHub Action.

```sh
pipx install "plumbdoctor[gui]"
plumbdoctor demo
```

## Start here

- [Quickstart](QUICKSTART.md): install, diagnose, compare with a good run, verify a fix.
- [Diagnose a failed run](DIAGNOSE.md) and [Verify a repair](REPAIR.md).
- [Reports and CI](REPORTS_AND_CI.md): Markdown, HTML, JSON and JUnit, plus the
  [GitHub Action](GITHUB_ACTION.md).
- [Connect your agent](CONNECT_YOUR_AGENT.md): the MCP server, the Claude Code plugin and the skill.
- [Import formats](IMPORT-FORMATS.md): how to export a run from n8n, Airflow or an agent.
- [Examples](../examples/): runnable cases with synthetic data.
- [Benchmark](BENCHMARK.md): how long a diagnosis takes, measured.
- [Troubleshooting](TROUBLESHOOTING.md), [Privacy](PRIVACY.md), [Blog](blog/2026-12-13-plumbdoctor-1-2-0.md).

In the desktop app, press **?** for guided tours; `plumbdoctor guide` prints the same steps.

These pages follow the `main` branch. JUnit reports, `diagnose --out`, `plumbdoctor guide`, the
desktop update check and the MCP resources, prompts and `get_reference` tool arrive in the first
release after 1.2.0.
