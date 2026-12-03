import json
import unittest
from unittest import mock

from app import url_guard
from app.api import create_app
from tests.helpers import FakeFetcher, Resp, html, small_site


class ApiTestCase(unittest.TestCase):
    def make(self, site=None, **kw):
        kw.setdefault("llm_client", None)
        app = create_app(fetcher=FakeFetcher(site or small_site()), crawl_delay=0, **kw)
        return app.test_client()

    def post(self, client, payload, raw=False):
        if raw:
            return client.post("/api/audit", data=payload, content_type="application/json")
        return client.post("/api/audit", json=payload)

    def assertError(self, response, status, code):
        self.assertEqual(response.status_code, status, response.get_data(as_text=True))
        body = response.get_json()
        self.assertEqual(body["error"]["code"], code)
        self.assertTrue(body["error"]["message"])


class ValidRequestTests(ApiTestCase):
    def test_health(self):
        response = self.make().get("/api/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["status"], "ok")
        self.assertIn("llm", response.get_json())

    def test_valid_audit_returns_structured_json(self):
        data = self.post(self.make(), {"url": "https://example.com"}).get_json()
        self.assertEqual(set(data), {"url", "final_url", "audited_at", "tool_version", "crawl", "overall", "metrics", "action_plan"})
        self.assertEqual(data["url"], "https://example.com/")
        self.assertIsInstance(data["overall"]["score"], int)
        self.assertTrue(0 <= data["overall"]["score"] <= 100)

    def test_exactly_five_metrics_with_required_fields(self):
        data = self.post(self.make(), {"url": "https://example.com"}).get_json()
        self.assertEqual(len(data["metrics"]), 5)
        for m in data["metrics"]:
            for key in ("id", "name", "why_it_matters", "how_measured", "good_vs_bad", "status", "score", "weight", "summary", "details"):
                self.assertIn(key, m)
        self.assertEqual({m["id"] for m in data["metrics"]} >= {"title_meta", "broken_links"}, True)

    def test_mandatory_metric_reports_title_and_description_lengths(self):
        data = self.post(self.make(), {"url": "https://example.com"}).get_json()
        page = data["metrics"][0]["details"]["pages"][0]
        for key in ("title", "title_length", "meta_description", "meta_description_length", "passes"):
            self.assertIn(key, page)

    def test_broken_links_metric_reports_found_on_page(self):
        site = small_site({"https://example.com/": Resp(body=html(body="<h1>H</h1><a href='/nope'>n</a>"))})
        data = self.post(self.make(site), {"url": "https://example.com"}).get_json()
        entry = data["metrics"][1]["details"]["broken_links"][0]
        self.assertEqual(entry, {"broken_url": "https://example.com/nope", "status": 404, "found_on": "https://example.com/"})

    def test_bare_domain_is_accepted(self):
        self.assertEqual(self.post(self.make(), {"url": "example.com"}).status_code, 200)

    def test_max_pages_is_honoured(self):
        data = self.post(self.make(), {"url": "https://example.com", "max_pages": 1}).get_json()
        self.assertEqual(data["crawl"]["pages_fetched"], 1)

    def test_use_llm_false_uses_rules(self):
        data = self.post(self.make(), {"url": "https://example.com", "use_llm": False}).get_json()
        self.assertEqual(data["action_plan"]["source"], "rules")

    def test_response_is_valid_json_with_no_nan(self):
        text = self.post(self.make(), {"url": "https://example.com"}).get_data(as_text=True)
        json.loads(text, parse_constant=lambda c: self.fail(f"non-standard JSON constant {c}"))

    def test_home_page_is_served(self):
        response = self.make().get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Run audit", response.data)
        response.close()


class InvalidRequestTests(ApiTestCase):
    def test_missing_url(self):
        self.assertError(self.post(self.make(), {}), 400, "missing_url")
        self.assertError(self.post(self.make(), {"url": ""}), 400, "missing_url")
        self.assertError(self.post(self.make(), {"url": None}), 400, "missing_url")

    def test_malformed_json(self):
        self.assertError(self.post(self.make(), "{not json", raw=True), 400, "invalid_json")

    def test_empty_body(self):
        self.assertError(self.post(self.make(), "", raw=True), 400, "invalid_json")

    def test_json_that_is_not_an_object(self):
        for body in ['["https://example.com"]', '"https://example.com"', "42", "null"]:
            with self.subTest(body=body):
                self.assertError(self.post(self.make(), body, raw=True), 400, "invalid_json")

    def test_invalid_urls_are_422(self):
        for url in ["ftp://example.com", "javascript:alert(1)", "http://", "not a url", 12345, "http://user:pw@example.com",
                    "https://a..com", "file:///etc/passwd", ["x"], {"a": 1}]:
            with self.subTest(url=url):
                self.assertError(self.post(self.make(), {"url": url}), 422, "invalid_url")

    def test_invalid_max_pages(self):
        for value in [0, -1, 51, 1000, "10", 2.5, None, True, [5]]:
            with self.subTest(value=value):
                self.assertError(self.post(self.make(), {"url": "https://example.com", "max_pages": value}), 422, "invalid_max_pages")

    def test_invalid_use_llm(self):
        self.assertError(self.post(self.make(), {"url": "https://example.com", "use_llm": "yes"}), 422, "invalid_use_llm")

    def test_unknown_route_is_json_404(self):
        self.assertError(self.make().get("/nope"), 404, "not_found")

    def test_get_on_audit_is_json_405(self):
        self.assertError(self.make().get("/api/audit"), 405, "method_not_allowed")

    def test_oversized_body_is_413(self):
        response = self.post(self.make(), json.dumps({"url": "https://example.com/", "pad": "x" * 20000}), raw=True)
        self.assertError(response, 413, "payload_too_large")

    def test_error_responses_never_contain_a_stack_trace(self):
        text = self.post(self.make(), {"url": 5}).get_data(as_text=True)
        self.assertNotIn("Traceback", text)


class UpstreamFailureTests(ApiTestCase):
    def test_start_page_404_is_502_with_upstream_status(self):
        response = self.post(self.make({"https://example.com/": Resp(404)}), {"url": "https://example.com"})
        self.assertError(response, 502, "start_url_failed")
        self.assertEqual(response.get_json()["error"]["upstream_status"], 404)

    def test_unreachable_site_is_502(self):
        response = self.post(self.make({"https://example.com/": Resp(error="dns")}), {"url": "https://example.com"})
        self.assertError(response, 502, "site_unreachable")

    def test_non_html_is_422(self):
        site = {"https://example.com/": Resp(200, "{}", "application/json")}
        self.assertError(self.post(self.make(site), {"url": "https://example.com"}), 422, "not_html")

    def test_site_blocking_our_bot_is_422(self):
        site = small_site(robots="User-agent: *\nDisallow: /\n")
        self.assertError(self.post(self.make(site), {"url": "https://example.com"}), 422, "blocked_by_robots")

    def test_private_address_is_refused_by_the_real_fetcher(self):
        app = create_app(llm_client=None, allow_private=False, crawl_delay=0)
        with mock.patch.object(url_guard, "resolve_host", return_value=["127.0.0.1"]):
            response = app.test_client().post("/api/audit", json={"url": "http://sneaky.example/"})
        self.assertError(response, 422, "blocked_target")

    def test_unexpected_exception_becomes_clean_500(self):
        app = create_app(fetcher=FakeFetcher(small_site()), llm_client=None, crawl_delay=0)
        with mock.patch("app.api.run_audit", side_effect=RuntimeError("secret internals")), \
                self.assertLogs(app.logger, level="ERROR"):          # the error IS logged server-side
            response = app.test_client().post("/api/audit", json={"url": "https://example.com"})
        self.assertError(response, 500, "internal_error")
        self.assertNotIn("secret internals", response.get_data(as_text=True))

    def test_too_many_concurrent_audits_get_429(self):
        app = create_app(fetcher=FakeFetcher(small_site()), llm_client=None, crawl_delay=0)
        client = app.test_client()
        import app.api as api_module
        from app import config
        with mock.patch.object(config, "MAX_CONCURRENT_AUDITS", 0):
            busy_app = api_module.create_app(fetcher=FakeFetcher(small_site()), llm_client=None, crawl_delay=0)
            self.assertError(busy_app.test_client().post("/api/audit", json={"url": "https://example.com"}), 429, "busy")
        self.assertEqual(client.post("/api/audit", json={"url": "https://example.com"}).status_code, 200)

    def test_slot_is_released_after_a_failed_audit(self):
        client = self.make({"https://example.com/": Resp(404)})
        for _ in range(5):                                   # more failures than there are slots
            self.assertEqual(self.post(client, {"url": "https://example.com"}).status_code, 502)


if __name__ == "__main__":
    unittest.main()
