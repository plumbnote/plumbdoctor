# Getting help

1. **Start with the docs.** [Quickstart](docs/QUICKSTART.md), [Troubleshooting](docs/TROUBLESHOOTING.md)
   (the old README FAQ lives there now), and `plumbdoctor guide` for step-by-step tours in the terminal
   (press `?` in the desktop app for the same tours).
2. **Check what the app sees.** `plumbdoctor import YOUR-RUN.json` prints the steps PlumbDoctor derived
   from your export, redacted. Most "wrong diagnosis" reports come from an export it read differently.
3. **Search the [issues](https://github.com/plumbnote/plumbdoctor/issues)**, then open one with the
   bug report form. Attach a **redacted, synthetic** trace: never real customer data or live keys.

Security problems: report them privately as described in [SECURITY.md](SECURITY.md), not in an issue.

PlumbDoctor is maintained by Nikolas Stepan / Plumbnote in spare time. There is no paid support and no
response-time promise; issues with a small trace that reproduces the problem get fixed first.
