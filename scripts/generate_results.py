"""Run the audit on a site and write RESULTS.md.

Usage:
  python scripts/generate_results.py https://www.yoursite.com --why "Why I chose this site" [--max-pages 20] [--out RESULTS.md]
Uses the same code path as the API. If GEMINI_API_KEY / GROQ_API_KEY is set the action
list is written by the LLM, otherwise by the built-in rules.
Add --sample-note to stamp the file as a demo-site sample (used for the bundled sample).
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import config                                  # noqa: E402
from app.audit import run_audit                         # noqa: E402
from app.crawler import StartUrlError                   # noqa: E402
from app.fetcher import Fetcher                         # noqa: E402
from app.envfile import load_env                        # noqa: E402
from app.llm import client_from_env                     # noqa: E402
from app.url_utils import InvalidURL, normalize_user_url  # noqa: E402


def esc(text):
    return str(text if text is not None else "").replace("|", "\\|").replace("\n", " ")


def render(result, why, sample_note):
    o, c = result["overall"], result["crawl"]
    lines = ["# RESULTS", ""]
    if sample_note:
        lines += [f"> **{sample_note}**", ""]
    lines += [f"**Website audited:** {result['final_url']}", "",
              f"**Why this website:** {why}", "",
              f"**Audit date (UTC):** {result['audited_at']}  |  **Pages audited:** {c['pages_audited']} "
              f"(fetched {c['pages_fetched']}, limit {c['max_pages']}, stopped: {c['stopped_reason']})", "",
              f"## Overall SEO score: {o['score']}/100 ({o['rating']})", "", f"`{o['formula']}`", "",
              "| Metric | Status | Score | Weight | Result |", "|---|---|---|---|---|"]
    for m in result["metrics"]:
        score = "n/a" if m["score"] is None else m["score"]
        lines.append(f"| {m['name']} | {m['status'].upper()} | {score} | {m['weight']} | {esc(m['summary'])} |")

    for m in result["metrics"]:
        lines += ["", f"### {m['name']}", "", f"- **Why it matters:** {m['why_it_matters']}",
                  f"- **How it is measured:** {m['how_measured']}", f"- **Good vs bad:** {m['good_vs_bad']}", ""]
        d = m["details"]
        if m["id"] == "title_meta":
            lines += ["| Page | Title length | Description length | Result |", "|---|---|---|---|"]
            for p in d["pages"]:
                lines.append(f"| {esc(p['url'])} | {p['title_length']} ({p['title_status']}) | "
                             f"{p['meta_description_length']} ({p['meta_description_status']}) | "
                             f"{'PASS' if p['passes'] else esc('; '.join(p['issues']))} |")
        elif m["id"] == "broken_links":
            if d["broken_links"]:
                lines += ["| Broken link | HTTP status | Found on page |", "|---|---|---|"]
                lines += [f"| {esc(b['broken_url'])} | {b['status']} | {esc(b['found_on'])} |" for b in d["broken_links"]]
            else:
                lines.append("No broken internal links found.")
            if d["unverified_links"]:
                lines += ["", "Could not be verified (no HTTP answer):"] + \
                         [f"- {esc(u['url'])} ({u['reason']}) on {esc(u['found_on'])}" for u in d["unverified_links"]]
            if d["not_checked"]:
                lines += ["", "Not checked: " + ", ".join(f"{u} ({r})" for u, r in d["not_checked"].items())]
        elif m["id"] == "headings":
            lines += ["| Page | H1 count | Skipped levels | Result |", "|---|---|---|---|"]
            lines += [f"| {esc(p['url'])} | {p['h1_count']} | {p['skipped_levels']} | {p['status'].upper()} |" for p in d["pages"]]
        elif m["id"] == "structured_data":
            lines += ["| Page | Schema types | Problems |", "|---|---|---|"]
            lines += [f"| {esc(p['url'])} | {esc(', '.join(p['types']) or '(none)')} | {esc('; '.join(p['invalid_blocks']))} |"
                      for p in d["pages"]]
        elif m["id"] == "ai_crawler_access":
            lines += ["| AI crawler | State | Purpose |", "|---|---|---|"]
            lines += [f"| {b['bot']} | {b['state'].replace('_', ' ')} | {esc(b['purpose'])} |" for b in d["bots"]]

    plan = result["action_plan"]
    source = f"LLM ({plan['model']})" if plan["source"] == "llm" else "built-in rules (no LLM key configured)"
    lines += ["", "## Prioritised action list for this week", "", f"_Written by: {source}. Numbers above come from the crawler only._", ""]
    for a in plan["actions"]:
        lines.append(f"{a['priority']}. **{a['action']}**  \n   Why: {a['why']} (metric: {a['metric']}, effort: {a['effort']})")
    if plan.get("note"):
        lines += ["", f"_Note: {plan['note']}_"]
    lines += ["", "## Limits of this report", "",
              "- The crawler reads server-delivered HTML only; content that appears after JavaScript runs is not seen.",
              f"- At most {c['max_pages']} pages were fetched; a larger site is sampled, not fully covered.",
              "- Pages blocked by robots.txt were not fetched: " + (", ".join(c['skipped_by_robots_txt']) or "none") + "."]
    return "\n".join(lines) + "\n"


def main():
    load_env()
    ap = argparse.ArgumentParser()
    ap.add_argument("url")
    ap.add_argument("--why", required=True, help="why you chose this website")
    ap.add_argument("--max-pages", type=int, default=config.DEFAULT_MAX_PAGES)
    ap.add_argument("--out", default="RESULTS.md")
    ap.add_argument("--sample-note", default="")
    args = ap.parse_args()
    try:
        url = normalize_user_url(args.url)
        result = run_audit(url, Fetcher(allow_private=config.allow_private_hosts()),
                           llm_client=client_from_env(), max_pages=args.max_pages)
    except (InvalidURL, StartUrlError) as exc:
        print("error:", getattr(exc, "message", exc), file=sys.stderr)
        return 1
    with open(args.out, "w", encoding="utf-8") as fh:
        fh.write(render(result, args.why, args.sample_note))
    print(f"wrote {args.out}  (overall score {result['overall']['score']}/100)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
