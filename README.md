# PlumbDoctor

<!-- mcp-name: io.github.plumbnote/plumbdoctor -->

<div align="center">

![PlumbDoctor: find the first broken handoff](assets/logo.png)

![Animated terminal output of the minimal trace walk](assets/preview.gif)

</div>

**Your automation broke at step 14. PlumbDoctor finds the first broken handoff in the failed run (n8n, Airflow, agent tool calls or its own step format) and checks a field-mapping fix on recorded runs, all on your machine.**

**[Docs website](https://plumbnote.github.io/plumbdoctor/)** ·
[Quickstart](docs/QUICKSTART.md) · [Connect your agent](docs/CONNECT_YOUR_AGENT.md) ·
[Claude Code plugin](plugins/plumbdoctor/) · [GitHub Action](docs/GITHUB_ACTION.md) ·
[Examples](examples/) · [Troubleshooting](docs/TROUBLESHOOTING.md) · [Privacy](docs/PRIVACY.md)

[![CI](https://github.com/plumbnote/plumbdoctor/actions/workflows/ci.yml/badge.svg)](https://github.com/plumbnote/plumbdoctor/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/plumbnote/plumbdoctor?color=F6A67A&label=release)](https://github.com/plumbnote/plumbdoctor/releases/latest)
![Python](https://img.shields.io/badge/python-3.11%E2%80%933.13-3776AB?logo=python&logoColor=white)
![Qt](https://img.shields.io/badge/native-PySide6%20%2F%20Qt%206-41CD52?logo=qt&logoColor=white)
![Platforms](https://img.shields.io/badge/platforms-Windows%20%7C%20macOS%20%7C%20Linux-555)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)

## Install

Windows (PowerShell):

```powershell
irm https://raw.githubusercontent.com/plumbnote/plumbdoctor/main/install.ps1 | iex
```

macOS / Linux:

```sh
curl -fsSL https://raw.githubusercontent.com/plumbnote/plumbdoctor/main/install.sh | sh
```

Or with pipx:

```sh
pipx install "plumbdoctor[gui] @ https://github.com/plumbnote/plumbdoctor/archive/v1.3.0.tar.gz"
```

## First run

```sh
plumbdoctor demo
```

No account, key or config. In about a second it runs the real engine on a bundled n8n run
(synthetic data): it finds the step that lost its `email` field, proposes the mapping
`contact_email -> email`, simulates it on the failed run and two older runs, and writes an
HTML report.

```text
 4  FAILED           409 ms    Add Mailchimp subscriber   <- first broken handoff: missing "email"
...
[CONFIRMED] The baseline run did receive "email" at this step.
[INFERRED] "contact_email" probably should feed "email": it holds the value the baseline run had ...
...
Repair verified (simulated)
Regression 1 passed: fixed by the mapping
Regression 2 passed: inputs already satisfied
```

## Use it from Claude, Cursor, VS Code or your terminal agent

`plumbdoctor mcp` is a local MCP server (stdio, no extra install). Connect a client with one
command; `plumbdoctor mcp setup` alone lists them all and changes nothing:

| Client | Command |
|---|---|
| Claude Desktop | `plumbdoctor mcp setup --client claude-desktop` (writes its config, keeps a `.bak`) |
| Cursor | `plumbdoctor mcp setup --client cursor` (writes `~/.cursor/mcp.json`) |
| VS Code | `plumbdoctor mcp setup --client vscode` (prints the `.vscode/mcp.json` snippet) |
| Claude Code | `plumbdoctor mcp setup --client claude-code` (prints the `claude mcp add` command) |
| Codex CLI | `plumbdoctor mcp setup --client codex` (prints the `codex mcp add` command) |
| Gemini CLI | `plumbdoctor mcp setup --client gemini` (writes `~/.gemini/settings.json`) |
| OpenCode | `plumbdoctor mcp setup --client opencode` (prints the `opencode mcp add` command) |

Add `--print` to see the JSON without writing it. Restart the client afterwards.

Claude Code users can install the plugin (MCP server and skill) in one step:

```text
/plugin install plumbdoctor --marketplace plumbnote/plumbdoctor
```

Tools (all read-only, nothing leaves your machine, no AI provider is called):

- `diagnose_run`: the first broken step, CONFIRMED vs INFERRED findings and mapping candidates.
- `show_timeline`: the steps of a run in order, with status and duration.
- `list_examples`: the bundled sample traces with their paths, to try it with no file of your own.
- `verify_mapping`: simulate `SOURCE=TARGET` mappings on the failed run and older runs; verified or not.
- `get_reference`: the guide, the agent workflow, the trace JSON Schema or an example, as text.

The server also offers resources (`plumbdoctor://docs/guide`, `plumbdoctor://schema/trace`,
`plumbdoctor://examples/{name}`, ...) and prompts (`diagnose_failed_run`, `check_a_fix`,
`try_an_example`). Details: [Connect your agent](docs/CONNECT_YOUR_AGENT.md).

Skill: `plumbdoctor skill install` puts the PlumbDoctor skill in `~/.claude/skills` for Claude
Code; for Claude.ai or Claude Desktop, zip the folder holding the file that `plumbdoctor skill path` prints and upload it.

ChatGPT and Grok only connect to MCP servers on the internet, which PlumbDoctor does not offer,
and Grok has no official local CLI to set up.

## Next steps

- `plumbdoctor examples` lists the bundled n8n, Airflow and tool-call traces, with a ready
  `diagnose` command for each.
- `plumbdoctor diagnose YOUR-RUN.json` on your own export (exit `1` when broken, so it fits CI).
- `plumbdoctor-gui`, then **Open example**, for the desktop app: **Trace → Evidence → Repair**.
  Press `?` there for the "Your first diagnosis" walkthrough; `plumbdoctor guide start` prints
  the same steps in the terminal.
- `plumbdoctor --help` for every command, and the [CLI reference](#cli-reference) below.
- The [docs website](https://plumbnote.github.io/plumbdoctor/) has guides to
  [diagnosing](docs/DIAGNOSE.md), [repairing](docs/REPAIR.md),
  [reports and CI](docs/REPORTS_AND_CI.md) and a [benchmark](docs/BENCHMARK.md);
  [`examples/`](examples/) has five runnable cases.

## Why PlumbDoctor?

A CRM sync stops after someone renames `email` to `contact_email`. The workflow log says
*"Bad request"* at the last step. You scroll through 40 JSON blobs looking for the one field that
moved.

Open the failed run. PlumbDoctor walks it in execution order, stops at the **first step whose
input is missing**, shows what is **confirmed by the trace** and what is **inferred**, ranks the
fields that most likely should have filled it, and lets you **simulate the fix on recorded runs**
before you touch production. It does that without sending your data anywhere:

| | Scrolling run logs | Re-running in production | **PlumbDoctor** |
|---|:---:|:---:|:---:|
| Points at the **first** broken handoff, not the last error | ✗ | ✗ | **✓** |
| Separates what the trace **confirms** from what is **inferred** | ✗ | ✗ | **✓** |
| Ranks candidate field mappings (alias, baseline value, name similarity) | ✗ | ✗ | **✓** |
| Compares the failed run with a last-known-good run | manual | ✗ | **✓** |
| Re-checks a mapping on other recorded runs: flags runs it leaves broken or conflicts with | ✗ | risky | **✓** (simulated) |
| Masks passwords, tokens and API keys before display or export | ✗ | ✗ | **✓** |
| Runs locally, no account, no cloud, pure-Python CLI | ✓ | ✗ | **✓** |

For people who maintain automations: n8n workflows, Airflow DAGs, agent tool pipelines and
home-grown ETL.

## What it reads

| Source | What you give it | What you get |
|---|---|---|
| **PlumbDoctor steps** | `.json` / `.jsonl`, see [Trace format](#trace-format) | Full diagnosis, candidates, repair simulation |
| **n8n** | One execution with its run data (REST API `GET /executions/{id}?includeData=true`), or a list of them | Timeline with status and duration, recorded node errors, input checks from each node's `$json` expressions, candidates, repair simulation |
| **OpenAI-style tool-call transcript** | `{"messages": [...], "tools": [...]}` | One step per tool call, arguments checked against the tool's `required` list, tool errors |
| **Airflow** | Task instances of one DAG run (REST API `.../dagRuns/{run_id}/taskInstances`) | Timeline and the first failed task. **Task states only**: no field-level diagnosis or repair, because the export carries no data |
| Make, Zapier | Not supported | Convert to the step format yourself; see [docs/IMPORT-FORMATS.md](docs/IMPORT-FORMATS.md) |

The format is detected from the file content. [docs/IMPORT-FORMATS.md](docs/IMPORT-FORMATS.md) has
the exact fields each importer reads and its limits. Every importer is tested against a fixture in
[`plumbdoctor/examples`](plumbdoctor/examples); those fixtures are hand-built to the documented
export shapes with synthetic data, not captured from live instances.

## Features

- 🩺 **First-broken-handoff diagnosis.** Walks steps in order and stops at the first missing
  input or recorded error, whichever comes first.
- 🔎 **Confirmed vs inferred.** Every finding is labelled `CONFIRMED` (read from the trace) or
  `INFERRED` (PlumbDoctor's reasoning) in the CLI, the app and the reports.
- 🧪 **Evidence ranking.** Candidate mappings scored by declared alias (100), matching value in a
  baseline run (80), name similarity (60) and unmapped keys (40), each with a plain reason.
- 🔁 **Repair simulation.** Apply a mapping to a *copy* of the failed run and of other recorded
  runs. Each run reports `fixed`, `already satisfied`, `still missing`, `conflict` or `not
  checked`. A mapping only adds fields, so a regression run can only fail by staying broken or by
  a conflict: this catches a mapping that does not generalise, not every way a change can break
  a run. Nothing is re-run and the original trace is never modified.
- 🔒 **Redaction by default.** Sensitive keys (`password`, `accessToken`, `cookie`, …) and
  secret-shaped values (bearer tokens, JWTs, key prefixes, URL credentials) show as `[REDACTED]`.
  Exports, CLI output and the AI hook only ever see redacted data.
- 📄 **Reports.** Export the session as **JSON, Markdown, HTML or JUnit XML** (HTML is fully
  escaped and loads nothing; JUnit has one test case per finding). In CI, use the
  [GitHub Action](docs/GITHUB_ACTION.md).
- ⌨️ **Keyboard-first.** `Ctrl+K` command palette to jump between pages, toggle the theme or export;
  `?` opens guided tours of each screen (`plumbdoctor guide` in the terminal).
- 🎨 **Dark, Light or System theme** on the shared Plumbnote design system: emerald accent,
  bundled Inter and JetBrains Mono, Lucide icons, empty states and inline error banners. It
  follows PlumbCenter's `settings.json` live.
- 🔌 **MCP server, Claude Code plugin and GitHub Action.** Use it from your AI client, or
  diagnose a run in CI with reports in the job summary and a pull request comment.
- 🤖 **Optional AI second opinion** through your own provider. Off by default, and it asks
  before every request, showing the destination and the exact payload.
- 🖥️ **Native everywhere.** PySide6 / Qt 6 only: no web view, no local server, no Electron.

## Install details

The installers use **pipx** if you have it, then **uv**, then a private virtual environment.
They need Python 3.11+, never ask for admin rights or `sudo`, and never run a downloaded binary.
On Windows, whichever of the three it uses, the installer adds a per-user **PlumbDoctor** Start
Menu shortcut with the app icon, so Windows search finds the app (`-NoShortcut` skips it).

By default the installers install the `v1.3.0` release, as described here. Pick another branch
or tag with `PLUMBDOCTOR_REF=main` (or `-Ref main` when you run the `.ps1` file directly).
Read either script before piping it to a shell if you prefer. They are short.

<details>
<summary>Other ways to install</summary>

**With pipx or uv directly:**

```sh
pipx install "plumbdoctor[gui] @ https://github.com/plumbnote/plumbdoctor/archive/v1.3.0.tar.gz"
uv tool install "plumbdoctor[gui] @ https://github.com/plumbnote/plumbdoctor/archive/v1.3.0.tar.gz"
```

**Windows app, no Python needed:** download `plumbdoctor-windows-x64.zip` from the
[latest release](https://github.com/plumbnote/plumbdoctor/releases/latest), unzip it, and run
`plumbdoctor-gui.exe`. Check the download against `SHA256SUMS.txt`. The exe is not code-signed,
so Windows SmartScreen may warn.

**From source:**

```sh
git clone https://github.com/plumbnote/plumbdoctor.git
cd plumbdoctor
pip install -e .              # command line only (one pure-Python dependency, plumbnote-common)
pip install -e ".[gui]"       # adds the desktop app
pip install -e ".[ai]"        # adds OS keyring access for the optional AI hook
```

</details>

## Quick start

Diagnose your own run. The repository also ships a minimal broken trace in the step format:

```sh
plumbdoctor diagnose demo/fixture.json
```

```text
Inspect Load record
Inspect Sync customer
Missing input: email
Observed keys: contact_email
Candidate mapping: contact_email -> email (alias, score 100)
[CONFIRMED] Step 2 "Sync customer" requires input "email", which it did not receive. Fields it received: contact_email.
[INFERRED] "contact_email" probably should feed "email": the step declares this field as an alias of the missing one (score 100).
```

The exit code is `1` because the run is broken, so it drops straight into CI or a cron job.
Check the fix on recorded runs before you change the workflow, and keep a report:

```sh
plumbdoctor verify demo/fixture.json --map contact_email=email
plumbdoctor report demo/fixture.json --map contact_email=email --out report.html
```

Or open it in the desktop app and click through **Trace → Evidence → Repair**:

```sh
plumbdoctor-gui demo/fixture.json
```

## The desktop app

![PlumbDoctor desktop app: the broken step highlighted in the execution timeline](docs/screenshots/trace.png)

| Evidence | Repair |
|---|---|
| ![Evidence page: failed inputs beside the baseline run, with ranked candidate mappings](docs/screenshots/evidence.png) | ![Repair page: mapping applied to a redacted copy, regression runs passing in simulation](docs/screenshots/repair.png) |

- **Trace.** Open or drag in a run, or click **Open example**. The timeline shows each step's
  status and duration with the first broken handoff highlighted; the inspector lists the findings
  and the step's inputs. Secrets stay hidden until **Show secrets** is on.
- **Evidence.** Pick a last-known-good run as a baseline, read the confirmed and inferred
  findings, compare the failed step's inputs side by side, and review ranked candidate mappings
  with the reason for each. **Ask AI** is optional and asks before it sends anything.
- **Repair.** Simulate the selected mapping on a copy of the failed run, check it against other
  recorded runs, and export JSON, Markdown, HTML or JUnit reports.
- **Guide.** The **Guide** button in the sidebar, `?` or F1 opens the "Your first diagnosis" walkthrough, with tours of the Trace,
  Evidence and Repair screens. It switches to each screen and outlines the control each step
  talks about. It opens by itself the first time you start the app.
- **Theme.** Dark, Light or System (follows the OS live) at the bottom of the sidebar.
- **Command palette.** `Ctrl+K` or the **Commands** button jumps between pages, opens a trace or the example, toggles
  secrets, switches the theme, opens the guide, or exports a report.
- **Empty and error states.** Each page says what to do when it has nothing to show. A file
  that cannot be opened or a report that cannot be written shows an inline banner, not a dialog.
- **AI status.** The sidebar shows the active PlumbCenter provider, or "AI: off · turn on";
  the link explains how to set one up in PlumbCenter → Providers.
- **Update check.** At most once a day the app asks GitHub Releases whether a newer version
  exists and shows a link; nothing is downloaded. Turn it off with `PLUMBDOCTOR_NO_UPDATE_CHECK=1`
  or from the command palette ([Privacy](docs/PRIVACY.md)).
- **PlumbCenter sync.** The window reloads `providers.json` when it changes and follows
  `settings.json` when the shared theme is `dark`, `light` or `system`.

Window size and splitter positions are remembered between sessions.

## CLI reference

```sh
plumbdoctor demo     [--out PATH]
plumbdoctor examples
plumbdoctor import   TRACE [--out PATH]
plumbdoctor timeline TRACE
plumbdoctor diagnose TRACE [--baseline PATH [--baseline-run N]] [--format text|json|markdown|html|junit] [--out PATH]
plumbdoctor verify   TRACE --map SOURCE=TARGET [--map ...] [--baseline PATH] [--regression PATH ...]
plumbdoctor report   TRACE --out PATH [--format json|markdown|html|junit] [--baseline PATH] [--map ...] [--regression PATH ...]
plumbdoctor guide    [start|trace|evidence|repair]
plumbdoctor mcp      [setup [--client CLIENT] [--print]]
plumbdoctor skill    install | path
plumbdoctor --help | --version
```

- `demo` runs the bundled n8n example end to end.
- `examples` lists the bundled sample traces with their format and a command to try on each.
- `import` converts a supported export to the step format and prints it redacted (`--out` writes it).
- `timeline` lists the steps in execution order with status and duration.
- `diagnose` prints the failure report, or JSON, Markdown, HTML or JUnit with `--format`
  (`--out` writes it to a file). Exit `1` when broken.
  `--baseline-run N` picks the good run in a baseline file that holds several.
- `verify` simulates `--map SOURCE=TARGET` pairs on the failed run and on `--regression` runs.
  Exit `1` when rejected, or when it is not verified: some regression runs could not be
  checked, or the failed run has no missing input for a mapping to fill.
- `report` writes a `.json`, `.md`, `.html` or `.xml` (JUnit) report; the extension picks the
  format unless `--format` is given. `--regression` needs `--map`. See
  [Reports and CI](docs/REPORTS_AND_CI.md).
- `guide` prints the step-by-step tours that `?` opens in the desktop app.
- `mcp` runs the MCP server on stdio; `mcp setup` connects a client and `skill` installs the
  Claude skill (see [Use it from Claude, Cursor, VS Code or your terminal agent](#use-it-from-claude-cursor-vs-code-or-your-terminal-agent)).
- `--run N` picks a run in a file that holds several (default: the first). An empty run is an error only when it is the one you pick.
- `--help` works after any command and ends with worked examples. `--debug` (or `PLUMB_DEBUG=1`; any value but empty or `0`) prints the traceback behind
  an error.

### Exit codes

The same table in every Plumb app:

| Code | Meaning |
|---|---|
| 0 | Success; nothing wrong found |
| 1 | Ran fine, and the result is negative: a problem/finding/alert/regression was found, a check failed, or a gated call was denied |
| 2 | Usage, configuration or input error (bad flags, bad config file, unreadable/invalid/empty input) |
| 3 | Runtime/environment error the user did not cause directly (network, I/O, missing dependency or tool, unexpected internal error) |
| 130 | Interrupted (Ctrl-C) |

In PlumbDoctor:

- `0`: `diagnose` found no broken handoff, `verify` verified the repair; `demo`, `import`,
  `timeline` and `report` finished.
- `1`: `diagnose` found a broken handoff; `verify` rejected the repair, or could not verify it
  because some regression runs could not be checked or the failed run had nothing to fix.
- `2`: a wrong command line, or a trace, baseline or regression file that is missing,
  unreadable, not valid JSON, in no supported format, or has no steps (an empty or truncated
  export is never reported as healthy) or a `duration_ms` that is not a finite number; also an
  `--out` in a folder that does not exist or a name the OS refuses, and `report --regression`
  without `--map`.
- `3`: writing a report failed for a reason other than the path (permission denied, a locked
  file or a full disk),
  the output pipe closed, an unexpected internal error, or `plumbdoctor-gui` without the `gui`
  extra (PySide6 missing) or unable to start.
- `130`: interrupted with Ctrl-C.

Errors are one `plumbdoctor: error:` line on stderr, never a traceback, unless you pass `--debug` or set
`PLUMB_DEBUG=1`. The line says what to do next where it can: a mistyped command suggests the
closest one, and a missing or unrecognised trace points to `plumbdoctor examples` or lists the
supported formats.

Without the `[gui]` extra the CLI needs only the standard library and `plumbnote-common` (pure
Python, no dependencies of its own), so it stays light for servers and CI.

## GitHub Action

```yaml
- uses: plumbnote/plumbdoctor@main
  with:
    trace: runs/failed.json
    baseline: runs/good.json
```

It runs `diagnose`, writes Markdown, HTML, JUnit and JSON reports, adds the Markdown to the job
summary, uploads the reports and can post one pull request comment. Inputs and outputs:
[docs/GITHUB_ACTION.md](docs/GITHUB_ACTION.md).

## Trace format

The native format is an ordered list of steps. Each step names the inputs it **requires**, the
inputs it **received**, and optional **aliases** (target field → source field) your workflow
declares. `status`, `error`, `started_at` and `duration_ms` are optional:

```json
[
  { "name": "Load record",   "required": ["id"],    "inputs": { "id": 317 } },
  { "name": "Sync customer", "required": ["email"],
    "inputs": { "contact_email": "customer@example.test" },
    "aliases": { "email": "contact_email" },
    "status": "failed", "error": "400 Bad Request", "duration_ms": 412 }
]
```

PlumbDoctor also accepts `{"steps": [...]}`, several runs as `{"runs": [run, ...]}` or a JSON
list of runs, and `.jsonl` files with one run per line. Files over 50 MB are refused.

## What it does not do

- **The regression check is narrow.** A mapping only adds fields, so a regression run fails only
  when it is still missing an input or holds both fields with different values. For n8n runs,
  give a baseline: without one, a regression run with no recorded error cannot be checked and is
  reported as `not checked`.
- **It does not re-run your workflow.** "Repair simulation" copies the recorded step inputs,
  applies the field mapping, and re-checks which inputs are present. It does not call your
  automation tool, recompute a step's output, or prove that the real run will succeed. A recorded
  error stays recorded; the report says so.
- **A repair is a field mapping**, nothing else. A failure with another cause (a timeout, an
  expired credential, a wrong value) gets a diagnosis that points at the failing step and says
  the cause is not in the trace.
- **n8n input checks are inferred** from `$json.field` and `$input.item.json.field`
  expressions, because n8n does not declare required inputs. References to another node's
  output (`$('Node')...`) are not checked. Only the first item a node received is checked. Give a baseline run so fields
  the good run also lacked are treated as optional.
- **Redaction is best effort.** It masks secrets by key name and by well-known value shapes. It
  does not mask personal data such as names or e-mail addresses, and it cannot know a secret
  with no recognizable shape stored under an ordinary key. Read a report before you share it.
- **Make and Zapier runs are not imported.**

## Optional AI hook (PlumbCenter providers)

PlumbDoctor reads the same provider file as [PlumbCenter](https://github.com/plumbnote/plumbcenter):
**`~/.plumbnote/providers.json`** (Windows: `%USERPROFILE%\.plumbnote\providers.json`). Set
**`PLUMBNOTE_HOME`** to use a different directory. Reading these files and keys goes through the
shared [`plumbnote-common`](https://pypi.org/project/plumbnote-common/) package.

Never put API keys in `providers.json`. For an enabled provider, set **`"secret": "keyring"`** and
store the key in the **OS keyring** (service **`plumbnote`**, username = provider id). On
Windows, a key PlumbCenter saved as a DPAPI-encrypted file `secrets\<provider id>.bin` next to
`providers.json` is read too, as are keys PlumbCenter saved under its older names. A local Ollama (`http://localhost:11434/v1`) needs no key.
Supported provider ids: `openai`, `groq`, `openrouter`, `ollama`, `z.ai` and `zai`.

```json
{
  "version": 1,
  "providers": {
    "openai": {
      "enabled": true,
      "base_url": "https://api.openai.com/v1",
      "default_model": "gpt-4o-mini",
      "secret": "keyring"
    }
  },
  "defaults": { "plumbdoctor": "openai" }
}
```

The AI hook is **off until you configure it**, and even then nothing is sent until you click
**Ask AI** and confirm a dialog that shows the destination URL and the exact payload. It sends
**only the redacted diagnosis**: step names, field names and the recorded error text. Error text
can contain values from your data (a database error often quotes the value): secrets are masked,
personal data is not, so read the payload before you send it. If the AI hook is not usable, the
app says what to fix. The answer is shown as an unverified, inferred suggestion. The CLI never
calls a provider. Install the keyring extra with `pip install "plumbdoctor[gui,ai]"`.

## FAQ

Moved to [Troubleshooting](docs/TROUBLESHOOTING.md#faq), with the common error messages and
what to do about each. Getting help: [SUPPORT.md](SUPPORT.md). Plans: [ROADMAP.md](ROADMAP.md).

## Contributing

Bug reports, trace converters, docs fixes and code are all welcome. See
[CONTRIBUTING.md](CONTRIBUTING.md), the [Code of Conduct](CODE_OF_CONDUCT.md) and
[SECURITY.md](SECURITY.md) for reporting vulnerabilities privately.

## More from Plumbnote

- **[PlumbScout](https://github.com/plumbnote/plumbscout)**: watches a supplier's price list and tells you what changed.
- **[PlumbStudio](https://github.com/plumbnote/plumbstudio)**: turns one product brief into reviewed, scheduled marketing copy, kept on your machine.
- **[PlumbGate](https://github.com/plumbnote/plumbgate)**: allows, denies or holds an AI agent's tool call for human approval, with a tamper-evident log.
- **[PlumbCode](https://github.com/plumbnote/plumbcode)**: when one AI coding CLI hits its limit, hands the task to the next in the same working tree.
- **[PlumbCenter](https://github.com/plumbnote/plumbcenter)**: one window and one CLI to install, run and update every Plumbnote app.
- **[PlumbBridge](https://github.com/plumbnote/plumbbridge)**: turns an OpenAPI description into tools an AI agent can call, as a local MCP server.
- **[PlumbCheck](https://github.com/plumbnote/plumbcheck)**: unit tests for what your AI agent *does*: tool calls, approvals and prompt injection, replayed from fixtures in CI.
- All projects: [github.com/plumbnote](https://github.com/plumbnote) · [plumbnote.com](https://plumbnote.com)

## License

[MIT](LICENSE). Built by [Plumbnote](https://plumbnote.com).
