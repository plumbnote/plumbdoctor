## What changes and why

Describe the user-visible problem this fixes or the workflow it improves.

## How it was tested

- [ ] `QT_QPA_PLATFORM=offscreen python -m pytest -q` passes locally
- [ ] New behavior has a test (GUI changes: an offscreen test in `tests/`)
- [ ] Fixtures use synthetic data (no real customer traces or secrets)
- [ ] README / CHANGELOG updated if behavior, flags or config keys changed
- [ ] Screenshots regenerated (`python scripts/capture_screenshots.py`) if the UI changed
