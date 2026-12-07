# Contributing to PlumbDoctor

PlumbDoctor is a native Qt 6 desktop app and a standard-library command line tool. It does not ship a web UI.

## Branches

Work happens on a feature branch. Never push directly to `main`. Open a pull request and wait until GitHub Actions is green before merging.

```sh
git checkout -b feat/short-description
```

Push that branch with `git push -u origin feat/short-description`.

## Tests

Use Python 3.11 or newer. From the repository root:

```sh
pip install -e ".[gui,dev]"
```

Run the suite with a headless Qt platform:

```sh
QT_QPA_PLATFORM=offscreen python -m unittest discover -s tests -v
QT_QPA_PLATFORM=offscreen python -m pytest -q
```

On PowerShell:

```powershell
$env:QT_QPA_PLATFORM = "offscreen"
python -m unittest discover -s tests -v
python -m pytest -q
```

The desktop UI uses `PySide6-Essentials` only. Do not add Qt WebEngine, Qt Addons, or a local browser server.

## Screenshots

If you change the UI, regenerate the README screenshots (offscreen, from the bundled example):

```sh
python scripts/capture_screenshots.py
```

## Secrets

Do not put API keys, bearer tokens, or passwords in the repository, in `providers.json`, in tests, or in log output. Provider secrets stay in the OS keyring (service `plumbnote`, username = provider id). The JSON field `"secret": "keyring"` means the key is not in the file.

## Windows executable

Tag builds use `.github/workflows/release.yml`. It zips the one-folder PyInstaller build, adds a wheel, sdist and `SHA256SUMS.txt`, and publishes a GitHub Release. Pull requests run tests and both installers only. They do not run PyInstaller.
