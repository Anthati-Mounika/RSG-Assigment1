"""Metric tests. Each builds a tiny fake website, crawls it, and checks the metric output."""
import unittest

from app import config
from app.crawler import Crawler
from app.metrics import ai_crawler_access, broken_links, evaluate_all, headings, structured_data, title_meta
from tests.helpers import FakeFetcher, Resp, html, link, small_site

LD = '<script type="application/ld+json">{"@type":"Organization"}</script>'


def crawl(site, max_pages=20):
    return Crawler(FakeFetcher(site), max_pages=max_pages, delay=0).crawl("https://example.com/")


def one_page(title="x" * 40, desc="d" * 80, body="<h1>H</h1>", head=""):
    return crawl({"https://example.com/": Resp(body=html(title, desc, body, head))})


class TitleMetaTests(unittest.TestCase):
    def check(self, title, desc):
        return title_meta.evaluate(one_page(title=title, desc=desc)).details["pages"][0]

    def test_title_length_boundaries_are_inclusive(self):
        cases = {29: "too_short", 30: "ok", 45: "ok", 60: "ok", 61: "too_long"}
        for length, expected in cases.items():
            with self.subTest(length=length):
                page = self.check("t" * length, "d" * 80)
                self.assertEqual(page["title_status"], expected)
                self.assertEqual(page["title_length"], length)

    def test_description_length_boundaries_are_inclusive(self):
        cases = {69: "too_short", 70: "ok", 100: "ok", 160: "ok", 161: "too_long"}
        for length, expected in cases.items():
            with self.subTest(length=length):
                self.assertEqual(self.check("t" * 40, "d" * length)["meta_description_status"], expected)

    def test_missing_title_and_description_reported(self):
        page = title_meta.evaluate(one_page(title=None, desc=False)).details["pages"][0]
        self.assertEqual(page["title_status"], "missing")
        self.assertEqual(page["meta_description_status"], "missing")
        self.assertFalse(page["passes"])
        self.assertEqual(page["title_length"], 0)

    def test_empty_title_tag_counts_as_empty(self):
        self.assertEqual(self.check("", "d" * 80)["title_status"], "empty")

    def test_whitespace_only_title_is_empty(self):
        self.assertEqual(self.check("   \n  ", "d" * 80)["title_status"], "empty")

    def test_all_pass_gives_score_100_and_pass(self):
        result = title_meta.evaluate(crawl(small_site()))
        self.assertEqual((result.status, result.score), ("pass", 100))

    def test_mixed_pages_score_is_share_of_passing_pages(self):
        site = small_site({"https://example.com/a": Resp(body=html("short"))})
        result = title_meta.evaluate(crawl(site))
        self.assertEqual(result.details["pages_passing"], 2)
        self.assertEqual(result.score, 67)
        self.assertEqual(result.status, "warn")

    def test_below_sixty_percent_is_fail(self):
        site = small_site({"https://example.com/a": Resp(body=html("s")), "https://example.com/b": Resp(body=html("s"))})
        self.assertEqual(title_meta.evaluate(crawl(site)).status, "fail")

    def test_duplicate_titles_are_listed(self):
        same = html("Exactly the same title for pages", body="<h1>x</h1>")
        site = small_site({"https://example.com/a": Resp(body=same), "https://example.com/b": Resp(body=same)})
        dups = title_meta.evaluate(crawl(site)).details["duplicate_titles"]
        self.assertEqual(len(dups), 1)
        self.assertEqual(len(dups[0]["pages"]), 2)

    def test_two_title_tags_flagged_as_issue(self):
        doc = "<title>" + "a" * 40 + "</title><title>second</title><meta name='description' content='" + "d" * 80 + "'>"
        result = title_meta.evaluate(crawl({"https://example.com/": Resp(body=doc)}))
        self.assertIn("more than one title tag", result.details["pages"][0]["issues"])

    def test_non_200_and_non_html_pages_are_not_audited(self):
        site = small_site({"https://example.com/a": Resp(404, "x"), "https://example.com/b": Resp(200, "{}", "application/json")})
        self.assertEqual(title_meta.evaluate(crawl(site)).details["pages_checked"], 1)


