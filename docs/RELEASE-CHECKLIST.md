# Release checklist

Use this list before tagging or publishing a `feat/v1-provider-sync` release. Push only to `feat/v1-provider-sync`, not `main`.

- [ ] CI green on the release branch
- [ ] No secrets in the repository or README (no API keys, bearer tokens, or `sk-` examples in tracked files)
- [ ] Exe smoke test
- [ ] Never pushing to `main`