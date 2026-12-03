"""Orchestration: crawl -> metrics -> score -> action list -> one JSON document."""
from datetime import datetime, timezone

from . import config, __version__
from .crawler import Crawler
from .llm import make_action_plan
from .metrics import evaluate_all
from .scoring import overall_score


def run_audit(url: str, fetcher, llm_client=None, max_pages=config.DEFAULT_MAX_PAGES,
              use_llm=True, delay=config.CRAWL_DELAY, time_budget=config.AUDIT_TIME_BUDGET) -> dict:
    """`url` must already be validated/canonical. Raises crawler.StartUrlError if unauditable."""
    crawl = Crawler(fetcher, max_pages=max_pages, delay=delay, time_budget=time_budget).crawl(url)

    # Everything numeric is decided here, from crawler data only.
    metrics = evaluate_all(crawl)
    overall = overall_score(metrics)
    # The LLM is called last and can only add the action list.
    plan = make_action_plan(metrics, overall, client=llm_client, use_llm=use_llm)

    return {
        "url": url,
        "final_url": crawl.final_start_url,
        "audited_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "tool_version": __version__,
        "crawl": {
            "pages_fetched": len(crawl.pages),
            "pages_audited": len(crawl.html_pages),
            "max_pages": max_pages,
            "stopped_reason": crawl.stopped_reason,
            "internal_links_found": len({t for _, t in crawl.links}),
            "skipped_by_robots_txt": crawl.skipped_by_robots,
            "fetch_problems": [{"url": p.url, "status": p.status, "error": p.error}
                               for p in crawl.pages if p.error or (p.status and p.status >= 400)],
            "duration_seconds": crawl.duration,
        },
        "overall": overall,
        "metrics": [m.to_dict() for m in metrics],
        "action_plan": plan,
    }
