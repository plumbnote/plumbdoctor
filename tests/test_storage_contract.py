"""An existing user's files still load after the move to plumbnote-common.

The home, settings.json, providers.json and keys are written the way PlumbCenter and
PlumbDoctor 1.x wrote them; only the real OS calls are faked (keyring module, DPAPI off
Windows). The names are the shared contract: keyring service "plumbnote", account "<id>",
Windows fallback <home>/secrets/<id>.bin.
"""

import json
import os
import sys
import tempfile
import types
import unittest
from unittest import mock

from plumbdoctor import ai, providers

KEY = "sk-existing-user-0123456789"


class ExistingUserTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = tmp.name
        env = mock.patch.dict(os.environ, {"PLUMBNOTE_HOME": self.home})
        env.start()
        self.addCleanup(env.stop)
        # PowerShell writes a BOM; PlumbCenter keeps keys of other apps in both files.
        with open(os.path.join(self.home, "providers.json"), "w", encoding="utf-8-sig") as f:
            json.dump({"version": 1,
                       "providers": {"openai": {"enabled": True, "secret": "keyring",
                                                "base_url": "https://api.openai.com/v1",
                                                "default_model": "gpt-test"}},
                       "defaults": {"plumbdoctor": "openai"}}, f)
        with open(os.path.join(self.home, "settings.json"), "w", encoding="utf-8") as f:
            json.dump({"theme": "light", "plumbcenter": {"window": [1, 2]}}, f)
        self.calls = []

    def _fake_keyring(self, store):
        def get_password(service, account):
            self.calls.append((service, account))
            return store.get((service, account))
        return types.SimpleNamespace(get_password=get_password)

    def test_home_comes_from_plumbnote_home(self):
        self.assertEqual(ai._config_dir(None), self.home)
        self.assertEqual(str(providers.default_settings_path()),
                         os.path.join(self.home, "settings.json"))

    def test_settings_and_providers_load(self):
        self.assertEqual(providers.load_theme_preference(), "light")
        self.assertEqual(providers.sync_providers(),
                         {"configured": True, "provider": "openai",
                          "enabled": ["openai"], "error": None})

    def test_keyring_key_loads_from_service_plumbnote_account_id(self):
        fake = self._fake_keyring({("plumbnote", "openai"): KEY})
        with mock.patch.dict(sys.modules, {"keyring": fake}):
            prepared = ai._prepare(None)
        self.assertEqual(prepared[:2], ("openai", KEY))
        self.assertEqual(self.calls[0], ("plumbnote", "openai"))

    def test_dpapi_file_key_loads_from_secrets_id_bin(self):
        os.mkdir(os.path.join(self.home, "secrets"))
        path = os.path.join(self.home, "secrets", "openai.bin")
        if sys.platform == "win32":  # a real current-user blob, as PlumbCenter writes it
            from plumbnote_common.secrets import dpapi_protect
            blob = dpapi_protect(KEY.encode("utf-8"))
            unprotect = mock.patch.object(ai, "_dpapi_unprotect", wraps=ai._dpapi_unprotect)
        else:
            blob = b"blob"
            unprotect = mock.patch.object(ai, "_dpapi_unprotect", return_value=KEY.encode())
        with open(path, "wb") as f:
            f.write(blob)
        empty = self._fake_keyring({})
        with mock.patch.dict(sys.modules, {"keyring": empty}), \
                mock.patch.object(sys, "platform", "win32"), unprotect as spy:
            prepared = ai._prepare(None)
        self.assertEqual(prepared[:2], ("openai", KEY))
        spy.assert_called_once_with(blob)


if __name__ == "__main__":
    unittest.main()
