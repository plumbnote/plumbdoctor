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
REAL_HTTP_POST = ai._http_post  # captured before setUp patches it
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
        return ai.diagnose_with_ai(DIAGNOSIS, home=self.home)

    def _assert_unavailable(self, reason):
        result = self._ask()
        self.assertFalse(result["available"])
        self.assertIn(reason, result["error"])
        self.assertEqual(result["text"], "")
        self.post.assert_not_called()
        return result

    def test_missing_file(self):
        self._assert_unavailable("no providers.json in")

    def test_malformed_files(self):
        self._write_config("{bad")
        self._assert_unavailable("could not be read as JSON")
        for text in ("[]", "{}", '{"providers": []}', '{"providers": {}}'):
            with self.subTest(text=text):
                self._write_config(text)
                self._assert_unavailable("no supported provider is enabled")

    def test_no_key(self):
        self._config({"openai": self._provider()})
        self.keyring.return_value = None
        result = self._assert_unavailable("no key for openai")
        self.assertEqual(result["provider"], "openai")

    def test_no_key_without_keyring_names_the_extra(self):
        self._config({"openai": self._provider()})
        self.keyring.return_value = None
        with mock.patch.object(ai, "find_spec", return_value=None):
            self._assert_unavailable("plumbdoctor[ai]")

    def test_disabled_provider(self):
        self._config({"openai": self._provider(enabled=False)}, "openai")
        self._assert_unavailable("no supported provider is enabled")
        self.keyring.assert_not_called()

    def test_missing_model_is_named(self):
        provider = self._provider()
        del provider["default_model"]
        self._config({"openai": provider})
        self._assert_unavailable("default_model is missing for openai")

    def test_ask_ai_picks_the_provider_the_sidebar_shows(self):
        from plumbdoctor.providers import sync_providers
        self._config({"anthropic": self._provider(), "openai": self._provider()}, "anthropic")
        self.assertEqual(sync_providers(self.home)["provider"], "openai")
        self.assertEqual(ai.describe_request(DIAGNOSIS, self.home)["provider"], "openai")
        self.assertEqual(self._ask()["provider"], "openai")

    def test_keyring_lookup_uses_the_bare_provider_id(self):
        # SU-01: the shared contract is service "plumbnote", username "<id>".
        self._config({"groq": self._provider("https://api.groq.com/openai/v1")})
        self._ask()
        self.keyring.assert_called_with("groq")
        self.assertEqual(ai._KEYRING_SERVICE, "plumbnote")

    def test_describe_request_explains_why_nothing_would_be_sent(self):
        request = ai.describe_request(DIAGNOSIS, self.home)
        self.assertFalse(request["available"])
        self.assertIn("providers.json", request["error"])

    def test_sends_exactly_the_confirmed_request(self):
        self._config({"openai": self._provider()})
        request = ai.describe_request(DIAGNOSIS, self.home)
        self.assertTrue(ai.diagnose_with_ai(DIAGNOSIS, self.home, request)["available"])
        sent = json.loads(self.post.call_args.args[2])["messages"][-1]["content"]
        self.assertEqual(sent, request["payload"])

    def test_settings_changed_after_consent_are_not_used(self):
        self._config({"openai": self._provider()})
        request = ai.describe_request(DIAGNOSIS, self.home)
        self._config({"openai": self._provider("https://elsewhere.example/v1")})
        result = ai.diagnose_with_ai(DIAGNOSIS, self.home, request)
        self.assertFalse(result["available"])
        self.assertIn("changed after you confirmed", result["error"])
        self.post.assert_not_called()

    def test_local_ollama_needs_no_key(self):
        self.keyring.return_value = None
        for url in ("http://localhost:11434/v1", "http://[::1]:11434/v1"):
            self._config({"ollama": self._provider(url)})
            self.assertTrue(self._ask()["available"], url)
            self.assertNotIn("Authorization", self.post.call_args.args[1])

    def test_remote_ollama_still_needs_a_key(self):
        self.keyring.return_value = None
        self._config({"ollama": self._provider("https://ollama.example.com/v1")})
        self._assert_unavailable("no key for ollama")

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
            result = ai.diagnose_with_ai(DIAGNOSIS)
        self.assertTrue(result["available"])

    def test_other_provider_ids_have_no_transport(self):
        self._config({"gemini": self._provider()})
        self._assert_unavailable("no supported provider is enabled")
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
                self.assertIn("must be an https URL", self._ask()["error"])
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
        # A real opener against a local server that answers 302: the target
        # must never be requested (and so never sees the key).
        import http.server
        import threading

        hits = []

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                hits.append(self.path)
                self.rfile.read(int(self.headers.get("Content-Length") or 0))  # drain the body first
                self.send_response(302)
                self.send_header("Location", "/stolen")
                self.send_header("Content-Length", "0")
                self.end_headers()

            do_GET = do_POST

            def log_message(self, *args):
                pass

        server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)

        url = f"http://127.0.0.1:{server.server_port}/v1/chat/completions"
        with self.assertRaises(urllib.error.HTTPError) as caught:
            REAL_HTTP_POST(url, {"Authorization": f"Bearer {KEY}"}, b"{}", 5)
        self.assertEqual(caught.exception.code, 302)
        self.assertEqual(hits, ["/v1/chat/completions"])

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
