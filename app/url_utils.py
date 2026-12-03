"""URL validation and normalisation.

Everything that decides "is this the same page / the same site / a usable URL"
lives in this one file so the rules are easy to read and test.
"""
import re
from urllib.parse import urljoin, urlsplit, urlunsplit

MAX_URL_LENGTH = 2048
ASSET_EXTENSIONS = {
    ".jpg", ".jpeg", ".png", ".gif", ".webp", ".svg", ".ico", ".avif", ".bmp",
    ".pdf", ".zip", ".gz", ".tar", ".rar", ".7z", ".exe", ".dmg", ".apk",
    ".mp3", ".mp4", ".mov", ".avi", ".webm", ".wav",
    ".css", ".js", ".json", ".xml", ".woff", ".woff2", ".ttf", ".eot",
    ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".csv",
}
_HOST_LABEL = re.compile(r"^[a-z0-9_]([a-z0-9_-]{0,61}[a-z0-9_])?$")
_OTHER_SCHEME = re.compile(r"^[a-z][a-z0-9+.\-]*:(?!\d)", re.IGNORECASE)


class InvalidURL(ValueError):
    """Raised when the user gives a URL we refuse to audit."""


def _valid_host(host: str) -> bool:
    if host == "localhost":
        return True
    if re.fullmatch(r"\d{1,3}(\.\d{1,3}){3}", host):          # IPv4 literal
        return all(0 <= int(p) <= 255 for p in host.split("."))
    if ":" in host:                                            # IPv6 literal
        return bool(re.fullmatch(r"[0-9a-f:.]+", host))
    labels = host.split(".")
    if len(labels) < 2 or len(host) > 253:
        return False
    return all(_HOST_LABEL.match(label) for label in labels)


def canonicalize(url: str) -> str:
    """Lower-case scheme/host, drop fragment and default port, '' path -> '/'."""
    parts = urlsplit(url)
    scheme = parts.scheme.lower()
    host = (parts.hostname or "").lower()
    try:
        host = host.encode("idna").decode("ascii")
    except UnicodeError as exc:
        raise InvalidURL("The website address contains an invalid domain name.") from exc
    if ":" in host:                                            # IPv6 needs brackets back
        host = f"[{host}]"
    port = parts.port
    netloc = host
    if port and not ((scheme == "http" and port == 80) or (scheme == "https" and port == 443)):
        netloc = f"{host}:{port}"
    path = parts.path or "/"
    return urlunsplit((scheme, netloc, path, parts.query, ""))


def normalize_user_url(raw) -> str:
    """Validate the URL typed by the user and return its canonical form."""
    if not isinstance(raw, str):
        raise InvalidURL("url must be a text value such as 'https://example.com'.")
    text = raw.strip()
    if not text:
        raise InvalidURL("url is empty. Enter a website address such as https://example.com.")
    if len(text) > MAX_URL_LENGTH:
        raise InvalidURL(f"url is too long (limit is {MAX_URL_LENGTH} characters).")
    if any(ch.isspace() for ch in text):
        raise InvalidURL("url must not contain spaces.")
    if "://" not in text:
        if _OTHER_SCHEME.match(text):                          # mailto:, javascript:, tel: ...
            raise InvalidURL("Only http and https website addresses can be audited.")
        text = "https://" + text                               # decision: bare domains are allowed
    try:
        parts = urlsplit(text)
        port = parts.port                                      # raises ValueError if bad
    except ValueError as exc:
        raise InvalidURL("The website address is not a valid URL.") from exc
    if parts.scheme.lower() not in {"http", "https"}:
        raise InvalidURL("Only http and https website addresses can be audited.")
    if not parts.hostname:
        raise InvalidURL("The website address has no domain name.")
    if parts.username or parts.password:
        raise InvalidURL("URLs containing a username or password are not accepted.")
    if port is not None and not (1 <= port <= 65535):
        raise InvalidURL("The port number must be between 1 and 65535.")
    host = parts.hostname.lower()
    try:
        ascii_host = host.encode("idna").decode("ascii")      # unicode names -> xn-- form
    except UnicodeError:                                      # empty or over-long label etc.
        raise InvalidURL(f"'{host}' does not look like a valid domain name.") from None
    if not _valid_host(ascii_host):
        raise InvalidURL(f"'{host}' does not look like a valid domain name.")
    return canonicalize(text)


def host_key(url: str) -> str:
    """Host used for the internal/external decision ('www.' is ignored)."""
    host = (urlsplit(url).hostname or "").lower()
    return host[4:] if host.startswith("www.") else host


def origin(url: str) -> str:
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}"


def is_internal(url: str, site_hosts) -> bool:
    return host_key(url) in site_hosts


def resolve_link(base_url: str, href):
    """Turn an <a href> value into a canonical absolute http(s) URL, or None to ignore it."""
    if not isinstance(href, str):
        return None
    href = href.strip()
    if not href or href.startswith("#"):
        return None
    try:
        absolute = urljoin(base_url, href)
        if urlsplit(absolute).scheme.lower() not in {"http", "https"}:
            return None                                        # mailto:, tel:, javascript:, data:
        if not urlsplit(absolute).hostname:
            return None
        return canonicalize(absolute)
    except (ValueError, InvalidURL):
        return None


def looks_like_asset(url: str) -> bool:
    """True for URLs that are clearly files (images, PDFs...) and not worth crawling as pages."""
    path = urlsplit(url).path.lower()
    dot = path.rfind(".")
    return dot != -1 and "/" not in path[dot:] and path[dot:] in ASSET_EXTENSIONS
