"""HTTP fetching with the safety rules in one place.

* manual redirect following, so every hop is re-checked by the SSRF guard
* hard timeout, redirect limit and body-size limit
* never raises for normal network trouble: returns a FetchResult with `error` set
"""
import threading
import time
from dataclasses import dataclass, field
from urllib.parse import urljoin

import requests

from . import config
from .url_guard import BlockedTarget, assert_public
from .url_utils import canonicalize

TEXT_TYPES = ("text/html", "application/xhtml+xml", "text/plain")


@dataclass
class FetchResult:
    url: str                              # what we asked for
    final_url: str                        # where redirects ended
    status: int | None = None             # None when no HTTP answer was received
    content_type: str = ""
    text: str = ""
    error: str | None = None              # timeout | dns | connection | ssl | blocked | too_many_redirects | request_error
    redirects: list = field(default_factory=list)
    elapsed: float = 0.0

    @property
    def is_html(self) -> bool:
        return self.content_type.split(";")[0].strip().lower() in ("text/html", "application/xhtml+xml")


class Fetcher:
    def __init__(self, allow_private: bool = False, timeout: float = config.REQUEST_TIMEOUT):
        self.allow_private = allow_private
        self.timeout = timeout
        self._local = threading.local()

    def _session(self) -> requests.Session:
        if not hasattr(self._local, "session"):
            session = requests.Session()
            session.headers.update({
                "User-Agent": config.USER_AGENT,
                "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.5",
            })
            self._local.session = session
        return self._local.session

    def fetch(self, url: str, method: str = "GET", want_body: bool = True) -> FetchResult:
        started = time.monotonic()
        result = FetchResult(url=url, final_url=url)
        current = url
        try:
            for _ in range(config.MAX_REDIRECTS + 1):
                if not self.allow_private:
                    assert_public(current)
                response = self._session().request(
                    method, current, timeout=self.timeout, allow_redirects=False, stream=True)
                try:
                    if response.status_code in (301, 302, 303, 307, 308) and response.headers.get("Location"):
                        current = canonicalize(urljoin(current, response.headers["Location"]))
                        result.redirects.append(current)
                        continue
                    result.final_url = current
                    result.status = response.status_code
                    result.content_type = response.headers.get("Content-Type", "")
                    if method == "GET" and want_body and \
                            result.content_type.split(";")[0].strip().lower() in TEXT_TYPES:
                        raw = response.raw.read(config.MAX_BODY_BYTES, decode_content=True)
                        encoding = response.encoding or "utf-8"
                        result.text = raw.decode(encoding, errors="replace")
                    return self._finish(result, started)
                finally:
                    response.close()
            result.error = "too_many_redirects"
            result.final_url = current
        except BlockedTarget:
            result.error = "blocked"
        except requests.exceptions.Timeout:
            result.error = "timeout"
        except requests.exceptions.SSLError:
            result.error = "ssl"
        except requests.exceptions.ConnectionError as exc:
            message = str(exc).lower()
            result.error = "dns" if ("name or service not known" in message or "getaddrinfo" in message
                                     or "nodename nor servname" in message or "name resolution" in message) \
                else "connection"
        except OSError as exc:                                  # from assert_public DNS failure
            result.error = "dns" if str(exc).startswith("dns:") else "connection"
        except requests.exceptions.RequestException:
            result.error = "request_error"
        return self._finish(result, started)

    @staticmethod
    def _finish(result: FetchResult, started: float) -> FetchResult:
        result.elapsed = round(time.monotonic() - started, 3)
        return result
