# Changelog

## 1.1.0

- Live reload when PlumbCenter updates `~/.plumbnote/providers.json`.
- Theme sync from `~/.plumbnote/settings.json` (`dark`, `light`, or `system`).
- Command palette on Ctrl+K.
- Window size and splitter positions persist in QSettings.
- Diagnostic reports export as HTML in addition to JSON and Markdown.
- Tag workflow builds the Windows executables. Pull requests still run tests only.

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
