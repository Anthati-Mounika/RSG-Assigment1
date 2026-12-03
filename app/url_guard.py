"""Protection against Server-Side Request Forgery (SSRF).

The app fetches whatever URL a user types. Without a guard someone could ask it to
"audit" http://169.254.169.254/ (cloud metadata) or http://localhost:5432/ and read
internal services. We resolve the host name and refuse private/loopback/link-local
addresses. Known limit: a hostile DNS server could answer differently between this
check and the real request (DNS rebinding); pinning the resolved IP would fix that.
"""
import ipaddress
import socket
from urllib.parse import urlsplit


class BlockedTarget(Exception):
    """The URL points at a private or otherwise non-public address."""


def _is_public(ip_text: str) -> bool:
    ip = ipaddress.ip_address(ip_text.split("%")[0])
    if getattr(ip, "ipv4_mapped", None):
        ip = ip.ipv4_mapped
    return not (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast
                or ip.is_reserved or ip.is_unspecified)


def resolve_host(host: str, port: int):
    """Separate function so tests can replace DNS."""
    return [info[4][0] for info in socket.getaddrinfo(host, port, proto=socket.IPPROTO_TCP)]


def assert_public(url: str) -> None:
    parts = urlsplit(url)
    host = parts.hostname or ""
    port = parts.port or (443 if parts.scheme == "https" else 80)
    if host == "localhost" or host.endswith(".localhost"):
        raise BlockedTarget("localhost addresses cannot be audited.")
    try:
        addresses = resolve_host(host, port)
    except socket.gaierror as exc:
        raise OSError(f"dns: could not resolve {host}") from exc
    if not addresses:
        raise OSError(f"dns: no address for {host}")
    for address in addresses:
        if not _is_public(address):
            raise BlockedTarget("Addresses on private or internal networks cannot be audited.")
