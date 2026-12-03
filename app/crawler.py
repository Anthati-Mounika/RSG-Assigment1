"""Breadth-first crawler for ONE website.

Rules (all recorded in DECISIONS.md):
* internal = same host, ignoring a leading "www." and the http/https difference
* obeys robots.txt for our own user agent; never fetches what it is told not to
* stops at max_pages HTML pages or at the time budget, whichever comes first
* every internal link target gets a status, either from the crawl itself or from a
  cheap HEAD request (with a GET fallback because many servers mishandle HEAD)
"""
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from urllib.robotparser import RobotFileParser

from . import config
from .parser import ParsedPage, parse_html
from .url_utils import host_key, is_internal, looks_like_asset, origin, resolve_link


class StartUrlError(Exception):
    """The page the user asked about cannot be audited at all."""

    def __init__(self, code: str, message: str, upstream_status: int | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.upstream_status = upstream_status


@dataclass
class RobotsInfo:
    origin: str
    status: int | None                    # HTTP status of /robots.txt, None if unreachable
    text: str = ""
    parser: RobotFileParser | None = None

    @property
    def available(self) -> bool:
        """False only when we could not learn anything reliable (network error or 5xx)."""
        return self.status is not None and self.status < 500

    def allows(self, agent: str, url: str) -> bool:
        if self.parser is None:
            return True
        return self.parser.can_fetch(agent, url)


@dataclass
class CrawledPage:
    url: str
    status: int | None
    content_type: str = ""
    parsed: ParsedPage | None = None
    error: str | None = None


@dataclass
class LinkStatus:
    status: int | None
    error: str | None = None
    method: str = "crawl"                 # crawl | HEAD | GET


@dataclass
class CrawlResult:
    start_url: str
    final_start_url: str
    pages: list = field(default_factory=list)                 # list[CrawledPage]
    links: list = field(default_factory=list)                 # unique (source, target) internal links
    link_status: dict = field(default_factory=dict)           # target -> LinkStatus
    unchecked: dict = field(default_factory=dict)             # target -> reason
    robots: RobotsInfo | None = None
    skipped_by_robots: list = field(default_factory=list)
    stopped_reason: str = "completed"
    duration: float = 0.0

    @property
    def html_pages(self):
        """Pages that answered 200 with HTML we could parse (the pages we audit)."""
        return [p for p in self.pages if p.status == 200 and p.parsed is not None]


def load_robots(fetcher, site_origin: str) -> RobotsInfo:
    result = fetcher.fetch(site_origin + "/robots.txt")
    if result.status == 200:
        parser = RobotFileParser()
        parser.parse(result.text.splitlines())
        return RobotsInfo(site_origin, 200, result.text, parser)
    # RFC 9309: 4xx means "no restrictions"; 5xx / network errors mean "unknown".
    return RobotsInfo(site_origin, result.status, "", None)


class Crawler:
    def __init__(self, fetcher, max_pages=config.DEFAULT_MAX_PAGES,
                 time_budget=config.AUDIT_TIME_BUDGET, delay=config.CRAWL_DELAY,
                 link_check_limit=config.LINK_CHECK_LIMIT, workers=config.LINK_CHECK_WORKERS):
        self.fetcher = fetcher
        self.max_pages = max_pages
        self.time_budget = time_budget
        self.delay = delay
        self.link_check_limit = link_check_limit
        self.workers = workers

    # -- public ---------------------------------------------------------------------
    def crawl(self, start_url: str) -> CrawlResult:
        started = time.monotonic()
        deadline = started + self.time_budget

        robots = load_robots(self.fetcher, origin(start_url))
        if not robots.allows(config.ROBOTS_AGENT, start_url):
            raise StartUrlError("blocked_by_robots",
                                "This site's robots.txt does not allow our crawler to read that page.")

        first = self.fetcher.fetch(start_url)
        if first.error == "blocked":
            raise StartUrlError("blocked_target", _describe_error("blocked"))
        if first.error:
            raise StartUrlError("site_unreachable", _describe_error(first.error))
        if first.status is not None and first.status >= 400:
            raise StartUrlError("start_url_failed",
                                f"The website answered HTTP {first.status} for the address you gave.",
                                upstream_status=first.status)
        if not first.is_html:
            raise StartUrlError("not_html",
                                "The address does not return a web page (content type: "
                                f"{first.content_type or 'unknown'}).")

        final_start = first.final_url
        if origin(final_start) != origin(start_url):
            robots = load_robots(self.fetcher, origin(final_start))
            if not robots.allows(config.ROBOTS_AGENT, final_start):
                raise StartUrlError("blocked_by_robots",
                                    "This site's robots.txt does not allow our crawler to read that page.")

        site_hosts = {host_key(start_url), host_key(final_start)}
        result = CrawlResult(start_url=start_url, final_start_url=final_start, robots=robots)
        seen = {start_url, final_start}
        crawled_urls = set()                   # final URLs already stored (redirects can land twice)
        link_pairs = set()
        queue = deque()

        def process(fetched, requested_url):
            page = CrawledPage(url=fetched.final_url, status=fetched.status,
                               content_type=fetched.content_type, error=fetched.error)
            already_stored = fetched.final_url in crawled_urls
            crawled_urls.add(fetched.final_url)
            result.link_status[requested_url] = LinkStatus(fetched.status, fetched.error)
            if fetched.final_url != requested_url:
                result.link_status[fetched.final_url] = LinkStatus(fetched.status, fetched.error)
            if already_stored:                 # e.g. /team -> /about, and /about was crawled already
                return
            if fetched.status == 200 and fetched.is_html:
                page.parsed = parse_html(fetched.text, fetched.final_url)
                for href in page.parsed.hrefs:
                    target = resolve_link(page.parsed.base_url, href)
                    if target is None or not is_internal(target, site_hosts):
                        continue
                    link_pairs.add((fetched.final_url, target))
                    if target in seen or looks_like_asset(target):
                        continue
                    if not robots.allows(config.ROBOTS_AGENT, target):
                        if target not in result.skipped_by_robots:
                            result.skipped_by_robots.append(target)
                        seen.add(target)
                        continue
                    seen.add(target)
                    queue.append(target)
            result.pages.append(page)

        process(first, start_url)
        while queue:
            if len(result.pages) >= self.max_pages:
                result.stopped_reason = "max_pages"
                break
            if time.monotonic() > deadline:
                result.stopped_reason = "time_limit"
                break
            url = queue.popleft()
            if self.delay:
                time.sleep(self.delay)
            fetched = self.fetcher.fetch(url)
            process(fetched, url)
            seen.add(fetched.final_url)

        result.links = sorted(link_pairs)
        self._check_remaining_links(result, deadline)
        result.duration = round(time.monotonic() - started, 2)
        return result

    # -- link checking ------------------------------------------------------------------
    def _check_remaining_links(self, result: CrawlResult, deadline: float) -> None:
        targets = sorted({target for _, target in result.links})
        todo = []
        for target in targets:
            if target in result.link_status:
                continue
            if result.robots and not result.robots.allows(config.ROBOTS_AGENT, target):
                result.unchecked[target] = "disallowed_by_robots_txt"
                continue
            todo.append(target)
        for skipped in todo[self.link_check_limit:]:
            result.unchecked[skipped] = "link_check_limit_reached"
        todo = todo[:self.link_check_limit]

        def check(target):
            if time.monotonic() > deadline:
                return target, None
            head = self.fetcher.fetch(target, method="HEAD", want_body=False)
            if head.error is None and head.status is not None and head.status < 400:
                return target, LinkStatus(head.status, None, "HEAD")
            # HEAD is often blocked or mishandled (405/403/404/5xx): confirm with a real GET.
            got = self.fetcher.fetch(target, method="GET", want_body=False)
            return target, LinkStatus(got.status, got.error, "GET")

        if not todo:
            return
        with ThreadPoolExecutor(max_workers=self.workers) as pool:
            for target, status in pool.map(check, todo):
                if status is None:
                    result.unchecked[target] = "time_limit"
                else:
                    result.link_status[target] = status
        if any(reason == "time_limit" for reason in result.unchecked.values()) \
                and result.stopped_reason == "completed":
            result.stopped_reason = "time_limit"


def _describe_error(code: str) -> str:
    return {
        "dns": "The website's domain name could not be found. Check the spelling of the address.",
        "timeout": "The website took too long to respond.",
        "connection": "Could not connect to the website.",
        "ssl": "The website's HTTPS certificate could not be verified.",
        "blocked": "Addresses on private or internal networks cannot be audited.",
        "too_many_redirects": "The website redirected too many times.",
    }.get(code, "The website could not be reached.")
