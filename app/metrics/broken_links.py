"""Mandatory metric 2: internal links that answer with HTTP 4xx or 5xx."""
from .base import FAIL, MetricResult, PASS, half_up

ID = "broken_links"


def evaluate(crawl) -> MetricResult:
    broken, unverified = [], []
    broken_targets = set()
    for source, target in crawl.links:
        status = crawl.link_status.get(target)
        if status is None:
            continue
        if status.status is not None and status.status >= 400:
            broken.append({"broken_url": target, "status": status.status, "found_on": source})
            broken_targets.add(target)
        elif status.status is None:
            unverified.append({"url": target, "reason": status.error or "no response", "found_on": source})
    checked_targets = {t for _, t in crawl.links if t in crawl.link_status}
    ratio = len(broken_targets) / len(checked_targets) if checked_targets else 0.0
    # Pass rule from the brief is "zero broken links", so ANY broken link caps the score at 80.
    score = 100 if not broken_targets else min(80, half_up(100 * (1 - ratio)))
    top = [f"{b['broken_url']} returns HTTP {b['status']} (linked from {b['found_on']})" for b in broken[:5]]

    return MetricResult(
        id=ID,
        name="Broken internal links",
        why_it_matters=("Every broken link sends a visitor (or a search/AI crawler) to an error page. "
                        "Visitors leave, crawlers waste their visit on dead pages, and the site looks "
                        "neglected, which hurts both conversions and rankings."),
        how_measured=("We follow every internal link found on the crawled pages (same site, www and non-www "
                      "treated as one). Each unique target is requested once (HEAD, then GET if HEAD fails), "
                      "redirects are followed, and the final status code is recorded. 4xx and 5xx are broken; "
                      "links that could not be reached at all are listed separately as 'unverified'. "
                      "Mail, phone and #anchor links are ignored."),
        good_vs_bad=("Pass: zero broken links. Fail: one or more. Score is 100 with none; otherwise it "
                     "is the share of working links, capped at 80."),
        status=PASS if not broken_targets else FAIL, score=score,
        summary=(f"{len(broken_targets)} broken link target(s) out of {len(checked_targets)} checked, "
                 f"{len(broken)} broken link occurrence(s) in total."),
        top_issues=top,
        fix_hint=("Fix or remove each broken link, or add a 301 redirect from the old address to the "
                  "closest live page."),
        details={"links_checked": len(checked_targets), "broken_targets": len(broken_targets),
                 "broken_links": broken, "unverified_links": unverified,
                 "not_checked": dict(sorted(crawl.unchecked.items()))},
    )
