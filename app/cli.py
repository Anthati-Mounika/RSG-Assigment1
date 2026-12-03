"""Command line interface:  python -m app.cli https://example.com [--max-pages 10] [--json]"""
import argparse
import json
import sys

from . import config
from .audit import run_audit
from .crawler import StartUrlError
from .fetcher import Fetcher
from .envfile import load_env
from .llm import client_from_env, describe_client, safe_reason
from .url_utils import InvalidURL, normalize_user_url

ICON = {"pass": "PASS", "warn": "WARN", "fail": "FAIL", "unknown": "N/A "}


def format_report(result: dict) -> str:
    lines = [f"SEO audit for {result['final_url']}",
             f"Pages audited: {result['crawl']['pages_audited']}  (stopped: {result['crawl']['stopped_reason']})",
             "", f"OVERALL SEO SCORE: {result['overall']['score']}/100  ({result['overall']['rating']})", ""]
    for m in result["metrics"]:
        score = "n/a" if m["score"] is None else f"{m['score']}/100"
        lines.append(f"[{ICON[m['status']]}] {m['name']}: {score} (weight {m['weight']})")
        lines.append(f"       {m['summary']}")
        for issue in m["top_issues"][:3]:
            lines.append(f"       - {issue}")
    plan = result["action_plan"]
    lines += ["", f"ACTION LIST (written by: {plan['source']})"]
    for a in plan["actions"]:
        lines.append(f" {a['priority']}. [{a['metric']}, effort {a['effort']}] {a['action']}")
        lines.append(f"      Why: {a['why']}")
    if plan.get("note"):
        lines.append(f" Note: {plan['note']}")
    return "\n".join(lines)


def main(argv=None, fetcher=None, llm_client="env", out=None) -> int:
    out = out or sys.stdout
    parser = argparse.ArgumentParser(description="Audit the SEO of a website.")
    parser.add_argument("url", nargs="?")
    parser.add_argument("--check-llm", action="store_true",
                        help="only test the LLM connection (no crawl) and exit")
    parser.add_argument("--max-pages", type=int, default=config.DEFAULT_MAX_PAGES)
    parser.add_argument("--json", action="store_true", help="print the full JSON instead of a summary")
    parser.add_argument("--no-llm", action="store_true", help="skip the LLM; use built-in rules for the actions")
    args = parser.parse_args(argv)

    if args.check_llm:
        client = client_from_env() if llm_client == "env" else llm_client
        if client is None:
            print("No LLM configured. Set GEMINI_API_KEY or GROQ_API_KEY in .env (or LLM_PROVIDER=ollama).", file=out)
            return 1
        try:
            reply = client.complete('Reply with exactly this JSON and nothing else: {"ok": true}')
        except Exception as exc:
            print(f"LLM check FAILED for {client.name}:{client.model} - {safe_reason(exc)}", file=out)
            return 1
        print(f"LLM check OK: {client.name}:{client.model} answered ({reply.strip()[:60]})", file=out)
        return 0
    if not args.url:
        parser.error("the url argument is required (unless you use --check-llm)")
    if not 1 <= args.max_pages <= config.HARD_MAX_PAGES:
        print(f"error: --max-pages must be 1-{config.HARD_MAX_PAGES}", file=sys.stderr)
        return 2
    try:
        url = normalize_user_url(args.url)
    except InvalidURL as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    client = client_from_env() if llm_client == "env" else llm_client
    try:
        result = run_audit(url, fetcher or Fetcher(allow_private=config.allow_private_hosts()),
                           llm_client=client, max_pages=args.max_pages, use_llm=not args.no_llm)
    except StartUrlError as exc:
        print(f"error: {exc.message}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2) if args.json else format_report(result), file=out)
    return 0


if __name__ == "__main__":
    load_env()
    sys.exit(main())
