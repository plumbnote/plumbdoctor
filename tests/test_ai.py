"""Tests for the optional AI hook. No sockets and no real keyring."""

import json
import os
import sys
import tempfile
import unittest
import urllib.error
from unittest import mock

from plumbdoctor import ai

KEY = "sk-test-0123456789"
DIAGNOSIS = {"ok": False, "missing_field": "email", "token": "trace-secret"}


def _reply(text):
    return json.dumps({"choices": [{"message": {"content": text}}]}).encode()


class AITests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = tmp.name
        self.keyring = self._patch("_keyring_get", return_value=KEY)
        self.post = self._patch("_http_post", return_value=_reply("Rename it."))

    def _patch(self, name, **kwargs):
        patcher = mock.patch.object(ai, name, **kwargs)
        self.addCleanup(patcher.stop)
        return patcher.start()

    def _write_config(self, text):
        with open(os.path.join(self.home, "providers.json"), "w") as f:
            f.write(text)

    def _config(self, providers, default=None):
        data = {"version": 1, "providers": providers, "defaults": {}}
        if default:
            data["defaults"]["plumbdoctor"] = default
        self._write_config(json.dumps(data))

    def _provider(self, base_url="https://api.openai.com/v1", enabled=True):
        return {"enabled": enabled, "base_url": base_url,
                "default_model": "test-model", "secret": "keyring"}

    def _ask(self):
        return ai.diagnose_with_ai({}, None, DIAGNOSIS, home=self.home)

    def _assert_not_configured(self):
        self.assertEqual(
            self._ask(),
            {"available": False, "provider": None, "text": "",
             "error": "not configured"},
        )
        self.post.assert_not_called()

    def test_missing_file(self):
        self._assert_not_configured()

    def test_malformed_files(self):
        for text in ("{bad", "[]", "{}", '{"providers": []}', '{"providers": {}}'):
            with self.subTest(text=text):
                self._write_config(text)
                self._assert_not_configured()

    def test_no_key(self):
        self._config({"openai": self._provider()})
        self.keyring.return_value = None
        self._assert_not_configured()

    def test_disabled_provider(self):
        self._config({"openai": self._provider(enabled=False)}, "openai")
        self._assert_not_configured()
        self.keyring.assert_not_called()

    def test_success_sends_only_redacted_diagnosis(self):
        self._config({"openai": self._provider()}, "openai")
        result = self._ask()
        self.assertEqual(result, {"available": True, "provider": "openai",
                                  "text": "Rename it.", "error": None})
        url, headers, body, timeout = self.post.call_args.args
        self.assertEqual(url, "https://api.openai.com/v1/chat/completions")
        self.assertEqual(headers["Authorization"], f"Bearer {KEY}")
        self.assertEqual(timeout, 20)
        self.assertNotIn(b"trace-secret", body)
        user = json.loads(body)["messages"][-1]["content"]
        self.assertEqual(json.loads(user)["token"], "[REDACTED]")
        self.assertNotIn(KEY, json.dumps(result))

    def test_default_wins_and_disabled_default_falls_back(self):
        groq = self._provider("https://api.groq.com/openai/v1")
        self._config({"openai": self._provider(), "groq": groq}, "groq")
        self.assertEqual(self._ask()["provider"], "groq")
        self._config({"groq": self._provider(enabled=False),
                      "openai": self._provider()}, "groq")
        self.assertEqual(self._ask()["provider"], "openai")

    def test_home_comes_from_environment(self):
        self._config({"openai": self._provider()})
        with mock.patch.dict(os.environ, {"PLUMBNOTE_HOME": self.home}):
            result = ai.diagnose_with_ai({}, None, DIAGNOSIS)
        self.assertTrue(result["available"])

    def test_other_provider_ids_have_no_transport(self):
        self._config({"gemini": self._provider()})
        result = self._ask()
        self.assertEqual(result["error"], "provider transport not enabled")
        self.assertFalse(result["available"])
        self.keyring.assert_not_called()
        self.post.assert_not_called()

    def test_disallowed_base_urls_never_send(self):
        cases = [
            ("openai", "http://api.openai.com/v1"),
            ("openai", "http://localhost:11434/v1"),
            ("ollama", "http://192.168.1.5:11434/v1"),
            ("ollama", "http://localhost.example.com/v1"),
            ("ollama", "http://localhost@example.com/v1"),
            ("openai", "https://user:pw@example.com/v1"),
            ("openai", "file:///c:/x"),
            ("openai", "https://example.com/v1?x=1"),
            ("openai", "https://example.com:bad/v1"),
            ("openai", None),
        ]
        for provider_id, url in cases:
            with self.subTest(url=url):
                self._config({provider_id: self._provider(url)})
                self.assertEqual(self._ask()["error"], "base_url is not allowed")
        self.post.assert_not_called()

    def test_ollama_loopback_http_is_allowed(self):
        for url in ("http://127.0.0.1:11434/v1", "http://localhost:11434/v1/"):
            self._config({"ollama": self._provider(url)})
            self.assertTrue(self._ask()["available"], url)

    def test_failures_never_leak_the_key(self):
        self._config({"openai": self._provider()})
        failures = [
            OSError(f"boom {KEY}"),
            ValueError(f"bad header Bearer {KEY}"),
            urllib.error.HTTPError("https://x", 401, KEY, {}, None),
        ]
        for failure in failures:
            self.post.side_effect = failure
            result = self._ask()
            self.assertFalse(result["available"])
            self.assertNotIn(KEY, json.dumps(result))
        self.assertEqual(result["error"], "provider returned HTTP 401")

    def test_echoed_key_is_removed(self):
        self._config({"openai": self._provider()})
        self.post.return_value = _reply(f"your key is {KEY}")
        self.assertEqual(self._ask()["text"], "your key is [REDACTED]")

    def test_invalid_responses(self):
        self._config({"openai": self._provider()})
        for raw in (b"not json", b"{}", _reply(""), _reply(None),
                    b" " * 1_000_001):
            self.post.return_value = raw
            self.assertEqual(self._ask()["error"], "invalid provider response")

    def test_redirects_are_refused(self):
        self.assertIsNone(ai._NoRedirect().redirect_request(
            None, None, 307, "", {}, "https://elsewhere.example/"))

    def test_dpapi_only_when_file_exists(self):
        self._config({"openai": self._provider()})
        self.keyring.return_value = None
        unprotect = self._patch("_dpapi_unprotect", return_value=KEY.encode())
        with mock.patch.object(sys, "platform", "win32"):
            self.assertFalse(self._ask()["available"])
            unprotect.assert_not_called()
            os.mkdir(os.path.join(self.home, "secrets"))
            with open(os.path.join(self.home, "secrets", "openai.bin"), "wb") as f:
                f.write(b"blob")
            self.assertTrue(self._ask()["available"])


if __name__ == "__main__":
    unittest.main()
