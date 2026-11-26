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

All three milestones are implemented:

- [x] **Trace import** — Read exported workflow runs and redact sensitive inputs.
- [x] **Evidence-based diagnosis** — Compare failed runs with a successful baseline and rank likely causes.
- [x] **Repair verification** — Replay a proposed mapping against a regression fixture.

The standalone preview remains available via `python demo/run.py`.

## Install

PlumbDoctor 1.1.0 needs Python 3.11 or newer. From the repository root:

```sh
pip install -e .              # command line only, no dependencies
pip install -e ".[gui]"       # adds the desktop app
pip install -e ".[ai]"        # adds OS keyring access for the optional AI hook
```

On Windows, `powershell -ExecutionPolicy Bypass -File packaging/build.ps1` builds the desktop app and CLI into `dist/plumbdoctor/`. It needs `pip install -e ".[gui,dev]"` first. Add `".[gui,dev,ai]"` to bundle keyring support.

Install `".[ai]"` (or bundle it in the Windows build) so the desktop app can read API keys from the OS keyring. See **Provider config (PlumbCenter)** below.

## Provider config (PlumbCenter)

PlumbDoctor reads the same provider file as [PlumbCenter](https://plumbnote.com): **`~/.plumbnote/providers.json`** (Windows: `%USERPROFILE%\.plumbnote\providers.json`). Set the environment variable **`PLUMBNOTE_HOME`** to use a different directory; the file is always **`providers.json`** inside that folder.

Never put API keys, bearer tokens, or other secrets in `providers.json`. For an enabled provider, set **`"secret": "keyring"`** and store the key in the **OS keyring** (service **`plumbnote`**, username = provider id). Supported provider ids: `openai`, `groq`, `openrouter`, `ollama`, `z.ai`, and `zai`. The AI hook sends only the redacted diagnosis.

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
  "defaults": {
    "plumbdoctor": "openai"
  }
}
```

If no provider is enabled or no key is in the keyring, the AI hook stays off.

## CLI

PlumbDoctor ships a small command-line interface backed by the standard library.

```sh
python -m plumbdoctor import demo/fixture.json
python -m plumbdoctor diagnose demo/fixture.json
python -m plumbdoctor verify demo/fixture.json --map 'contact_email=email'
```

- `import` prints the redacted trace (or writes it with `--out PATH`).
- `diagnose` prints a text failure report, or JSON with `--format json`.
- `verify` replays `--map SOURCE=TARGET` pairs and checks regressions.
- Trace files may be `.json` or `.jsonl`. For a file holding several runs, the CLI reads the first one.

Built by [Plumbnote](https://plumbnote.com).

## Desktop app

PlumbDoctor includes a native Qt 6 desktop app built with `PySide6-Essentials` (no web view or local server).

```sh
pip install -e ".[gui]"
plumbdoctor-gui
```

Or launch it as a module:

```sh
python -m plumbdoctor.gui.app
```

- **Trace** — Open or drag-and-drop `.json` and `.jsonl` files, switch runs in multi-run documents, inspect the execution timeline with the first broken handoff highlighted, and preview redacted inputs (secrets stay hidden until **Show secrets** is enabled).
- **Evidence** — Compare failed step inputs against a baseline run, review ranked candidate mappings, and optionally run the configured AI hook.
- **Repair** — Apply a candidate mapping on a copy, replay against regression fixtures for a `Pass` / `Fail` check, and export JSON, Markdown, or HTML reports.
- **Command palette** — Press Ctrl+K to jump between Trace, Evidence, and Repair, toggle the theme, or export a report.
- **PlumbCenter sync** — The window reloads `providers.json` when that file changes, and it follows `settings.json` when the shared theme is `dark`, `light`, or `system`. API keys stay in the OS keyring.
