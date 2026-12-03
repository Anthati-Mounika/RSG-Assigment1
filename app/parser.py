"""Turn raw HTML into the few facts the metrics need."""
import json
from dataclasses import dataclass, field
from urllib.parse import urljoin

from bs4 import BeautifulSoup


@dataclass
class JsonLdBlock:
    valid: bool
    types: list = field(default_factory=list)
    error: str | None = None


@dataclass
class ParsedPage:
    titles: list = field(default_factory=list)            # every <title> found (normally one)
    descriptions: list = field(default_factory=list)      # every meta description found
    h1_texts: list = field(default_factory=list)          # includes empty H1s as ''
    heading_levels: list = field(default_factory=list)    # [1, 2, 2, 3 ...] in document order
    json_ld: list = field(default_factory=list)           # list[JsonLdBlock]
    robots_meta: str = ""
    canonical: str | None = None
    hrefs: list = field(default_factory=list)             # raw href values, exactly as written
    base_url: str = ""                                    # what relative hrefs are resolved against

    @property
    def title(self):
        return self.titles[0] if self.titles else None

    @property
    def description(self):
        return self.descriptions[0] if self.descriptions else None


def clean(text) -> str:
    """Collapse all whitespace runs to single spaces and trim."""
    return " ".join((text or "").split())


def _collect_types(node, found: list, depth: int = 0) -> None:
    if depth > 6:
        return
    if isinstance(node, list):
        for item in node:
            _collect_types(item, found, depth + 1)
    elif isinstance(node, dict):
        declared = node.get("@type")
        if isinstance(declared, str):
            found.append(declared)
        elif isinstance(declared, list):
            found.extend(t for t in declared if isinstance(t, str))
        for key in ("@graph", "mainEntity", "itemListElement"):
            if key in node:
                _collect_types(node[key], found, depth + 1)


def parse_json_ld(script_text: str) -> JsonLdBlock:
    try:
        data = json.loads(script_text)
    except (ValueError, TypeError) as exc:
        return JsonLdBlock(valid=False, error=f"invalid JSON: {str(exc)[:80]}")
    types: list = []
    _collect_types(data, types)
    if not types:
        return JsonLdBlock(valid=False, error="no @type found")
    return JsonLdBlock(valid=True, types=sorted(set(types)))


def parse_html(html: str, page_url: str) -> ParsedPage:
    soup = BeautifulSoup(html or "", "lxml")
    page = ParsedPage()

    for tag in soup.find_all("title"):
        if tag.find_parent("svg") is None:                 # <svg><title> is an accessibility label
            page.titles.append(clean(tag.get_text()))

    for tag in soup.find_all("meta"):
        name = (tag.get("name") or "").strip().lower()
        content = tag.get("content")
        if name == "description":
            page.descriptions.append(clean(content))
        elif name == "robots" and content:
            page.robots_meta = clean(content).lower()

    for tag in soup.find_all(["h1", "h2", "h3", "h4", "h5", "h6"]):
        level = int(tag.name[1])
        page.heading_levels.append(level)
        if level == 1:
            page.h1_texts.append(clean(tag.get_text()))

    for script in soup.find_all("script"):
        if (script.get("type") or "").strip().lower() == "application/ld+json":
            page.json_ld.append(parse_json_ld(script.string or script.get_text()))

    link = soup.find("link", rel=lambda value: value and "canonical" in
                     ([value] if isinstance(value, str) else value))
    if link and link.get("href"):
        page.canonical = link["href"].strip()

    base = soup.find("base", href=True)
    page.base_url = urljoin(page_url, base["href"]) if base else page_url
    page.hrefs = [anchor["href"] for anchor in soup.find_all("a", href=True)]
    return page
