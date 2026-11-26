# Release checklist

Use this list before tagging a release. Push the work on a feature branch. Never push directly to `main`.

- [ ] CI green on the release branch
- [ ] No secrets in the repository or README (no API keys, bearer tokens, or live key examples in tracked files)
- [ ] Exe smoke test, or the tag workflow `.github/workflows/release.yml`
- [ ] Tag matches `v*` so the Windows executable workflow can publish
- [ ] Never pushing to `main`