"""End-to-end tests over REAL HTTP against the bundled demo site (no internet needed).

The demo site is built with known problems, so every number below is known in advance.
These tests exercise the real Fetcher: redirects, HEAD requests, 404/500, robots.txt.
"""
import threading
import unittest

from app.api import create_app
from app.audit import run_audit
from app.fetcher import Fetcher
from demo_site.server import make_server


class DemoSiteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = make_server(0)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}"
        cls.result = run_audit(cls.base + "/", Fetcher(allow_private=True, timeout=5), llm_client=None, delay=0)
        cls.metrics = {m["id"]: m for m in cls.result["metrics"]}

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    # -- crawl ---------------------------------------------------------------------
    def test_crawl_counts(self):
        crawl = self.result["crawl"]
        self.assertEqual(crawl["pages_audited"], 7)
        self.assertEqual(crawl["stopped_reason"], "completed")
        self.assertEqual(crawl["skipped_by_robots_txt"], [self.base + "/secret"])

    def test_redirected_team_page_not_double_counted(self):
        urls = [p["url"] for p in self.metrics["title_meta"]["details"]["pages"]]
        self.assertEqual(len(urls), len(set(urls)))
        self.assertNotIn(self.base + "/team", urls)

    # -- mandatory metric 1 ----------------------------------------------------------
    def test_title_meta_known_results(self):
        pages = {p["url"].replace(self.base, ""): p for p in self.metrics["title_meta"]["details"]["pages"]}
        self.assertEqual(pages["/"]["passes"], True)
        self.assertEqual(pages["/pricing"]["title_status"], "too_short")
        self.assertEqual(pages["/pricing"]["title_length"], 7)
        self.assertEqual(pages["/features"]["title_status"], "too_long")
        self.assertEqual(pages["/features"]["meta_description_status"], "missing")
        self.assertEqual(pages["/blog"]["meta_description_status"], "too_short")
        self.assertEqual(self.metrics["title_meta"]["details"]["pages_passing"], 4)
        self.assertEqual(self.metrics["title_meta"]["score"], 57)

    # -- mandatory metric 2 ----------------------------------------------------------
    def test_broken_links_known_results(self):
        found = {(b["broken_url"].replace(self.base, ""), b["status"], b["found_on"].replace(self.base, ""))
                 for b in self.metrics["broken_links"]["details"]["broken_links"]}
        self.assertEqual(found, {("/old-page", 404, "/"),            # 301 -> /gone -> 404
                                 ("/blog/missing-post", 404, "/blog"),
                                 ("/api-error", 500, "/contact")})
        self.assertEqual(self.metrics["broken_links"]["status"], "fail")

    def test_robots_blocked_link_is_not_requested_and_not_called_broken(self):
        details = self.metrics["broken_links"]["details"]
        self.assertEqual(details["not_checked"], {self.base + "/secret": "disallowed_by_robots_txt"})

    # -- chosen metrics ---------------------------------------------------------------
    def test_headings_known_results(self):
        pages = {p["url"].replace(self.base, ""): p for p in self.metrics["headings"]["details"]["pages"]}
        self.assertEqual(pages["/features"]["h1_count"], 2)
        self.assertEqual(pages["/about"]["status"], "fail")           # no H1
        self.assertEqual(pages["/pricing"]["status"], "warn")         # H2 -> H4
        self.assertEqual(pages["/"]["status"], "pass")

    def test_structured_data_known_results(self):
        data = self.metrics["structured_data"]["details"]
        self.assertEqual(data["pages_with_valid_json_ld"], 4)
        self.assertEqual(data["invalid_blocks"], 1)                   # the broken block on /blog
        self.assertTrue(data["home_page_has_core_type"])
        self.assertIn("SoftwareApplication", data["types_found"])

    def test_ai_crawler_access_known_results(self):
        states = {b["bot"]: b["state"] for b in self.metrics["ai_crawler_access"]["details"]["bots"]}
        self.assertEqual(states["GPTBot"], "blocked")
        self.assertEqual(states["ClaudeBot"], "partly_blocked")
        self.assertEqual(states["PerplexityBot"], "allowed")

    # -- score ------------------------------------------------------------------------------
    def test_overall_score_equals_weighted_average_of_metric_scores(self):
        scored = [m for m in self.result["metrics"] if m["score"] is not None]
        expected = sum(m["score"] * m["weight"] for m in scored) / sum(m["weight"] for m in scored)
        self.assertEqual(self.result["overall"]["score"], int(expected + 0.5))

    # -- full HTTP path through the Flask API ------------------------------------------------
    def test_api_end_to_end(self):
        client = create_app(llm_client=None, allow_private=True, crawl_delay=0).test_client()
        response = client.post("/api/audit", json={"url": self.base, "max_pages": 30, "use_llm": False})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["overall"]["score"], self.result["overall"]["score"])

    def test_api_refuses_local_address_when_private_hosts_not_allowed(self):
        client = create_app(llm_client=None, allow_private=False, crawl_delay=0).test_client()
        response = client.post("/api/audit", json={"url": self.base})
        self.assertEqual((response.status_code, response.get_json()["error"]["code"]), (422, "blocked_target"))

    def test_max_pages_limit_over_real_http(self):
        result = run_audit(self.base + "/", Fetcher(allow_private=True), llm_client=None, max_pages=2, delay=0)
        self.assertEqual(result["crawl"]["pages_fetched"], 2)
        self.assertEqual(result["crawl"]["stopped_reason"], "max_pages")


if __name__ == "__main__":
    unittest.main()
