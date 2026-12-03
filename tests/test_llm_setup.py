import io
import os
import tempfile
import unittest
from unittest import mock

import requests

from app import llm
from app.api import create_app
from app.cli import main
from app.envfile import load_env
from app.llm import GeminiClient, make_action_plan, safe_reason
from tests.helpers import FakeFetcher, small_site
from tests.test_llm import FakeLLM, analyse


class EnvFileTests(unittest.TestCase):
    def load(self, text, env=None):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, ".env")
            with open(path, "w") as fh:
                fh.write(text)
            with mock.patch.dict(os.environ, env or {}, clear=True):
                loaded = load_env(path)
                return loaded, dict(os.environ)

    def test_reads_plain_quoted_export_and_comment_lines(self):
        loaded, env = self.load('# c\nGEMINI_API_KEY=abc123\nGROQ_API_KEY="q w"\nexport LLM_MODEL=m1 # note\n\nbad line\n')
        self.assertEqual(env["GEMINI_API_KEY"], "abc123")
        self.assertEqual(env["GROQ_API_KEY"], "q w")
        self.assertEqual(env["LLM_MODEL"], "m1")

    def test_empty_values_are_ignored(self):
        loaded, env = self.load("GEMINI_API_KEY=\n")
        self.assertEqual((loaded, "GEMINI_API_KEY" in env), ([], False))

    def test_real_environment_wins(self):
        _, env = self.load("GEMINI_API_KEY=from_file\n", {"GEMINI_API_KEY": "from_shell"})
        self.assertEqual(env["GEMINI_API_KEY"], "from_shell")

    def test_missing_file_is_fine(self):
        self.assertEqual(load_env("/nonexistent/.env"), [])


class LlmStatusTests(unittest.TestCase):
    def test_health_reports_no_llm(self):
        app = create_app(fetcher=FakeFetcher(small_site()), llm_client=None)
        self.assertEqual(app.test_client().get("/api/health").get_json()["llm"],
                         {"configured": False, "provider": None, "model": None})

    def test_health_reports_configured_llm(self):
        app = create_app(fetcher=FakeFetcher(small_site()), llm_client=FakeLLM())
        self.assertEqual(app.test_client().get("/api/health").get_json()["llm"]["provider"], "fake")

    def test_gemini_key_is_sent_in_header_not_url(self):
        fake = mock.Mock()
        fake.json.return_value = {"candidates": [{"content": {"parts": [{"text": "{}"}]}}]}
        with mock.patch.object(llm.requests, "post", return_value=fake) as post:
            GeminiClient("SECRET-KEY").complete("hi")
        self.assertNotIn("SECRET-KEY", post.call_args.args[0])
        self.assertNotIn("params", post.call_args.kwargs)
        self.assertEqual(post.call_args.kwargs["headers"]["x-goog-api-key"], "SECRET-KEY")

    def test_failure_note_shows_http_status_but_never_the_key(self):
        response = mock.Mock(status_code=401)
        error = requests.exceptions.HTTPError("401 for url https://x/?key=SECRET-KEY", response=response)
        metrics, overall = analyse()
        plan = make_action_plan(metrics, overall, FakeLLM(error=error))
        self.assertIn("HTTP 401", plan["note"])
        self.assertNotIn("SECRET-KEY", plan["note"])

    def test_safe_reason_variants(self):
        self.assertIn("404", safe_reason(requests.exceptions.HTTPError(response=mock.Mock(status_code=404))))
        self.assertEqual(safe_reason(requests.exceptions.Timeout()), "timed out")
        self.assertIn("connect", safe_reason(requests.exceptions.ConnectionError()))


class CheckLlmCliTests(unittest.TestCase):
    def run_check(self, client):
        out = io.StringIO()
        code = main(["--check-llm"], llm_client=client, out=out)
        return code, out.getvalue()

    def test_ok(self):
        code, text = self.run_check(FakeLLM('{"ok": true}'))
        self.assertEqual(code, 0)
        self.assertIn("LLM check OK", text)

    def test_not_configured(self):
        code, text = self.run_check(None)
        self.assertEqual(code, 1)
        self.assertIn("No LLM configured", text)

    def test_failure_is_reported(self):
        code, text = self.run_check(FakeLLM(error=requests.exceptions.Timeout()))
        self.assertEqual((code, "timed out" in text), (1, True))


if __name__ == "__main__":
    unittest.main()
