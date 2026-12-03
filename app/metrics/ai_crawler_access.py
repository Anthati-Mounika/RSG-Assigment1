"""Chosen metric 3: can AI search crawlers read the site? (robots.txt)"""
from .. import config
from .base import FAIL, MetricResult, PASS, UNKNOWN, WARN, pct

ID = "ai_crawler_access"


def evaluate(crawl) -> MetricResult:
    robots = crawl.robots
    urls = [p.url for p in crawl.html_pages] or [crawl.final_start_url]
    meta = dict(
        id=ID,
        name="AI crawler access (robots.txt)",
        why_it_matters=("ChatGPT, Perplexity, Claude and Google's AI features can only quote or recommend a "
                        "site they are allowed to read. If robots.txt blocks their crawlers the brand "
                        "silently disappears from AI answers, a growing source of discovery. Blocking can "
                        "be intentional (e.g. to stop model training), so this is flagged for a decision."),
        how_measured=("We download /robots.txt and, for each of 6 known AI crawlers (" +
                      ", ".join(name for name, _ in config.AI_BOTS) + "), test every crawled page URL with "
                      "the standard robots.txt rules. Per bot: allowed (all pages), partly blocked, or "
                      "blocked. Score = share of (bot, page) combinations that are allowed. Missing "
                      "robots.txt (404) means everything is allowed."),
        good_vs_bad=("Pass: all six bots may read all pages. Warn: some bots or some pages blocked. "
                     "Fail: all bots blocked. Unknown (not scored): robots.txt could not be read because of "
                     "a server error."),
        fix_hint=("Review robots.txt: remove 'Disallow' rules for the AI crawlers you want to be quoted by "
                  "(at least OAI-SearchBot and PerplexityBot), and keep blocks only where they are a "
                  "deliberate choice."),
    )
    if robots is None or not robots.available:
        return MetricResult(**meta, status=UNKNOWN, score=None,
                            summary="robots.txt could not be read (server error or no connection), so this "
                                    "metric is not scored.",
                            details={"robots_txt_status": getattr(robots, "status", None), "bots": []})

    bots, allowed_total = [], 0
    for name, purpose in config.AI_BOTS:
        allowed = [u for u in urls if robots.allows(name, u)]
        allowed_total += len(allowed)
        state = "allowed" if len(allowed) == len(urls) else ("blocked" if not allowed else "partly_blocked")
        bots.append({"bot": name, "purpose": purpose, "state": state,
                     "pages_allowed": len(allowed), "pages_checked": len(urls)})
    score = pct(allowed_total, len(urls) * len(config.AI_BOTS))
    blocked = [b["bot"] for b in bots if b["state"] != "allowed"]
    if not blocked:
        status = PASS
    elif all(b["state"] == "blocked" for b in bots):
        status = FAIL
    else:
        status = WARN
    top = [f"{b['bot']} is {b['state'].replace('_', ' ')} by robots.txt ({b['purpose']})"
           for b in bots if b["state"] != "allowed"][:5]
    return MetricResult(
        **meta, status=status, score=score,
        summary=(f"{len(bots) - len(blocked)} of {len(bots)} AI crawlers can read the site"
                 + (f"; restricted: {', '.join(blocked)}." if blocked else ".")),
        top_issues=top,
        details={"robots_txt_status": robots.status, "robots_txt_found": robots.status == 200,
                 "bots": bots},
    )
