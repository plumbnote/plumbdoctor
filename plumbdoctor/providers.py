"""Provider configuration sync helpers.

Reads PlumbCenter ~/.plumbnote/providers.json (or PLUMBNOTE_HOME)
and returns a sanitized sync payload with only the four keys:
configured, provider, enabled, error.

Never raises — all exceptions are caught and return the "not configured"
error result.  Provider ids are filtered to ids in ai._TRANSPORT_IDS, so
a key pasted as a provider name is never returned.
"""

import json
import os
from pathlib import Path

from plumbdoctor.ai import _config_dir, _select_transport_provider

NOT_CONFIGURED = "not configured"
_THEME_NAMES = ("dark", "light", "system")


def sync_providers(home=None):
    """Sync provider configuration.

    Returns a dict with the keys: ``configured``, ``provider``,
    ``enabled``, and ``error``.

    - If the providers file is missing, malformed, or has no enabled
      transport provider, ``configured`` is ``False`` and ``error`` is
      ``"not configured"``.
    - When a provider is configured, ``provider`` is the id selected
      (``defaults.plumbdoctor`` when that provider is enabled, otherwise
      the first enabled transport provider).
    - ``enabled`` is the list of all enabled provider ids that are
      transport ids.
    - ``error`` is ``None`` when configured, otherwise ``"not
      configured"``.

    The function never raises — any error returns the standard result
    with ``error`` set to ``"not configured"``.
    """
    try:
        directory = _config_dir(home)
        path = os.path.join(directory, "providers.json")

        with open(path, "r", encoding="utf-8-sig") as f:
            config = json.load(f)

        provider, enabled = _select_transport_provider(config)
        if provider is None:
            return {
                "configured": False,
                "provider": None,
                "enabled": [],
                "error": NOT_CONFIGURED,
            }

        return {
            "configured": True,
            "provider": provider,
            "enabled": enabled,
            "error": None,
        }
    except Exception:
        return {
            "configured": False,
            "provider": None,
            "enabled": [],
            "error": NOT_CONFIGURED,
        }


def default_settings_path(home=None):
    """Return ``<home>/settings.json`` or ``~/.plumbnote/settings.json``."""
    directory = _config_dir(home)
    return Path(directory) / "settings.json"


def load_theme_preference(path=None, home=None):
    """Read the shared PlumbCenter theme from settings.json.

    Returns ``"dark"``, ``"light"``, or ``"system"`` when the file has a
    usable theme. A missing file returns ``None`` so a local preference can
    stand. Malformed JSON or an unknown theme returns ``"dark"``. Never
    raises, and never returns any value other than those four.
    """
    target = Path(path) if path is not None else default_settings_path(home)
    if not target.is_file():
        return None
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except Exception:
        return "dark"
    if not isinstance(data, dict):
        return "dark"
    raw = data.get("theme")
    if not isinstance(raw, str):
        return "dark"
    normalized = raw.strip().lower()
    if normalized in _THEME_NAMES:
        return normalized
    return "dark"


def format_provider_status(summary):
    """One-line status for the UI. Uses only the provider id.

    Never includes secrets, file paths, or the raw providers document.
    """
    if not isinstance(summary, dict) or summary.get("configured") is not True:
        return "Not configured"
    provider = summary.get("provider")
    if not isinstance(provider, str):
        return "Not configured"
    if not provider or any(char in provider for char in " \n\r\t/\\"):
        return "Not configured"
    lowered = provider.lower()
    if "sk-" in lowered or "secret" in lowered or "token" in lowered or "key" in lowered:
        return "Not configured"
    return f"Provider: {provider}"