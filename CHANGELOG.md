# Changelog

## 1.1.1

- Fixed: `plumbdoctor-gui TRACE` with an unreadable or malformed trace crashed at startup; it now opens and shows a warning.

## 1.1.0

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
