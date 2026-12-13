# Privacy

This covers PlumbDoctor: the `plumbdoctor` command line, the `plumbdoctor-gui` desktop app, the
`plumbdoctor mcp` server, the Claude Code plugin and the GitHub Action.

## Summary

PlumbDoctor runs on your computer. It has **no telemetry, analytics, crash reporting or account**,
and Plumbnote receives nothing from it. Trace files are read locally and never uploaded by
PlumbDoctor. The list below is every network connection the code can make.

## What goes over the network, and when

| Connection | When | What is sent | How to stop it |
| --- | --- | --- | --- |
| The AI provider you configure (OpenAI, Groq, OpenRouter, z.ai, or Ollama on this machine) | Only in the desktop app, only when you click **Ask AI** and then **Send** in the dialog that shows the destination URL and the exact payload | The **redacted** diagnosis: step names, field names and the recorded error text, plus your API key for that provider. Error text can quote values from your data; secrets are masked, personal data is not | Don't configure a provider in `~/.plumbnote/providers.json`. The CLI and the MCP server never call a provider. |
| GitHub Releases API (`api.github.com`), update check | Desktop app only: on start, in the background, at most once a day | One anonymous `GET /repos/plumbnote/plumbdoctor/releases/latest` with the header `User-Agent: plumbdoctor-update-check`. No trace data, settings, version or identifier. GitHub sees your IP address, as for any web request | Set `PLUMBDOCTOR_NO_UPDATE_CHECK=1`, or run **Turn the update check on or off** from the `Ctrl+K` command palette. Nothing is downloaded or installed; the app shows a link to the release page. |
| GitHub and PyPI, when installing | Only when you run `install.sh`, `install.ps1`, `pip`, `pipx`, `uv` or `uvx` (the Claude Code plugin starts the server with `uvx plumbdoctor mcp`) | Standard package downloads | Install from a local checkout. |
| GitHub API, from the GitHub Action | Only in your GitHub Actions workflow, when `comment` is `true` or `auto` on a pull request | The Markdown report (redacted) as one pull request comment in your own repository | Set `comment: 'false'`. |

The **command line and the MCP server make no network connections**: they read the files you
name and print results. `verify` and the app's **Simulate mapping** change a copy of the
recorded inputs in memory; your workflow is never re-run and its APIs are never called.

## What is stored on your device

- **Desktop app settings** (theme, window sizes, whether the update check is on and when it last
  ran) in Qt settings under `Plumbnote/PlumbDoctor`: the registry on Windows
  (`HKCU\Software\Plumbnote\PlumbDoctor`), a `.plist` on macOS, an `.ini` file on Linux.
- **Provider settings** are read from `~/.plumbnote/providers.json` (or `PLUMBNOTE_HOME`), a file
  you or PlumbCenter wrote. API keys stay in the OS keyring (service `plumbnote`); PlumbDoctor
  never writes them anywhere.
- **Reports** (`.json`, `.md`, `.html`, `.xml`) are written only where you ask, and
  `plumbdoctor demo` writes one HTML report to a new private temp file. Secrets are masked in
  every report, but reports contain your trace data: read them before sharing.
- `plumbdoctor mcp setup` and `plumbdoctor skill install` write the client config or skill file
  they name, keeping a `.bak` of a config they change.

## Removing your data

Uninstall the package (`pipx uninstall plumbdoctor`, or delete the install folder), then delete
the Qt settings above and any reports you wrote. PlumbDoctor keeps nothing else.

## Contact

Questions: open an issue at <https://github.com/plumbnote/plumbdoctor/issues>. Security problems:
report them privately as described in [SECURITY.md](../SECURITY.md).
