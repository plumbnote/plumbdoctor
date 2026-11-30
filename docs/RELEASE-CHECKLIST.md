# Release checklist

Use this list before tagging a release. Push the work on a feature branch. Never push directly to `main`.

- [ ] CI green on the release branch (tests on Linux/Windows/macOS and both installer jobs)
- [ ] `__version__` in `plumbdoctor/__init__.py`, `pyproject.toml` and `CHANGELOG.md` all match
- [ ] No secrets in the repository or README (no API keys, bearer tokens, or live key examples in tracked files)
- [ ] Screenshots current (`python scripts/capture_screenshots.py`) if the UI changed
- [ ] Merge the PR, then tag `main`: `git tag vX.Y.Z && git push origin vX.Y.Z`
- [ ] Release workflow attached `plumbdoctor-windows-x64.zip`, the wheel, the sdist and `SHA256SUMS.txt`
- [ ] Unzip the Windows asset on a clean machine and run `plumbdoctor-gui.exe`
- [ ] One-line installers work from `main` (`irm .../install.ps1 | iex`, `curl .../install.sh | sh`)
- [ ] Repository Settings → Social preview shows `docs/social-preview.png`