class BrokenLinksTests(unittest.TestCase):
    def site(self, **pages):
        base = {"https://example.com/": Resp(body=html(body="<h1>H</h1>" + link(*pages.keys())))}
        for path, resp in pages.items():
            base["https://example.com" + path] = resp
        return base

    def test_zero_broken_links_passes_with_100(self):
        result = broken_links.evaluate(crawl(small_site()))
        self.assertEqual((result.status, result.score), ("pass", 100))
        self.assertEqual(result.details["broken_links"], [])

    def test_404_and_500_are_reported_with_source_page(self):
        result = broken_links.evaluate(crawl(self.site(**{"/gone": Resp(404), "/boom": Resp(500), "/ok": Resp(body=html())})))
        found = {(b["broken_url"], b["status"], b["found_on"]) for b in result.details["broken_links"]}
        self.assertEqual(found, {("https://example.com/gone", 404, "https://example.com/"),
                                 ("https://example.com/boom", 500, "https://example.com/")})
        self.assertEqual(result.status, "fail")

    def test_any_broken_link_caps_score_at_80(self):
        site = self.site(**{"/gone": Resp(404)})
        for i in range(30):
            site[f"https://example.com/p{i}"] = Resp(body=html())
        site["https://example.com/"] = Resp(body=html(body="<h1>x</h1><a href='/gone'>g</a>" + link(*[f"/p{i}" for i in range(30)])))
        self.assertEqual(broken_links.evaluate(crawl(site, max_pages=40)).score, 80)

    def test_same_broken_target_on_two_pages_gives_two_entries(self):
        site = small_site({"https://example.com/": Resp(body=html(body="<h1>H</h1>" + link("/a", "/b", "/dead"))),
                           "https://example.com/a": Resp(body=html(body="<h1>A</h1>" + link("/dead"))),
                           "https://example.com/dead": Resp(404)})
        result = broken_links.evaluate(crawl(site))
        self.assertEqual(len(result.details["broken_links"]), 2)
        self.assertEqual(result.details["broken_targets"], 1)

    def test_redirect_to_working_page_is_not_broken(self):
        site = self.site(**{"/old": Resp(301, final="/new"), "/new": Resp(body=html())})
        self.assertEqual(broken_links.evaluate(crawl(site)).status, "pass")

    def test_redirect_to_missing_page_is_broken(self):
        site = self.site(**{"/old": Resp(301, final="/new"), "/new": Resp(404)})
        self.assertEqual(broken_links.evaluate(crawl(site)).status, "fail")

    def test_pdf_asset_checked_with_head_and_get_fallback_when_head_not_allowed(self):
        site = self.site(**{"/guide.pdf": Resp(200, "", "application/pdf", head_status=405)})
        fetcher = FakeFetcher(site)
        result = broken_links.evaluate(Crawler(fetcher, delay=0).crawl("https://example.com/"))
        self.assertEqual(result.status, "pass")
        self.assertIn(("GET", "https://example.com/guide.pdf"), fetcher.calls)

    def test_head_404_is_confirmed_with_get_before_calling_it_broken(self):
        site = self.site(**{"/file.pdf": Resp(200, "", "application/pdf", head_status=404)})
        self.assertEqual(broken_links.evaluate(crawl(site)).status, "pass")

    def test_unreachable_link_is_unverified_not_broken(self):
        site = self.site(**{"/slow": Resp(error="timeout")})
        result = broken_links.evaluate(crawl(site))
        self.assertEqual(result.details["broken_links"], [])
        self.assertEqual(result.details["unverified_links"][0]["reason"], "timeout")

    def test_external_broken_links_are_ignored(self):
        site = small_site({"https://example.com/": Resp(body=html(body="<h1>H</h1><a href='https://other.org/x'>x</a>" + link("/a")))})
        site["https://other.org/x"] = Resp(404)
        self.assertEqual(broken_links.evaluate(crawl(site)).status, "pass")

    def test_mailto_tel_and_anchor_links_ignored(self):
        body = "<h1>H</h1><a href='mailto:a@b.com'>m</a><a href='tel:123'>t</a><a href='#x'>a</a>"
        self.assertEqual(broken_links.evaluate(crawl({"https://example.com/": Resp(body=html(body=body))})).status, "pass")

    def test_page_with_no_links_passes(self):
        self.assertEqual(broken_links.evaluate(one_page()).score, 100)


class HeadingTests(unittest.TestCase):
    def page(self, body):
        return headings.evaluate(one_page(body=body)).details["pages"][0]

    def test_one_h1_clean_outline_passes(self):
        self.assertEqual(self.page("<h1>A</h1><h2>B</h2><h3>C</h3><h2>D</h2>")["status"], "pass")

    def test_no_h1_fails(self):
        self.assertEqual(self.page("<h2>B</h2>")["status"], "fail")

    def test_two_h1_fails(self):
        page = self.page("<h1>A</h1><h1>B</h1>")
        self.assertEqual((page["status"], page["h1_count"]), ("fail", 2))

    def test_empty_h1_fails(self):
        self.assertEqual(self.page("<h1>  </h1>")["status"], "fail")

    def test_skipped_level_is_warning_with_50_points(self):
        page = self.page("<h1>A</h1><h2>B</h2><h4>C</h4>")
        self.assertEqual((page["status"], page["points"]), ("warn", 50))

    def test_going_back_up_levels_is_not_a_skip(self):
        self.assertEqual(self.page("<h1>A</h1><h2>B</h2><h3>C</h3><h2>D</h2>")["skipped_levels"], 0)

    def test_page_without_any_headings_fails(self):
        self.assertEqual(self.page("<p>no headings</p>")["status"], "fail")

    def test_score_is_average_of_page_points(self):
        site = small_site({"https://example.com/a": Resp(body=html(body="<h2>no h1</h2>"))})
        result = headings.evaluate(crawl(site))
        self.assertEqual(result.score, 67)


