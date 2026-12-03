"""Shared test helpers: an in-memory fake website, so tests need no internet."""
from app.fetcher import FetchResult
from app.url_utils import canonicalize


def html(title="A good page title that is long enough ok", desc=None, body="<h1>Main heading</h1>", head=""):
    desc = "d" * 80 if desc is None else desc
    parts = ["<!doctype html><html><head><meta charset='utf-8'>"]
    if title is not None:
        parts.append(f"<title>{title}</title>")
    if desc is not False:
        parts.append(f"<meta name='description' content='{desc}'>")
    parts.append(f"{head}</head><body>{body}</body></html>")
    return "".join(parts)


class Resp:
    def __init__(self, status=200, body="", ctype="text/html; charset=utf-8", final=None,
                 error=None, head_status=None):
        self.status, self.body, self.ctype = status, body, ctype
        self.final, self.error, self.head_status = final, error, head_status


class FakeFetcher:
    """Same interface as app.fetcher.Fetcher.fetch, backed by a dict {url: Resp}."""

    def __init__(self, site):
        self.site = {canonicalize(k): v for k, v in site.items()}
        self.calls = []

    def fetch(self, url, method="GET", want_body=True):
        self.calls.append((method, url))
        resp = self.site.get(url)
        if resp is None:
            resp = Resp(404, "<h1>nf</h1>") if not url.endswith("/robots.txt") else Resp(404, "", "text/plain")
        if resp.error:
            return FetchResult(url=url, final_url=url, status=None, error=resp.error)
        status = resp.status
        if method == "HEAD" and resp.head_status is not None:
            status = resp.head_status
        final = canonicalize(resp.final) if resp.final else url
        if resp.final and final in self.site and method == "GET":
            target = self.site[final]
            return FetchResult(url=url, final_url=final, status=target.status, content_type=target.ctype,
                               text=target.body if want_body else "", redirects=[final])
        return FetchResult(url=url, final_url=final, status=status, content_type=resp.ctype,
                           text=resp.body if (method == "GET" and want_body) else "")


def link(*paths):
    return "".join(f"<a href='{p}'>x</a>" for p in paths)


def small_site(extra=None, robots=None):
    """A healthy 3-page site; tests tweak it with `extra`."""
    ld = ('<script type="application/ld+json">{"@type":"Organization","name":"A"}</script>')
    site = {
        "https://example.com/": Resp(body=html(body="<h1>Home</h1>" + link("/a", "/b"), head=ld)),
        "https://example.com/a": Resp(body=html("Page A: a perfectly sized title here", body="<h1>A</h1>", head=ld)),
        "https://example.com/b": Resp(body=html("Page B: another perfectly sized title", body="<h1>B</h1>", head=ld)),
    }
    if robots is not None:
        site["https://example.com/robots.txt"] = Resp(200, robots, "text/plain")
    site.update(extra or {})
    return site
