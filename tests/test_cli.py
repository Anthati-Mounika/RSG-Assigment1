import io
import json
import unittest
from contextlib import redirect_stderr

from app.cli import main
from tests.helpers import FakeFetcher, Resp, small_site


def run_cli(argv, site=None):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stderr(err):
        code = main(argv, fetcher=FakeFetcher(site or small_site()), llm_client=None, out=out)
    return code, out.getvalue(), err.getvalue()


class CliTests(unittest.TestCase):
    def test_summary_report_has_score_metrics_and_actions(self):
        code, out, _ = run_cli(["https://example.com"])
        self.assertEqual(code, 0)
        self.assertIn("OVERALL SEO SCORE", out)
        self.assertIn("Title and meta description", out)
        self.assertIn("ACTION LIST", out)

    def test_json_flag_prints_valid_json(self):
        code, out, _ = run_cli(["https://example.com", "--json", "--no-llm"])
        self.assertEqual(code, 0)
        self.assertEqual(len(json.loads(out)["metrics"]), 5)

    def test_invalid_url_exits_2_with_message(self):
        code, out, err = run_cli(["ftp://example.com"])
        self.assertEqual((code, out), (2, ""))
        self.assertIn("error:", err)

    def test_invalid_max_pages_exits_2(self):
        self.assertEqual(run_cli(["https://example.com", "--max-pages", "0"])[0], 2)
        self.assertEqual(run_cli(["https://example.com", "--max-pages", "999"])[0], 2)

    def test_unreachable_site_exits_1(self):
        code, _, err = run_cli(["https://example.com"], {"https://example.com/": Resp(error="timeout")})
        self.assertEqual(code, 1)
        self.assertIn("too long", err)


if __name__ == "__main__":
    unittest.main()
