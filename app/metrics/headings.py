"""Chosen metric 1: heading structure (one clear H1, no skipped levels)."""
from .base import FAIL, MetricResult, PASS, WARN, half_up, rate_status

ID = "headings"


def _skips(levels):
    return sum(1 for a, b in zip(levels, levels[1:]) if b > a + 1)


def evaluate(crawl) -> MetricResult:
    pages = []
    for page in crawl.html_pages:
        h1s = [t for t in page.parsed.h1_texts if t]
        empty_h1 = len(page.parsed.h1_texts) - len(h1s)
        skips = _skips(page.parsed.heading_levels)
        issues = []
        if len(h1s) == 0:
            issues.append("no H1 heading" if not empty_h1 else "H1 heading is empty")
            status, points = FAIL, 0
        elif len(h1s) > 1:
            issues.append(f"{len(h1s)} H1 headings (should be exactly one)")
            status, points = FAIL, 0
        elif skips:
            issues.append(f"{skips} skipped heading level(s), e.g. H2 followed directly by H4")
            status, points = WARN, 50
        else:
            status, points = PASS, 100
        pages.append({"url": page.url, "h1": h1s[0] if len(h1s) == 1 else None, "h1_count": len(h1s),
                      "skipped_levels": skips, "status": status, "points": points, "issues": issues})

    total = len(pages)
    score = half_up(sum(p["points"] for p in pages) / total) if total else 0
    passing = sum(1 for p in pages if p["status"] == PASS)
    bad = [p for p in pages if p["status"] != PASS]
    top = [f"{p['url']}: {'; '.join(p['issues'])}" for p in bad[:5]]
    all_pass = passing == total and total > 0

    return MetricResult(
        id=ID,
        name="Heading structure (H1)",
        why_it_matters=("The H1 is the page's main headline. Search engines and AI assistants use the heading "
                        "outline to understand what a page is about and to lift answers out of it. A missing or "
                        "duplicated H1 makes the topic ambiguous; a clean outline also helps people scan."),
        how_measured=("For each crawled HTML page we list every H1-H6 in order. Pass = exactly one non-empty H1 "
                      "and no skipped level (an H2 followed by an H4). Warn = one H1 but skipped levels. "
                      "Fail = no H1, an empty H1, or more than one H1. Pages score 100 / 50 / 0; the metric "
                      "score is the average."),
        good_vs_bad=("Pass: every page passes. Warn: average score 60-99. Fail: average below 60."),
        status=PASS if all_pass else rate_status(score), score=score,
        summary=f"{passing} of {total} pages have exactly one H1 and a clean heading outline.",
        top_issues=top,
        fix_hint=("Give every page one H1 that states its main topic in plain words, and use H2/H3 in order "
                  "for sub-sections."),
        details={"pages_checked": total, "pages_passing": passing, "pages": pages},
    )
