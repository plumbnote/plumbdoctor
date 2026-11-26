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

from plumbdoctor.ai import _config_dir, _select_transport_provider

NOT_CONFIGURED = "not configured"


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