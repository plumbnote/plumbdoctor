"""Check GitHub Releases for a newer PlumbDoctor (the approach of PlumbCenter's updater.py).

One anonymous HTTPS GET to api.github.com/repos/plumbnote/plumbdoctor/releases/latest: no
token, cookies, trace data, settings or identifiers beyond what any HTTPS request carries
(GitHub sees the IP address and the User-Agent "plumbdoctor-update-check"). Redirects may only
go to api.github.com. Nothing is downloaded or installed; the desktop app shows a link.

Off with PLUMBDOCTOR_NO_UPDATE_CHECK=1 or the desktop app's "Check for updates" setting.
The CLI never checks on its own.
"""

import json
import os
import re
import threading
import urllib.error
import urllib.request
from urllib.parse import urlsplit

from . import __version__

REPO = "plumbnote/plumbdoctor"
API_HOST = "api.github.com"
LATEST_URL = f"https://{API_HOST}/repos/{REPO}/releases/latest"
ENV_OFF = "PLUMBDOCTOR_NO_UPDATE_CHECK"
_UA = "plumbdoctor-update-check"
_VER = re.compile(r"(\d+)(?:\.(\d+))?(?:\.(\d+))?")


class UpdateCheckError(Exception):
    pass


def disabled_by_env(environ=os.environ):
    return environ.get(ENV_OFF, "").strip().lower() not in ("", "0", "false", "no")


def parse_version(text):
    """'v1.2.3', '1.2', '1.3.0rc1' -> (1, 2, 3); None when there is no number."""
    m = _VER.search(str(text or "").strip().lstrip("vV"))
    return tuple(int(g) if g else 0 for g in m.groups()) if m else None


def is_newer(latest, current):
    a, b = parse_version(latest), parse_version(current)
    return a is not None and b is not None and a > b


def _https_api(url):
    parts = urlsplit(url)
    return parts.scheme == "https" and (parts.hostname or "").lower() == API_HOST and not parts.username


class _ApiOnlyRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not _https_api(newurl):
            raise UpdateCheckError(f"refusing redirect to {urlsplit(newurl).hostname or 'unknown host'}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch_latest(timeout=10.0):
    """(version, release page URL) of the latest published release, or None when there is none."""
    request = urllib.request.Request(LATEST_URL, headers={
        "Accept": "application/vnd.github+json", "User-Agent": _UA})
    opener = urllib.request.build_opener(_ApiOnlyRedirect())
    try:
        with opener.open(request, timeout=timeout) as response:
            data = json.loads(response.read(2_000_000).decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise UpdateCheckError(f"GitHub returned HTTP {e.code}") from e
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise UpdateCheckError(f"could not reach GitHub: {e}") from e
    if not isinstance(data, dict) or not data.get("tag_name"):
        return None
    url = str(data.get("html_url") or "")
    if not url.startswith(f"https://github.com/{REPO}/"):
        url = f"https://github.com/{REPO}/releases/latest"
    return str(data["tag_name"]).lstrip("vV"), url


def check(current=__version__, fetch=fetch_latest):
    """{"version", "url"} when a newer release exists, else None. Never raises."""
    try:
        latest = fetch()
    except Exception:  # offline, rate-limited, bad JSON: an update check never gets in the way
        return None
    if latest and is_newer(latest[0], current):
        return {"version": latest[0], "url": latest[1]}
    return None


def check_in_background(callback, current=__version__, fetch=fetch_latest):
    """Run check() on a daemon thread and pass its result to callback there. Returns the thread."""
    thread = threading.Thread(target=lambda: callback(check(current, fetch)),
                              name="plumbdoctor-update-check", daemon=True)
    thread.start()
    return thread
