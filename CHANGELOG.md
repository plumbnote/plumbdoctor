# Changelog

## 1.3.1 - 2026-12-13

Changed
- Desktop app: a **Guide** and a **Commands** button in the sidebar; the guide opens by itself on the first start.
- Desktop app: the window title shows the version ("PlumbDoctor 1.3.1").
- Desktop app: "AI: off" in the sidebar links to how to turn on Ask AI (PlumbCenter → Providers), with a tooltip and a command-palette entry.

## 1.3.0 - 2026-12-13

In short:

- PlumbCheck feature parity: docs guides, a docs website, runnable examples, `plumbdoctor guide` and the in-app `?` walkthrough, MCP resources and prompts, a Claude Code plugin, an MCP Registry listing, a GitHub Action, JUnit reports and a desktop update check.
- The desktop app is redesigned on the shared Plumbnote design system: emerald accent, Dark / Light / System theme, and about 0.9 s faster to open.
- Shared settings and AI keys now go through `plumbnote-common`.
- The Windows installer adds a Start Menu shortcut on every install method.

Added
- Reports in **JUnit XML** (one test case per diagnosis finding, typed CONFIRMED or INFERRED; plus one for the repair in `report`). `diagnose` takes `--format text|json|markdown|html|junit` and `--out PATH`; `report` takes `--format` and maps `.xml` to JUnit. The desktop app exports JUnit too.
- `plumbdoctor guide [TOUR]` and, in the desktop app, **?** or F1: guided tours of the Trace, Evidence and Repair screens with the same steps.
- MCP server: resources (`plumbdoctor://docs/guide`, `plumbdoctor://docs/workflow`, `plumbdoctor://schema/trace`, `plumbdoctor://examples/{name}`), prompts (`diagnose_failed_run`, `check_a_fix`, `try_an_example`), `instructions` in the initialize reply, tool annotations, and a `get_reference` tool for tools-only clients. The trace JSON Schema ships as `plumbdoctor/reference/trace.schema.json`.
- Desktop app: an update check against GitHub Releases, at most once a day on a background thread, that shows a link to a newer release. Off with `PLUMBDOCTOR_NO_UPDATE_CHECK=1` or from the command palette. The CLI never checks.
- `server.json` for the MCP Registry (`io.github.plumbnote/plumbdoctor`), published by `publish.yml` after the PyPI upload.
- A Claude Code plugin and marketplace (`plugins/plumbdoctor`, `.claude-plugin/marketplace.json`).
- A GitHub Action (`action.yml`) that runs `diagnose`, writes all four reports, fills the job summary and can comment on the pull request.
- Docs (`docs/QUICKSTART.md`, `CONNECT_YOUR_AGENT.md`, `TROUBLESHOOTING.md`, `DIAGNOSE.md`, `REPAIR.md`, `REPORTS_AND_CI.md`, `GITHUB_ACTION.md`, `PRIVACY.md`, `BENCHMARK.md`), a docs website with a blog (`pages.yml`), runnable `examples/`, `SUPPORT.md`, `ROADMAP.md` and `.github/CODEOWNERS`.

Changed
- The README FAQ moved to `docs/TROUBLESHOOTING.md`.
- The desktop app is redesigned on the shared Plumbnote design system (`plumbnote-common` 0.2, now part of the `[gui]` extra): bundled Inter and JetBrains Mono, Lucide icons, page titles, empty states, inline error banners instead of message boxes, badges, and a Dark / Light / System theme switch. Its accent is now emerald, the colour of its PlumbCenter tile. See `docs/UI_UX_AUDIT.md`.
- The desktop app opens faster: the theme is applied before the window is built, and the stylesheet names one bundled font instead of a fallback list. See `docs/PERFORMANCE_AUDIT.md`.
- The shared Plumbnote home (`PLUMBNOTE_HOME`), `providers.json`, `settings.json` and AI-key reading (OS keyring service `plumbnote`, Windows DPAPI file `secrets/<id>.bin`) now come from `plumbnote-common` 0.2.1, a new dependency of the base install (pure Python, no dependencies of its own). Keys PlumbCenter saved under its pre-1.2.0 names (`provider.<id>`, `<id>.dpapi`) are read too, never written. AI replies are redacted with the shared `redact()`.
- The installers install the `v1.3.0` release by default.

Fixed
- `install.ps1` adds the per-user **PlumbDoctor** Start Menu shortcut on pipx and uv installs too, not only the private venv, so Windows search finds the app. The shortcut uses the app icon, now packaged as `plumbdoctor/assets/plumbdoctor.ico`. `-NoShortcut` still skips it.

## [1.2.0] - 2026-12-13

In short:

