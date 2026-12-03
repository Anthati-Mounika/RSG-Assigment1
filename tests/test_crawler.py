import time
import unittest

from app.crawler import Crawler, StartUrlError, load_robots
from tests.helpers import FakeFetcher, Resp, html, link, small_site


def run(site, **kw):
    kw.setdefault("delay", 0)
    fetcher = FakeFetcher(site)
    return Crawler(fetcher, **kw).crawl("https://example.com/"), fetcher


def urls(result):
    return [p.url for p in result.pages]


class CrawlBehaviourTests(unittest.TestCase):
    def test_follows_internal_links_breadth_first(self):
        result, _ = run(small_site())
        self.assertEqual(urls(result), ["https://example.com/", "https://example.com/a", "https://example.com/b"])
        self.assertEqual(result.stopped_reason, "completed")

    def test_max_pages_limit_is_respected(self):
        site = small_site()
        result, _ = run(site, max_pages=2)
        self.assertEqual(len(result.pages), 2)
        self.assertEqual(result.stopped_reason, "max_pages")

    def test_max_pages_one_only_fetches_start_page_but_still_checks_links(self):
        result, fetcher = run(small_site(), max_pages=1)
        self.assertEqual(len(result.pages), 1)
        self.assertEqual(len(result.link_status), 3)            # start page + /a + /b statuses via HEAD
        self.assertIn(("HEAD", "https://example.com/a"), fetcher.calls)

    def test_pages_are_never_fetched_twice_even_with_cycles(self):
        site = small_site({"https://example.com/a": Resp(body=html(body="<h1>A</h1>" + link("/", "/b", "/a"))),
                           "https://example.com/b": Resp(body=html(body="<h1>B</h1>" + link("/", "/a")))})
        _, fetcher = run(site)
        page_gets = [u for m, u in fetcher.calls if m == "GET" and not u.endswith("robots.txt")]
        self.assertEqual(len(page_gets), len(set(page_gets)))

    def test_external_links_are_not_crawled(self):
        site = small_site({"https://example.com/": Resp(body=html(body="<h1>H</h1><a href='https://other.org/'>o</a>" + link("/a")))})
        site["https://other.org/"] = Resp(body=html())
        _, fetcher = run(site)
        self.assertNotIn("https://other.org/", [u for _, u in fetcher.calls])

    def test_fragments_and_trailing_variants_do_not_duplicate_pages(self):
        site = small_site({"https://example.com/": Resp(body=html(body="<h1>H</h1>" + link("/a", "/a#top", "/a#bottom", "https://EXAMPLE.com/a")))})
        result, _ = run(site)
        self.assertEqual(urls(result).count("https://example.com/a"), 1)

    def test_www_links_are_internal(self):
        site = small_site({"https://example.com/": Resp(body=html(body="<h1>H</h1><a href='https://www.example.com/a'>w</a>")),
                           "https://www.example.com/a": Resp(body=html("A page under www with ok length"))})
        result, _ = run(site)
        self.assertIn("https://www.example.com/a", urls(result))

    def test_asset_links_are_checked_but_not_crawled(self):
        site = small_site({"https://example.com/": Resp(body=html(body="<h1>H</h1><a href='/logo.png'>i</a>")),
                           "https://example.com/logo.png": Resp(200, "PNG", "image/png")})
        result, fetcher = run(site)
        self.assertNotIn(("GET", "https://example.com/logo.png"), fetcher.calls)
        self.assertEqual(result.link_status["https://example.com/logo.png"].status, 200)

    def test_non_html_page_is_recorded_but_not_parsed(self):
        site = small_site({"https://example.com/": Resp(body=html(body="<h1>H</h1>" + link("/data"))),
                           "https://example.com/data": Resp(200, '{"a":1}', "application/json")})
        result, _ = run(site)
        data_page = [p for p in result.pages if p.url.endswith("/data")][0]
        self.assertIsNone(data_page.parsed)

    def test_redirect_duplicate_is_stored_once(self):
        site = small_site({"https://example.com/": Resp(body=html(body="<h1>H</h1>" + link("/a", "/alias"))),
                           "https://example.com/alias": Resp(301, final="/a")})
        result, _ = run(site)
        self.assertEqual(urls(result).count("https://example.com/a"), 1)

    def test_start_url_redirect_to_www_keeps_both_hosts_internal(self):
        site = {"https://example.com/": Resp(301, final="https://www.example.com/"),
                "https://www.example.com/": Resp(body=html(body="<h1>H</h1>" + link("/a"))),
                "https://www.example.com/a": Resp(body=html("A page under www with ok length"))}
        result = Crawler(FakeFetcher(site), delay=0).crawl("https://example.com/")
        self.assertEqual(result.final_start_url, "https://www.example.com/")
        self.assertIn("https://www.example.com/a", urls(result))

    def test_time_budget_stops_crawl(self):
        result, _ = run(small_site(), time_budget=-1)
        self.assertEqual(result.stopped_reason, "time_limit")
        self.assertEqual(len(result.pages), 1)

    def test_link_check_limit_marks_rest_as_unchecked(self):
        paths = [f"/p{i}" for i in range(10)]
        site = {"https://example.com/": Resp(body=html(body="<h1>H</h1>" + link(*paths)))}
        for p in paths:
            site["https://example.com" + p] = Resp(body=html())
        result, _ = run(site, max_pages=1, link_check_limit=4)
        self.assertEqual(sum(1 for r in result.unchecked.values() if r == "link_check_limit_reached"), 6)

    def test_page_that_errors_midway_does_not_stop_the_crawl(self):
        site = small_site({"https://example.com/a": Resp(error="timeout")})
        result, _ = run(site)
        self.assertEqual(len(result.pages), 3)
        self.assertEqual([p.error for p in result.pages if p.error], ["timeout"])


