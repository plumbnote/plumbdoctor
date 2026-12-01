# Security policy

## Supported versions

Security fixes go to the current `main` branch. Release tags use `v*`.

## Reporting a vulnerability

Open a private GitHub security advisory on [stepan4002/plumbdoctor](https://github.com/stepan4002/plumbdoctor/security/advisories/new). Do not include live API keys, customer traces, or other secrets in the report.

## Secrets

PlumbDoctor reads `~/.plumbnote/providers.json` (or `$PLUMBNOTE_HOME/providers.json`). That file may name a provider and set `"secret": "keyring"`. The API key itself belongs in the OS keyring under service `plumbnote`, with the username equal to the provider id.

Never write API keys into `providers.json`, `settings.json`, QSettings, logs, exceptions, reports, or tests. The diagnosis UI shows a redacted trace. The optional AI hook sends only the redacted diagnosis.

HTML report export escapes text so a trace value cannot become a `<script>` tag. Markdown export escapes characters that would change the report structure.

## Desktop surface

The app is PySide6-Essentials / Qt 6. It does not embed a web view, start a localhost server, or load remote pages. Do not add Qt WebEngine.

## Theme file

`~/.plumbnote/settings.json` may contain `{"theme": "dark"}`, `"light"`, or `"system"`. PlumbDoctor reads that preference. It does not store credentials there.
