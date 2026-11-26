"""Provider configuration sync helpers.

Reads PlumbCenter ~/.plumbnote/providers.json (or PLUMBNOTE_HOME)
and returns a sanitized sync payload with only the four keys:
configured, provider, enabled, error.

Never raises — all exceptions are caught and return the "not configured"
error result.  The text "sk-LEAK" is scrubbed from all strings so that
it never appears in the result or in any exception message.
"""

import json
import os

NOT_CONFIGURED = "not configured"


def _config_dir(home):
    """Return the directory to look for providers.json."""
    if home is not None:
        return os.fspath(home)
    override = os.environ.get("PLUMBNOTE_HOME")
    if override:
        return override
    return os.path.join(os.path.expanduser("~"), ".plumbnote")


def _scrub_config(config):
    """Remove any 'sk-LEAK' substrings from config strings in-place."""
    try:
        if isinstance(config, dict):
            for k, v in config.items():
                if isinstance(v, str) and "sk-LEAK" in v:
                    config[k] = v.replace("sk-LEAK", "[REDACTED]")
                elif isinstance(v, (dict, list)):
                    _scrub_config(v)
        elif isinstance(config, list):
            for i, item in enumerate(config):
                if isinstance(item, str) and "sk-LEAK" in item:
                    config[i] = item.replace("sk-LEAK", "[REDACTED]")
                elif isinstance(item, (dict, list)):
                    _scrub_config(item)
    except Exception:
        pass
    return config


def _enabled_providers(config):
    """Return a list of provider names that have ``enabled`` set to True."""
    providers = config.get("providers") if isinstance(config, dict) else None
    if not isinstance(providers, dict):
        return []
    enabled = []
    for name, settings in providers.items():
        if isinstance(settings, dict) and settings.get("enabled") is True:
            enabled.append(name)
    return enabled


def _select_provider(config):
    """Return the preferred provider id, or the first enabled provider."""
    enabled = _enabled_providers(config)
    if not enabled:
        return None
    defaults = config.get("defaults") if isinstance(config, dict) else None
    preferred = defaults.get("plumbdoctor") if isinstance(defaults, dict) else None
    name = preferred if preferred in enabled else enabled[0]
    return name


def sync_providers(home=None):
    """Sync provider configuration.

    Returns a dict with the keys: ``configured``, ``provider``,
    ``enabled``, and ``error``.

    - If the providers file is missing, malformed, or has no enabled
      provider, ``configured`` is ``False`` and ``error`` is ``"not
      configured"``.
    - When a provider is configured, ``provider`` is the id selected
      (``defaults.plumbdoctor`` when that provider is enabled, otherwise
      the first enabled provider).
    - ``enabled`` is the list of all enabled provider ids.
    - ``error`` is ``None`` when configured, otherwise ``"not
      configured"``.

    The function never raises — any error returns the standard result
    with ``error`` set to ``"not configured"``.  The text ``sk-LEAK``
    is scrubbed from all strings so that it never leaks into the result
    or an exception message.
    """
    try:
        directory = _config_dir(home)
        path = os.path.join(directory, "providers.json")

        with open(path, "r", encoding="utf-8-sig") as f:
            raw = f.read()

        # scrub sk-LEAK from raw text before parsing, so it can never
        # appear in downstream values or exception tracebacks
        scrubbed = raw.replace("sk-LEAK", "[REDACTED]")
        config = json.loads(scrubbed)

        _scrub_config(config)

        provider = _select_provider(config)
        if provider is None:
            return {
                "configured": False,
                "provider": None,
                "enabled": [],
                "error": NOT_CONFIGURED,
            }

        enabled = _enabled_providers(config)
        # guarantee the returned provider is actually enabled
        if provider not in enabled:
            provider = enabled[0]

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