- Use PlumbDoctor from Claude, Cursor, VS Code and terminal agents: `plumbdoctor mcp` (local MCP server) and a bundled Claude skill.
- Imports n8n executions, Airflow task lists and tool-call transcripts; findings are labelled CONFIRMED or INFERRED.
- Exit codes follow the table shared by every Plumb app; errors are one line that says what to do next.
- `plumbdoctor demo` and `plumbdoctor examples` show a real diagnosis with no setup.
- The one-line installers install the `v1.2.0` release by default (was `main`); `PLUMBDOCTOR_REF` / `-Ref` still picks another branch or tag.
- Releases also build an unsigned MSIX package for Microsoft Store submission, and publish to PyPI from the release tag.
- Requires Python 3.11 or newer (3.11 to 3.13 are tested).

Details below.

Upgrade notes (breaking)
- Exit codes now follow the table shared by all Plumb apps (README, "Exit codes"): 0 success, 1 a problem found, 2 usage or input error, 3 runtime error, 130 interrupted. An empty trace exits `2` (was `3`), `plumbdoctor-gui` without the `gui` extra exits `3` (was `1`), `verify` or `demo` exits `1` (was `0`) when a regression run could not be checked, because that repair is not verified, and an unexpected internal error exits `3` with one `error:` line (was a traceback and exit `1`). A failed report write that is not caused by the path (permission denied, a full disk) exits `3` (was `2`). Ctrl-C exits `130`. Error lines start with `plumbdoctor: error:` (was `error:`).

Fixed (simplify pass)
- `verify` no longer says "Repair verified" when the failed run has no missing input for the mapping to fill (an Airflow export, say): it says "not verified" and exits `1`.
- A `duration_ms` of `Infinity` or `NaN` is an input error (exit `2`), not an internal error; the app shows a message instead of an unhandled exception.
- `report --regression` without `--map` is a usage error instead of silently ignoring the regression runs. An `--out` name the OS refuses (`rep?.json` on Windows) exits `2`, not `3`.
- App: **Simulate mapping** after **Check regression runs**, or choosing new regression runs, no longer leaves the old regression rows next to a new result (or in the exported report). Loading a baseline drops an AI answer written for the old diagnosis. The baseline pane says "(no matching step in baseline)" instead of showing an unrelated step at the same position.
- Markdown reports escape links and images in AI text. The Windows build and `install.sh` start the app through the launcher that shows a readable start-up error.
- The installers and `plumbdoctor demo` end with the next command to try.
- An empty run in a file with several runs no longer blocks `--run N` for the other runs; choosing the empty run still exits `2`.
- `PLUMB_DEBUG` is on for any value except empty or `0` (it was only `1`), as in the other Plumb apps.

Added
- `plumbdoctor mcp`: a local MCP server (stdio, standard library only) with four read-only tools: `diagnose_run`, `show_timeline`, `list_examples` and `verify_mapping`. No AI provider is called.
- `plumbdoctor mcp setup --client CLIENT` connects Claude Desktop, Cursor or Gemini CLI (merges into their JSON config, keeps a `.bak`, refuses a config that is not valid JSON) and prints the setup for Claude Code, Codex CLI, OpenCode and VS Code. Without `--client` it lists every client and changes nothing; `--print` shows the JSON without writing.
- A Claude skill ships in the package: `plumbdoctor skill install` copies it to `~/.claude/skills/plumbdoctor/`, `plumbdoctor skill path` shows the file.
- `plumbdoctor examples` lists the bundled sample traces (n8n, Airflow, tool-call transcript) and prints a `diagnose` command for each failed run.
- `--help` ends with worked examples.
- `--debug`, or `PLUMB_DEBUG=1`, prints the traceback behind an error.
- Import n8n executions, Airflow task-instance lists (task states only) and OpenAI-style tool-call transcripts. The format is detected from the file. See `docs/IMPORT-FORMATS.md`. Make and Zapier are documented as unsupported.
- Steps can carry `status`, `error`, `started_at` and `duration_ms`. A recorded error is part of the diagnosis.
- Every finding is labelled CONFIRMED (read from the trace) or INFERRED (reasoning) in the CLI, the app and reports.
- `plumbdoctor demo` runs a bundled broken n8n example end to end; the app has an **Open example** button.
- `plumbdoctor timeline`, `plumbdoctor report`, `--run N`, `verify --baseline`, repeatable `--regression`.
- Regression runs may be any supported file, including several runs in one file.

Changed
- An empty run (`[]`, `{"steps": []}`, a transcript with no tool calls) is refused with exit code 2 instead of being reported as healthy.
- Regression checks say what they cannot see: under an inferred contract (n8n) with no baseline, a regression run with no recorded error is "not checked"; with a baseline every step is compared with it. Regressions are numbered from 1.
- Ask AI and the sidebar pick the same provider, and an unavailable AI hook says what to fix. A local Ollama needs no key. Ask AI no longer freezes the window, and it sends exactly what you confirmed.
- Opening your own trace after **Open example** clears the example's baseline and regression runs. Regression runs have a visible chooser.
- Error lines say what to do next: a mistyped command suggests the closest one, a missing TRACE or file points to `plumbdoctor examples`, an unknown argument points to `--help`, and a JSON object in no supported format lists the formats that are.
- `--help` works on every subcommand; `--baseline-run N`; reports refuse extensions other than `.json`, `.md`, `.html`; clearer errors for a folder as TRACE or an `--out` folder that does not exist.
- Keyboard: visible focus ring, timeline rows reachable and selectable with the keyboard; higher-contrast light accent.
- `demo/run.py` runs the real engine. The Windows build bundles `keyring`.
- Repair verification is described as what it is: a simulation on recorded step inputs. Nothing is re-run. Output says so, and says when a recorded error cannot be re-checked.
- A regression run now passes when the mapping fixes it or leaves it satisfied, and fails when it stays broken or when the run holds both fields with different values (a conflict). Before, a run already broken before the mapping always failed, and no healthy run could ever fail, so the check did not depend on the mapping.
- When a step misses several inputs, the diagnosis names the one with the strongest candidate and lists the others.
- The AI hook asks for consent before every request and shows the destination and the payload.
- The default repository namespace in installers, links and package metadata is `plumbnote`.

