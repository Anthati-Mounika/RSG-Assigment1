import unittest

from app.url_utils import (InvalidURL, canonicalize, host_key, is_internal, looks_like_asset,
                           normalize_user_url, resolve_link)


class NormalizeUserUrlTests(unittest.TestCase):
    def test_valid_https_url_is_kept(self):
        self.assertEqual(normalize_user_url("https://example.com/pricing"), "https://example.com/pricing")

    def test_bare_domain_gets_https_and_root_path(self):
        self.assertEqual(normalize_user_url("example.com"), "https://example.com/")

    def test_scheme_and_host_are_lowercased_fragment_dropped(self):
        self.assertEqual(normalize_user_url("HTTPS://Example.COM/Path#section"), "https://example.com/Path")

    def test_default_port_removed_custom_port_kept(self):
        self.assertEqual(normalize_user_url("https://example.com:443/"), "https://example.com/")
        self.assertEqual(normalize_user_url("http://example.com:8080/x"), "http://example.com:8080/x")

    def test_surrounding_whitespace_is_trimmed(self):
        self.assertEqual(normalize_user_url("  https://example.com  "), "https://example.com/")

    def test_query_string_is_kept(self):
        self.assertEqual(normalize_user_url("https://example.com/?a=1"), "https://example.com/?a=1")

    def test_unicode_domain_is_punycoded(self):
        self.assertEqual(normalize_user_url("https://bücher.de/"), "https://xn--bcher-kva.de/")

    def test_invalid_inputs_are_rejected(self):
        bad = ["", "   ", None, 123, ["https://a.com"], "ftp://example.com", "javascript:alert(1)",
               "mailto:a@b.com", "file:///etc/passwd", "https://", "http://user:pw@example.com",
               "https://exa mple.com", "https://example.com:99999", "https://example.com:abc",
               "not a url", "https://localhost-without-dot-or-tld", "https://-bad-.com", "https://a..com",
               "https://" + "a" * 70 + ".com", "https://example.com/" + "a" * 2100]
        for value in bad:
            with self.subTest(value=str(value)[:40]):
                with self.assertRaises(InvalidURL):
                    normalize_user_url(value)

    def test_localhost_and_ips_are_syntactically_valid(self):
        # They are blocked later by the SSRF guard, not by URL syntax.
        self.assertEqual(normalize_user_url("http://localhost:8000"), "http://localhost:8000/")
        self.assertEqual(normalize_user_url("http://127.0.0.1:8000"), "http://127.0.0.1:8000/")
        self.assertEqual(normalize_user_url("http://[::1]:8000/"), "http://[::1]:8000/")

    def test_invalid_ipv4_octet_rejected(self):
        with self.assertRaises(InvalidURL):
            normalize_user_url("http://999.1.1.1/")


class LinkHelpersTests(unittest.TestCase):
    BASE = "https://example.com/blog/post"

    def test_relative_and_root_relative_links(self):
        self.assertEqual(resolve_link(self.BASE, "other"), "https://example.com/blog/other")
        self.assertEqual(resolve_link(self.BASE, "/pricing"), "https://example.com/pricing")
        self.assertEqual(resolve_link(self.BASE, "../x"), "https://example.com/x")

    def test_protocol_relative_link(self):
        self.assertEqual(resolve_link(self.BASE, "//cdn.example.com/a"), "https://cdn.example.com/a")

    def test_fragment_is_removed_from_target(self):
        self.assertEqual(resolve_link(self.BASE, "/pricing#plans"), "https://example.com/pricing")

    def test_ignored_links(self):
        for href in ["", "   ", "#", "#top", "mailto:a@b.com", "tel:+1555", "javascript:void(0)",
                     "data:text/html,hi", None, 5]:
            with self.subTest(href=href):
                self.assertIsNone(resolve_link(self.BASE, href))

    def test_www_and_http_variants_are_same_site(self):
        hosts = {host_key("https://example.com/")}
        self.assertTrue(is_internal("http://www.example.com/x", hosts))
        self.assertTrue(is_internal("https://EXAMPLE.com/y", hosts))

    def test_subdomain_and_other_domain_are_external(self):
        hosts = {host_key("https://example.com/")}
        self.assertFalse(is_internal("https://blog.example.com/", hosts))
        self.assertFalse(is_internal("https://example.org/", hosts))
        self.assertFalse(is_internal("https://notexample.com/", hosts))

    def test_asset_detection(self):
        for url in ["https://a.com/logo.png", "https://a.com/f.PDF", "https://a.com/x/app.js"]:
            self.assertTrue(looks_like_asset(url), url)
        for url in ["https://a.com/", "https://a.com/pricing", "https://a.com/v1.2/page", "https://a.com/a.b/c"]:
            self.assertFalse(looks_like_asset(url), url)

    def test_canonicalize_empty_path(self):
        self.assertEqual(canonicalize("https://example.com"), "https://example.com/")


if __name__ == "__main__":
    unittest.main()
