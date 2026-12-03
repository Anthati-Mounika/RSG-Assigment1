import unittest
from unittest import mock

from app import url_guard
from app.fetcher import Fetcher
from app.url_guard import BlockedTarget, assert_public


class UrlGuardTests(unittest.TestCase):
    def resolves_to(self, *addresses):
        return mock.patch.object(url_guard, "resolve_host", return_value=list(addresses))

    def test_public_address_is_allowed(self):
        with self.resolves_to("93.184.216.34"):
            assert_public("https://example.com/")

    def test_private_and_special_addresses_are_blocked(self):
        for address in ["127.0.0.1", "10.0.0.5", "192.168.1.1", "172.16.0.9", "169.254.169.254",
                        "0.0.0.0", "::1", "fe80::1", "fc00::1", "224.0.0.1", "::ffff:127.0.0.1"]:
            with self.subTest(address=address), self.resolves_to(address):
                with self.assertRaises(BlockedTarget):
                    assert_public("https://some-host.example/")

    def test_one_private_answer_among_public_ones_blocks(self):
        with self.resolves_to("93.184.216.34", "10.0.0.1"):
            with self.assertRaises(BlockedTarget):
                assert_public("https://mixed.example/")

    def test_localhost_names_are_blocked_without_dns(self):
        for url in ["http://localhost/", "http://app.localhost:3000/"]:
            with self.assertRaises(BlockedTarget):
                assert_public(url)

    def test_dns_failure_raises_oserror_not_blocked(self):
        import socket
        with mock.patch.object(url_guard, "resolve_host", side_effect=socket.gaierror("nope")):
            with self.assertRaises(OSError):
                assert_public("https://does-not-exist.example/")


class FetcherGuardTests(unittest.TestCase):
    def test_fetcher_refuses_private_target(self):
        result = Fetcher(allow_private=False).fetch("http://127.0.0.1:9/")
        self.assertEqual(result.error, "blocked")
        self.assertIsNone(result.status)

    def test_fetcher_reports_dns_failure(self):
        import socket
        with mock.patch.object(url_guard, "resolve_host", side_effect=socket.gaierror("nope")):
            result = Fetcher(allow_private=False).fetch("https://no-such-host.example/")
        self.assertEqual(result.error, "dns")

    def test_connection_refused_is_reported(self):
        result = Fetcher(allow_private=True, timeout=2).fetch("http://127.0.0.1:1/")
        self.assertEqual(result.error, "connection")


if __name__ == "__main__":
    unittest.main()