Security
- Redaction also covers camelCase and suffixed key names (`accessToken`, `clientSecret`), `cookie`, `pwd`, `auth`, `credentials`, and secrets inside values: bearer and basic tokens, JWTs, common key prefixes, URL credentials and secret query parameters. CLI output is redacted too.
- Trace files over 50 MB or nested more than 100 levels are refused. Unreadable, malformed or wrongly typed files end with one `error:` line and exit code 2 instead of a traceback. A `required` given as a string is rejected instead of being read as one-letter fields.
- The app shows trace and model text as plain text, never rich text. HTML reports carry a Content-Security-Policy that blocks all loading.
- Redaction also masks values assigned to a sensitive name inside text (`Password=...;`, `X-Api-Key: ...`, `{"api_key": "..."}`), header lists shaped `{"name": ..., "value": ...}`, and URL passwords that contain `/` or `@`. Field names such as `pk_customer_account_id` are no longer masked.
- The app sends nothing to an AI provider unless the consent dialog was shown and accepted.
- `report` and `import` refuse an `--out` that is one of their input files. `demo` writes its default report to a fresh private temp file.

Fixed
- `verify` no longer prints a bare "Repair verified" or "Result: Pass" when some regression runs were not checked; the heading and the report now say how many, and the repair counts as not verified (exit 1).
- The app badge and the report said "Fail" for a repair that was only not verified (nothing failed, but some regression runs could not be checked). They now say "Not verified", like the CLI.
- A tool result marked `is_error` whose content is a list of text blocks showed the blocks as a Python list; the error now shows their text.
- A bad file picked in an Open dialog showed nothing; it now shows a warning and keeps the current trace.
- A baseline step is only used as evidence when it has the same name as the failed step.
- An n8n execution that failed as a whole (timeout, crash) is reported as failed even when no node recorded an error. Fields behind a fallback (`$json.a || $json.b`) are no longer treated as required.
- A paged Airflow export that holds only some of the task instances carries a "Partial export" warning.

## 1.1.1 (never released: no tag or release exists; the fix ships in 1.2.0)

- Fixed: `plumbdoctor-gui TRACE` with an unreadable or malformed trace crashed at startup; it now opens and shows a warning.

## [1.1.0]

- Live reload when PlumbCenter updates `~/.plumbnote/providers.json`.
- Theme sync from `~/.plumbnote/settings.json` (`dark`, `light`, or `system`).
- Command palette on Ctrl+K.
- Window size and splitter positions persist in QSettings.
- Diagnostic reports export as HTML in addition to JSON and Markdown.
- One-line installers: `install.ps1` (Windows) and `install.sh` (macOS/Linux) via pipx, uv, or a private venv.
- `plumbdoctor --help` and `plumbdoctor --version`.
- `plumbdoctor-gui TRACE` opens a trace passed on the command line.
- Release workflow ships the whole Windows app folder as `plumbdoctor-windows-x64.zip`, plus wheel, sdist and `SHA256SUMS.txt`. 1.0.0 tag builds uploaded bare `.exe` files that could not start without `_internal/`.
- Fixed: the broken-step row in the timeline painted dark boxes behind its labels.
- CI runs on Linux (Python 3.11-3.13), Windows and macOS, and installs with both installers.
- README rewrite with screenshots, issue and PR templates, Code of Conduct, Dependabot.

## 1.0.0

- Desktop app: native Qt 6 window with Trace, Evidence, and Repair pages.
- JSONL import and multi-run JSON documents (`load_document`).
- Redaction preview: sensitive values stay hidden until you choose to show them.
- Baseline diff of the broken step's inputs.
- Repair replay: apply a mapping to a copy and check regression fixtures.
- Report export as JSON or Markdown.
- Optional AI hook that sends only the redacted diagnosis to a provider you configure.
- Windows packaging with PyInstaller, CI on Windows, and the MIT license.
- Requires Python 3.11 or newer.

## 0.1.0

- Command-line trace import with redaction, diagnosis, and repair verification.

[1.2.0]: https://github.com/plumbnote/plumbdoctor/compare/v1.1.0...HEAD
[1.1.0]: https://github.com/plumbnote/plumbdoctor/releases/tag/v1.1.0
