<div align="center">

![PlumbDoctor: find the first broken handoff](assets/logo.png)

### Your automation broke at step 14. PlumbDoctor tells you why.

Open a failed workflow run. PlumbDoctor walks it in execution order, stops at the **first step
whose required input is missing**, ranks the fields that most likely should have filled it, and
lets you **replay the fix against regression runs** before you touch production.

[![CI](https://github.com/stepan4002/plumbdoctor/actions/workflows/ci.yml/badge.svg)](https://github.com/stepan4002/plumbdoctor/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/stepan4002/plumbdoctor?color=F6A67A&label=release)](https://github.com/stepan4002/plumbdoctor/releases/latest)
![Python](https://img.shields.io/badge/python-3.11%E2%80%933.13-3776AB?logo=python&logoColor=white)
![Qt](https://img.shields.io/badge/native-PySide6%20%2F%20Qt%206-41CD52?logo=qt&logoColor=white)
![Platforms](https://img.shields.io/badge/platforms-Windows%20%7C%20macOS%20%7C%20Linux-555)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)

[Install](#install-one-line) · [Quick start](#quick-start) · [Desktop app](#the-desktop-app) · [CLI](#cli-reference) · [Trace format](#trace-format) · [AI hook](#optional-ai-hook-plumbcenter-providers) · [FAQ](#faq)

![PlumbDoctor desktop app: the broken step highlighted in the execution timeline](docs/screenshots/trace.png)

</div>

---

## Why PlumbDoctor?

A CRM sync stops after someone renames `email` to `contact_email`. The workflow log says
*"step failed"*. You scroll through 40 JSON blobs looking for the one field that moved.

PlumbDoctor does that walk for you, and it does it without sending your data anywhere:

| | Scrolling run logs | Re-running in production | **PlumbDoctor** |
|---|:---:|:---:|:---:|
| Points at the **first** broken handoff, not the last error | ✗ | ✗ | **✓** |
| Ranks candidate field mappings (alias, baseline value, name similarity) | ✗ | ✗ | **✓** |
| Diffs the failed run against a last-known-good run | manual | ✗ | **✓** |
| Replays a fix against regression runs before you ship it | ✗ | risky | **✓** |
| Redacts passwords, tokens and API keys before display or export | ✗ | ✗ | **✓** |
| Runs locally, no account, no cloud, standard-library CLI | ✓ | ✗ | **✓** |

Built for anyone who maintains automations: n8n, Zapier, Make, Airflow, home-grown ETL, or
agent pipelines. If you can export a run as JSON steps, PlumbDoctor can read it.

## Features

- 🩺 **First-broken-handoff diagnosis.** Walks steps in order and stops at the first missing
  required input, with the observed keys beside it.
- 🧪 **Evidence ranking.** Candidate mappings scored by declared alias (100), matching value in a
  baseline run (80), name similarity (60) and unmapped keys (40).
- 🔁 **Repair replay.** Apply a mapping to a *copy* of the run, replay regression fixtures, and get
  a clear `Pass` / `Fail` per run. The original trace is never modified.
- 🔒 **Redaction by default.** Sensitive keys (`password`, `token`, `api_key`, …) show as
  `[REDACTED]` until you tick **Show secrets**. Exports and the AI hook only ever see redacted data.
- 📄 **Reports.** Export the session as **JSON, Markdown or HTML** (HTML is fully escaped).
- ⌨️ **Keyboard-first.** `Ctrl+K` command palette to jump between pages, toggle the theme or export.
- 🎨 **Dark and light themes**, synced live with PlumbCenter's `settings.json`.
- 🤖 **Optional AI second opinion** through your own provider, with keys kept in the OS keyring.
- 🖥️ **Native everywhere.** PySide6 / Qt 6 only: no web view, no local server, no Electron.

## Install (one line)

**Windows (PowerShell):**

```powershell
irm https://raw.githubusercontent.com/stepan4002/plumbdoctor/main/install.ps1 | iex
```

**macOS / Linux:**

```sh
curl -fsSL https://raw.githubusercontent.com/stepan4002/plumbdoctor/main/install.sh | sh
```

The installers use **pipx** if you have it, then **uv**, then a private virtual environment.
They need Python 3.11+, never ask for admin rights or `sudo`, and never run a downloaded binary.
On Windows they also add a **PlumbDoctor** Start Menu shortcut.

Pin a release with `PLUMBDOCTOR_REF=v1.1.1` (or `-Ref v1.1.1` when you run the `.ps1` file directly).
Read either script before piping it to a shell if you prefer. They are short.

<details>
<summary>Other ways to install</summary>

**With pipx or uv directly:**

```sh
pipx install "plumbdoctor[gui] @ https://github.com/stepan4002/plumbdoctor/archive/main.tar.gz"
uv tool install "plumbdoctor[gui] @ https://github.com/stepan4002/plumbdoctor/archive/main.tar.gz"
```

**Windows app, no Python needed:** download `plumbdoctor-windows-x64.zip` from the
[latest release](https://github.com/stepan4002/plumbdoctor/releases/latest), unzip it, and run
`plumbdoctor-gui.exe`. Check the download against `SHA256SUMS.txt`.

**From source:**

```sh
git clone https://github.com/stepan4002/plumbdoctor.git
cd plumbdoctor
pip install -e .              # command line only, no dependencies
pip install -e ".[gui]"       # adds the desktop app
pip install -e ".[ai]"        # adds OS keyring access for the optional AI hook
```

</details>

## Quick start

The repository ships a broken CRM sync run. Diagnose it:

```sh
plumbdoctor diagnose demo/fixture.json
```

```text
Inspect Load record
Inspect Sync customer
Missing input: email
Observed keys: contact_email
Candidate mapping: contact_email -> email (alias, score 100)
```

The exit code is `1` because the run is broken, so it drops straight into CI or a cron job.
Now prove the fix before you change the workflow:

```sh
plumbdoctor verify demo/fixture.json --map contact_email=email
```

Or open it in the desktop app and click through **Trace → Evidence → Repair**:

```sh
plumbdoctor-gui demo/fixture.json
```

No install at all? `python demo/run.py` runs a standard-library preview of the same walk.

![Animated terminal output from the included PlumbDoctor demo](assets/preview.gif)

## The desktop app

| Evidence | Repair |
|---|---|
| ![Evidence page: failed inputs beside the baseline run, with ranked candidate mappings](docs/screenshots/evidence.png) | ![Repair page: mapping applied to a redacted copy, regression replay passing](docs/screenshots/repair.png) |

- **Trace.** Open or drag in `.json` / `.jsonl` files, switch runs in multi-run documents, and
  inspect the timeline with the first broken handoff highlighted. Secrets stay hidden until
  **Show secrets** is on.
- **Evidence.** Pick a last-known-good run as a baseline, compare the failed step's inputs side by
  side, review ranked candidate mappings, and optionally ask the configured AI provider.
- **Repair.** Apply the selected mapping to a copy, replay regression fixtures for a `Pass` / `Fail`
  verdict, and export JSON, Markdown or HTML reports.
- **Command palette.** `Ctrl+K` jumps between pages, toggles the theme, or exports a report.
- **PlumbCenter sync.** The window reloads `providers.json` when it changes and follows
  `settings.json` when the shared theme is `dark`, `light` or `system`.

Window size and splitter positions are remembered between sessions.

## CLI reference

```sh
plumbdoctor import   TRACE [--out PATH]
plumbdoctor diagnose TRACE [--baseline PATH] [--format text|json]
plumbdoctor verify   TRACE --map SOURCE=TARGET [--map ...] [--regression PATH]
plumbdoctor --help | --version
```

- `import` prints the redacted trace, or writes it with `--out PATH`.
- `diagnose` prints a text failure report, or JSON with `--format json`. Exit `1` when broken.
- `verify` replays `--map SOURCE=TARGET` pairs and checks regression fixtures.
- For a file holding several runs, the CLI reads the first one.

The CLI uses only the Python standard library, so installing without the `[gui]` extra stays
dependency-free for servers and CI.

## Trace format

A trace is an ordered list of steps. Each step names the inputs it **requires**, the inputs it
**received**, and optional **aliases** (target field → source field) your workflow declares:

```json
[
  { "name": "Load record",   "required": ["id"],    "inputs": { "id": 317 } },
  { "name": "Sync customer", "required": ["email"],
    "inputs": { "contact_email": "customer@example.test" },
    "aliases": { "email": "contact_email" } }
]
```

PlumbDoctor also accepts `{"steps": [...]}`, a multi-run document `{"runs": [trace, ...]}`, and
`.jsonl` files with one run per line. Export runs from your automation tool and reshape them with a
few lines of script. Contributions of ready-made converters are very welcome.

## Optional AI hook (PlumbCenter providers)

PlumbDoctor reads the same provider file as [PlumbCenter](https://plumbnote.com):
**`~/.plumbnote/providers.json`** (Windows: `%USERPROFILE%\.plumbnote\providers.json`). Set
**`PLUMBNOTE_HOME`** to use a different directory.

Never put API keys in `providers.json`. For an enabled provider, set **`"secret": "keyring"`** and
store the key in the **OS keyring** (service **`plumbnote`**, username = provider id). Supported
provider ids: `openai`, `groq`, `openrouter`, `ollama`, `z.ai` and `zai`.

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

The AI hook sends **only the redacted diagnosis**. With no provider enabled or no key in the
keyring, it stays off. Install the keyring extra with `pip install "plumbdoctor[gui,ai]"`.

## FAQ

**Does PlumbDoctor upload my traces?** No. Everything runs locally. The only network call is the
optional AI hook, which you configure yourself and which only receives the redacted diagnosis.

**Which automation tools does it support?** Any tool whose runs you can export as JSON steps. The
trace format above is deliberately small.

**Can I use it in CI?** Yes. `plumbdoctor diagnose` exits `1` on a broken run and
`--format json` gives a machine-readable report.

**Why a desktop app instead of a web UI?** Traces often hold customer data. A native app with no
server and no web view keeps that data on your machine.

## Contributing

Bug reports, trace converters, docs fixes and code are all welcome. See
[CONTRIBUTING.md](CONTRIBUTING.md), the [Code of Conduct](CODE_OF_CONDUCT.md) and
[SECURITY.md](SECURITY.md) for reporting vulnerabilities privately.

## More from Plumbnote

- **[PlumbCheck](https://github.com/stepan4002/plumbcheck)**: unit tests for what your AI agent *does*: tool calls, approvals and prompt injection, replayed from fixtures in CI.
- All projects: [github.com/stepan4002](https://github.com/stepan4002) · [plumbnote.com](https://plumbnote.com)

## License

[MIT](LICENSE). Built by [Plumbnote](https://plumbnote.com).
