# Security policy

## Supported versions

Security fixes go to the latest release only.

## Reporting a vulnerability

Report vulnerabilities privately through GitHub private vulnerability reporting: <https://github.com/plumbnote/plumbdoctor/security/advisories/new>. Do not open a public issue or pull request for an unfixed vulnerability, and do not send reports by email.

Include what you found, how to reproduce it, and the PlumbDoctor version. You will get a first reply within 7 days. Do not include live API keys, customer traces, or other secrets in the report.

## Secrets

PlumbDoctor reads `~/.plumbnote/providers.json` (or `$PLUMBNOTE_HOME/providers.json`). That file may name a provider and set `"secret": "keyring"`. The API key itself belongs in the OS keyring under service `plumbnote`, with the username equal to the provider id.

Never write API keys into `providers.json`, `settings.json`, QSettings, logs, exceptions, reports, or tests.

## Trace files are untrusted input

- Files over 50 MB or nested more than 100 levels are refused before they are processed.
- Every field is type-checked. A malformed file ends with one error line (CLI exit code 2) or a warning dialog, never a traceback.
- Nothing in a trace is executed, and no trace content is used to build a file path. Reports are written only to the path you choose.

## Redaction

Display, CLI output, reports and the AI payload go through the same redaction:

- values under sensitive key names (`password`, `token`, `apiKey`, `accessToken`, `clientSecret`, `authorization`, `cookie`, `credentials`, `private_key`, card and SSN fields, and similar);
- secret-shaped text inside any other value: `Bearer` / `Basic` tokens, JWTs, common key prefixes (`sk-`, `ghp_`, `xoxb-`, `AKIA`, `AIza`), `user:password@` in URLs and secret query parameters.

Redaction is best effort. It does not mask personal data (names, e-mail addresses), and it cannot recognize a secret with no known shape stored under an ordinary key. Read a report before you share it. **Show secrets** in the app reveals raw values on screen only; exports stay redacted.

## Reports

HTML reports escape every value and carry a Content-Security-Policy of `default-src 'none'`, so a trace value cannot become markup or load anything. Markdown reports escape characters that would change the report structure. There is no CSV export.

## AI hook

Off unless you enable a provider in `providers.json` and store its key in the OS keyring. Before every request the app shows the destination URL and the exact payload and sends only if you confirm. The payload is the redacted diagnosis: step names, field names and the recorded error text. Error text can contain values from your data (for example `Key (email)=(ada@example.com) already exists`): secrets are masked, personal data is not, so read the payload in the dialog before you send it. Requests go over HTTPS only (plain HTTP only to a local Ollama, which needs no key), go only to the destination you confirmed, never follow redirects, and error messages never contain the key. The CLI never calls a provider.

## Desktop surface

The app is PySide6-Essentials / Qt 6. It does not embed a web view, start a localhost server, or load remote pages. Do not add Qt WebEngine.

## Theme file

`~/.plumbnote/settings.json` may contain `{"theme": "dark"}`, `"light"`, or `"system"`. PlumbDoctor reads that preference. It does not store credentials there.
