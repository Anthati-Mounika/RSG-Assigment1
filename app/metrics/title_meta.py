"""Mandatory metric 1: title tag and meta description, per page."""
from .. import config
from .base import MetricResult, pct, rate_status

ID = "title_meta"


def _check_length(text, low, high):
    if text is None:
        return "missing", 0
    length = len(text)
    if length == 0:
        return "empty", 0
    if length < low:
        return "too_short", length
    if length > high:
        return "too_long", length
    return "ok", length


def evaluate(crawl) -> MetricResult:
    pages = []
    for page in crawl.html_pages:
        title, desc = page.parsed.title, page.parsed.description
        title_status, title_len = _check_length(title, config.TITLE_MIN, config.TITLE_MAX)
        desc_status, desc_len = _check_length(desc, config.DESC_MIN, config.DESC_MAX)
        issues = []
        if title_status != "ok":
            issues.append(f"title {title_status.replace('_', ' ')}")
        if desc_status != "ok":
            issues.append(f"meta description {desc_status.replace('_', ' ')}")
        if len(page.parsed.titles) > 1:
            issues.append("more than one title tag")
        if len(page.parsed.descriptions) > 1:
            issues.append("more than one meta description")
        pages.append({
            "url": page.url,
            "title": title, "title_length": title_len, "title_status": title_status,
            "meta_description": desc, "meta_description_length": desc_len,
            "meta_description_status": desc_status,
            "passes": title_status == "ok" and desc_status == "ok",
            "issues": issues,
        })

    groups = {}
    for entry in pages:
        if entry["title"]:
            groups.setdefault(entry["title"].lower(), (entry["title"], []))[1].append(entry["url"])
    duplicates = [{"title": title, "pages": urls} for title, urls in groups.values() if len(urls) > 1]

    total = len(pages)
    passing = sum(1 for p in pages if p["passes"])
    title_ok = sum(1 for p in pages if p["title_status"] == "ok")
    desc_ok = sum(1 for p in pages if p["meta_description_status"] == "ok")
    score = pct(passing, total)
    failing = [p for p in pages if not p["passes"]]
    top = [f"{p['url']}: {', '.join(p['issues'])}" for p in failing[:5]]

    return MetricResult(
        id=ID,
        name="Title and meta description",
        why_it_matters=("The title and description are the headline and blurb shown in Google results and "
                        "often reused by AI answer engines. Missing, cut-off or vague ones lower the click "
                        "rate from search, which means fewer visitors without any extra ad spend."),
        how_measured=("For every crawled HTML page that returned HTTP 200 we read the <title> tag and the "
                      "<meta name=\"description\"> tag, collapse whitespace and count characters. A page passes "
                      f"only if the title is {config.TITLE_MIN}-{config.TITLE_MAX} characters AND the "
                      f"description is {config.DESC_MIN}-{config.DESC_MAX} characters (both inclusive). "
                      "Score = pages passing / pages checked x 100."),
        good_vs_bad=("Pass: every page passes. Warn: 60-99% of pages pass. Fail: fewer than 60% pass. "
                     "Missing or empty tags count as failures."),
        status=rate_status(score), score=score,
        summary=(f"{passing} of {total} pages have a title of the right length and a meta description of the "
                 f"right length ({title_ok} titles ok, {desc_ok} descriptions ok)."),
        top_issues=top,
        fix_hint=(f"Rewrite the titles to {config.TITLE_MIN}-{config.TITLE_MAX} characters (main keyword + brand) "
                  f"and add a {config.DESC_MIN}-{config.DESC_MAX} character description that states the benefit "
                  "and invites the click."),
        details={"pages_checked": total, "pages_passing": passing, "titles_ok": title_ok,
                 "descriptions_ok": desc_ok, "duplicate_titles": duplicates, "pages": pages},
    )
