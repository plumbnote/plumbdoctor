"""Tests for sync_providers — provider configuration sync.

No sockets, no real keyring.  Only the four keys
``configured``, ``provider``, ``enabled``, ``error`` are ever returned.
``sk-LEAK`` must never appear in repr(result) in any scenario.
"""

import json
import os
import tempfile
import unittest
from unittest import mock

from plumbdoctor import providers


class SyncProviderTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = tmp.name

    def _providers(self, text):
        path = os.path.join(self.home, "providers.json")
        with open(path, "w", encoding="utf-8-sig") as f:
            f.write(text)
        return path

    def _call(self, home=None):
        return providers.sync_providers(home=home)

    def test_missing_file(self):
        result = self._call(home="/nonexistent/path")
        self.assertEqual(
            result,
            {"configured": False, "provider": None, "enabled": [], "error": "not configured"},
        )

    def test_malformed_json(self):
        for text in ("{bad", "[]", "{}", '{"providers": []}', '{"providers": {}}'):
            with self.subTest(text=text):
                self._providers(text)
                result = self._call(home=self.home)
                self.assertEqual(
                    result,
                    {"configured": False, "provider": None, "enabled": [], "error": "not configured"},
                )

    def test_no_enabled_provider(self):
        self._providers('{"providers": {"openai": {"secret": "key"}}}')
        result = self._call(home=self.home)
        self.assertEqual(
            result,
            {"configured": False, "provider": None, "enabled": [], "error": "not configured"},
        )

    def test_enabled_provider_with_defaults(self):
        self._providers(
            json.dumps(
                {
                    "version": 1,
                    "providers": {
                        "openai": {"enabled": True, "base_url": "https://api.openai.com/v1", "default_model": "gpt-4"},
                        "groq": {"enabled": True, "base_url": "https://api.groq.com/openai/v1", "default_model": "llama-3"},
                    },
                    "defaults": {"plumbdoctor": "groq"},
                }
            )
        )
        result = self._call(home=self.home)
        self.assertTrue(result["configured"])
        self.assertEqual(result["provider"], "groq")  # defaults.plumbdoctor wins
        self.assertIn("groq", result["enabled"])
        self.assertIsNone(result["error"])

    def test_enabled_provider_first_when_no_defaults(self):
        self._providers(
            json.dumps(
                {
                    "version": 1,
                    "providers": {
                        "openai": {"enabled": True, "base_url": "https://api.openai.com/v1", "default_model": "gpt-4"},
                        "groq": {"enabled": True, "base_url": "https://api.groq.com/openai/v1", "default_model": "llama-3"},
                    },
                }
            )
        )
        result = self._call(home=self.home)
        self.assertTrue(result["configured"])
        self.assertEqual(result["provider"], "openai")  # first enabled transport provider
        self.assertIn("openai", result["enabled"])
        self.assertIn("groq", result["enabled"])
        self.assertIsNone(result["error"])

    def test_plumnote_home_environment(self):
        self._providers(
            json.dumps(
                {
                    "version": 1,
                    "providers": {
                        "openai": {"enabled": True, "base_url": "https://api.openai.com/v1", "default_model": "gpt-4"},
                    },
                }
            )
        )
        with mock.patch.dict(os.environ, {"PLUMBNOTE_HOME": self.home}):
            result = providers.sync_providers()
        self.assertTrue(result["configured"])
        self.assertEqual(result["provider"], "openai")
        self.assertIsNone(result["error"])

    def test_result_has_only_four_keys(self):
        """Result must contain exactly the keys: configured, provider, enabled, error."""
        self._providers(
            json.dumps(
                {
                    "version": 1,
                    "providers": {
                        "openai": {"enabled": True, "base_url": "https://api.openai.com/v1", "default_model": "gpt-4"},
                    },
                }
            )
        )
        result = self._call(home=self.home)
        self.assertSetEqual(set(result.keys()), {"configured", "provider", "enabled", "error"})
        # No secret, base_url, default_model, or any other key
        self.assertNotIn("secret", result)
        self.assertNotIn("base_url", result)
        self.assertNotIn("default_model", result)

    def test_provider_not_a_key(self):
        """Never return an API key, the secret field, or any value that was a key."""
        self._providers(
            json.dumps(
                {
                    "version": 1,
                    "providers": {
                        "openai": {"enabled": True, "secret": "sk-abc123"},
                    },
                }
            )
        )
        result = self._call(home=self.home)
        self.assertTrue(result["configured"])
        # The result dict must not contain the secret value
        self.assertNotIn("secret", json.dumps(result))
        # provider should be the id string, not the settings dict
        self.assertIsInstance(result["provider"], str)
        self.assertNotIn("sk-abc123", str(result))

    # --- sk-LEAK must never appear in repr(result) ---

    def test_sk_leak_in_provider_name(self):
        self._providers(
            json.dumps(
                {
                    "providers": {
                        "sk-LEAK": {"enabled": True, "base_url": "https://api.example.com/v1", "default_model": "m"},
                    }
                }
            )
        )
        result = self._call(home=self.home)
        self.assertNotIn("sk-LEAK", repr(result))
        self.assertEqual(result, {"configured": False, "provider": None, "enabled": [], "error": "not configured"})

    def test_sk_leak_in_defaults_plumbdoctor(self):
        self._providers(
            json.dumps(
                {
                    "providers": {
                        "openai": {"enabled": True, "base_url": "https://api.openai.com/v1", "default_model": "gpt-4"},
                    },
                    "defaults": {"plumbdoctor": "sk-LEAK"},
                }
            )
        )
        result = self._call(home=self.home)
        self.assertNotIn("sk-LEAK", repr(result))

    def test_sk_leak_in_secret(self):
        self._providers(
            json.dumps(
                {
                    "providers": {
                        "openai": {
                            "enabled": True,
                            "secret": "sk-LEAK-key",
                            "base_url": "https://api.openai.com/v1",
                            "default_model": "gpt-4",
                        }
                    }
                }
            )
        )
        result = self._call(home=self.home)
        self.assertNotIn("sk-LEAK", repr(result))

    def test_sk_leak_in_base_url(self):
        self._providers(
            json.dumps(
                {
                    "providers": {
                        "openai": {
                            "enabled": True,
                            "secret": "real-key",
                            "base_url": "https://sk-LEAK.example.com/v1",
                            "default_model": "gpt-4",
                        }
                    }
                }
            )
        )
        result = self._call(home=self.home)
        self.assertNotIn("sk-LEAK", repr(result))

    def test_sk_leak_in_malformed_file(self):
        self._providers("{bad sk-LEAK json")
        result = self._call(home=self.home)
        self.assertNotIn("sk-LEAK", repr(result))
        self.assertEqual(
            result,
            {"configured": False, "provider": None, "enabled": [], "error": "not configured"},
        )


if __name__ == "__main__":
    unittest.main()