class RobotsRespectTests(unittest.TestCase):
    def test_disallowed_pages_are_never_fetched(self):
        site = small_site(robots="User-agent: *\nDisallow: /b\n")
        result, fetcher = run(site)
        self.assertNotIn("https://example.com/b", [u for _, u in fetcher.calls])
        self.assertEqual(result.skipped_by_robots, ["https://example.com/b"])
        self.assertEqual(result.unchecked, {"https://example.com/b": "disallowed_by_robots_txt"})

    def test_robots_rule_for_our_agent_applies(self):
        site = small_site(robots="User-agent: SEOAuditBot\nDisallow: /a\n")
        result, _ = run(site)
        self.assertEqual(result.skipped_by_robots, ["https://example.com/a"])

    def test_start_page_blocked_by_robots_is_refused(self):
        with self.assertRaises(StartUrlError) as ctx:
            run(small_site(robots="User-agent: *\nDisallow: /\n"))
        self.assertEqual(ctx.exception.code, "blocked_by_robots")

    def test_robots_4xx_means_no_restrictions(self):
        info = load_robots(FakeFetcher({"https://example.com/robots.txt": Resp(404, "", "text/plain")}), "https://example.com")
        self.assertTrue(info.available)
        self.assertTrue(info.allows("SEOAuditBot", "https://example.com/anything"))

    def test_robots_5xx_is_unavailable(self):
        info = load_robots(FakeFetcher({"https://example.com/robots.txt": Resp(500, "", "text/plain")}), "https://example.com")
        self.assertFalse(info.available)

    def test_broken_robots_file_does_not_crash(self):
        site = small_site(robots="\x00garbage ::: not a robots file\nDisallow\n")
        result, _ = run(site)
        self.assertEqual(len(result.pages), 3)


class StartUrlErrorTests(unittest.TestCase):
    def start(self, resp):
        with self.assertRaises(StartUrlError) as ctx:
            run({"https://example.com/": resp})
        return ctx.exception

    def test_404_start_page(self):
        err = self.start(Resp(404))
        self.assertEqual((err.code, err.upstream_status), ("start_url_failed", 404))

    def test_500_start_page(self):
        self.assertEqual(self.start(Resp(500)).upstream_status, 500)

    def test_unreachable_start_page(self):
        for code in ["timeout", "dns", "connection", "ssl", "too_many_redirects"]:
            with self.subTest(code=code):
                self.assertEqual(self.start(Resp(error=code)).code, "site_unreachable")

    def test_blocked_target_is_reported_separately(self):
        self.assertEqual(self.start(Resp(error="blocked")).code, "blocked_target")

    def test_non_html_start_page(self):
        self.assertEqual(self.start(Resp(200, "{}", "application/json")).code, "not_html")

    def test_html_content_type_with_charset_is_accepted(self):
        result, _ = run({"https://example.com/": Resp(body=html(), ctype="text/html; charset=ISO-8859-1")})
        self.assertEqual(len(result.pages), 1)


if __name__ == "__main__":
    unittest.main()