class StructuredDataTests(unittest.TestCase):
    def test_all_pages_with_json_ld_passes(self):
        result = structured_data.evaluate(crawl(small_site()))
        self.assertEqual((result.status, result.score), ("pass", 100))
        self.assertEqual(result.details["types_found"], {"Organization": 3})

    def test_no_json_ld_fails(self):
        result = structured_data.evaluate(one_page())
        self.assertEqual((result.status, result.score), ("fail", 0))

    def test_invalid_block_downgrades_pass_to_warn(self):
        bad = '<script type="application/ld+json">{oops</script>'
        site = small_site({"https://example.com/a": Resp(body=html(head=LD + bad, body="<h1>A</h1>"))})
        result = structured_data.evaluate(crawl(site))
        self.assertEqual(result.status, "warn")
        self.assertEqual(result.details["invalid_blocks"], 1)

    def test_home_page_without_core_type_is_not_a_pass(self):
        faq = '<script type="application/ld+json">{"@type":"FAQPage"}</script>'
        site = small_site({"https://example.com/": Resp(body=html(body="<h1>H</h1>" + link("/a", "/b"), head=faq))})
        result = structured_data.evaluate(crawl(site))
        self.assertFalse(result.details["home_page_has_core_type"])
        self.assertEqual(result.status, "warn")

    def test_threshold_boundaries(self):
        pages = {"https://example.com/": Resp(body=html(body="<h1>H</h1>" + link(*[f"/p{i}" for i in range(4)]), head=LD))}
        for i in range(4):
            pages[f"https://example.com/p{i}"] = Resp(body=html(body="<h1>x</h1>", head=LD if i < 3 else ""))
        result = structured_data.evaluate(crawl(pages))        # 4 of 5 pages = 80%
        self.assertEqual((result.score, result.status), (80, "pass"))


class AiCrawlerAccessTests(unittest.TestCase):
    def run_with(self, robots, robots_resp=None):
        site = small_site(robots=robots)
        if robots_resp is not None:
            site["https://example.com/robots.txt"] = robots_resp
        return ai_crawler_access.evaluate(crawl(site))

    def states(self, result):
        return {b["bot"]: b["state"] for b in result.details["bots"]}

    def test_no_robots_txt_means_everything_allowed(self):
        result = self.run_with(None)
        self.assertEqual((result.status, result.score), ("pass", 100))

    def test_permissive_robots_passes(self):
        self.assertEqual(self.run_with("User-agent: *\nDisallow:\n").status, "pass")

    def test_specific_bot_blocked_is_warn(self):
        result = self.run_with("User-agent: GPTBot\nDisallow: /\n")
        self.assertEqual(self.states(result)["GPTBot"], "blocked")
        self.assertEqual(self.states(result)["PerplexityBot"], "allowed")
        self.assertEqual((result.status, result.score), ("warn", 83))

    def test_every_ai_bot_blocked_is_fail(self):
        # A "*" block would also stop our own crawler (it is refused, see test_crawler), so
        # block each AI bot by name and leave everyone else allowed.
        robots = "".join(f"User-agent: {name}\nDisallow: /\n\n" for name, _ in config.AI_BOTS)
        result = self.run_with(robots)
        self.assertEqual((result.status, result.score), ("fail", 0))

    def test_partial_path_block_is_partly_blocked(self):
        result = self.run_with("User-agent: ClaudeBot\nDisallow: /a\n")
        self.assertEqual(self.states(result)["ClaudeBot"], "partly_blocked")

    def test_bot_name_matching_is_case_insensitive(self):
        result = self.run_with("User-agent: gptbot\nDisallow: /\n")
        self.assertEqual(self.states(result)["GPTBot"], "blocked")

    def test_robots_4xx_means_allowed(self):
        self.assertEqual(self.run_with(None, Resp(403, "", "text/plain")).status, "pass")

    def test_robots_server_error_is_unknown_and_not_scored(self):
        result = self.run_with(None, Resp(503, "", "text/plain"))
        self.assertEqual((result.status, result.score), ("unknown", None))

    def test_robots_unreachable_is_unknown(self):
        self.assertEqual(self.run_with(None, Resp(error="timeout")).status, "unknown")

    def test_every_configured_bot_is_reported(self):
        names = [b["bot"] for b in self.run_with(None).details["bots"]]
        self.assertEqual(names, [n for n, _ in config.AI_BOTS])


class EvaluateAllTests(unittest.TestCase):
    def test_five_metrics_in_fixed_order_with_weights(self):
        results = evaluate_all(crawl(small_site()))
        self.assertEqual([r.id for r in results], ["title_meta", "broken_links", "headings", "structured_data", "ai_crawler_access"])
        self.assertEqual(sum(r.weight for r in results), 100)

    def test_every_metric_documents_why_how_and_good_bad(self):
        for r in evaluate_all(crawl(small_site())):
            with self.subTest(metric=r.id):
                self.assertTrue(r.why_it_matters and r.how_measured and r.good_vs_bad)


if __name__ == "__main__":
    unittest.main()
