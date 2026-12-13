# Connect your agent

PlumbDoctor ships a local MCP server, `plumbdoctor mcp` (stdio, standard library only). Your AI
client starts it on your machine; it reads the trace files you name and sends nothing anywhere.
No AI provider is called by PlumbDoctor itself.

## Claude Code: install the plugin (one step)

```text
/plugin install plumbdoctor --marketplace plumbnote/plumbdoctor
```

That works in Claude Code 2.1.275 or later. From a terminal, or on an older Claude Code:

```sh
claude plugin install plumbdoctor --marketplace plumbnote/plumbdoctor
```

The plugin (in [`plugins/plumbdoctor`](../plugins/plumbdoctor/)) adds the MCP server and the
PlumbDoctor skill. It starts the server with `uvx plumbdoctor@VERSION mcp`, so it needs
[uv](https://docs.astral.sh/uv/); uvx fetches PlumbDoctor from PyPI on first use.

## Any client: one setup command

If PlumbDoctor is installed (`pipx install plumbdoctor`), let it write or print the config:

```sh
plumbdoctor mcp setup
```

lists every client and changes nothing. Then pick yours:

| Client | Command | What it does |
|---|---|---|
| Claude Desktop | `plumbdoctor mcp setup --client claude-desktop` | writes its config, keeps a `.bak` |
| Cursor | `plumbdoctor mcp setup --client cursor` | writes `~/.cursor/mcp.json` |
| Gemini CLI | `plumbdoctor mcp setup --client gemini` | writes `~/.gemini/settings.json` |
| Claude Code | `plumbdoctor mcp setup --client claude-code` | prints the `claude mcp add` command |
| Codex CLI | `plumbdoctor mcp setup --client codex` | prints the `codex mcp add` command |
| OpenCode | `plumbdoctor mcp setup --client opencode` | prints the `opencode mcp add` command |
| VS Code | `plumbdoctor mcp setup --client vscode` | prints the `.vscode/mcp.json` snippet |

Add `--print` to see the JSON without writing it, and restart the client afterwards.

Without installing anything but uv, any client that takes a command can run
`uvx plumbdoctor mcp`. PlumbDoctor is also described for the
[MCP Registry](https://registry.modelcontextprotocol.io) as `io.github.plumbnote/plumbdoctor`
([`server.json`](../server.json)); the listing is published by the release workflow.

## What the server offers

**Tools** (all read-only):

| Tool | Use it to |
|---|---|
| `diagnose_run` | find the first broken step, its missing input, CONFIRMED vs INFERRED findings and ranked mapping candidates |
| `show_timeline` | list the steps in order with status and duration |
| `list_examples` | get the bundled sample traces with their paths, to try it with no file of your own |
| `verify_mapping` | simulate `SOURCE=TARGET` mappings on the failed run and older runs: verified or not |
| `get_reference` | read the guide, the agent workflow, the trace JSON Schema or an example, for clients without resources |

**Resources:** `plumbdoctor://docs/guide` (the step-by-step tours), `plumbdoctor://docs/workflow`
(how an agent should use PlumbDoctor), `plumbdoctor://schema/trace` (the trace JSON Schema) and
`plumbdoctor://examples/{name}` (each bundled trace).

**Prompts:** `diagnose_failed_run` (a trace path, optional baseline), `check_a_fix` (a trace and
a `SOURCE=TARGET` mapping, optional regressions file) and `try_an_example` (no arguments).

The server also sends **instructions** when a client connects, with the typical flow:
diagnose, take the top candidate, verify it, report which findings are confirmed.

## The skill on its own

```sh
plumbdoctor skill install
```

puts the PlumbDoctor skill in `~/.claude/skills` for Claude Code. For Claude.ai or Claude
Desktop, zip the folder holding the file that `plumbdoctor skill path` prints and upload it.

## Try it

Ask your agent: *"Use PlumbDoctor on its bundled n8n example: find the broken step and check
the best fix."* Or run the `try_an_example` prompt.

## Not supported

ChatGPT and Grok only connect to MCP servers on the internet, which PlumbDoctor does not offer.
