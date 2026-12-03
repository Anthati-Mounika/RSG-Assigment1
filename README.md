# AI Marketing Intelligence Assistant - SEO Audit

A small app for a marketing team. You enter a product website address. The app crawls the site,
measures **5 SEO metrics**, computes an **overall SEO score**, and produces a **short prioritised action
list** (written by an LLM, or by built-in rules if no LLM is configured).

Hard rule from the brief, enforced in code and tested: **every number (metric values, scores, the overall
score) is computed by the crawler. The LLM only writes the action list and can never change a number.**

---

## 1. Quick start (copy and paste)

Requires Python 3.10 or newer. No database, no Node.js, no build step.

```bash
# 1. go into the project folder
cd seo-audit-assistant

# 2. create and activate a virtual environment
python3 -m venv .venv
source .venv/bin/activate            # Windows PowerShell:  .venv\Scripts\Activate.ps1
                                     # Windows cmd:         .venv\Scripts\activate.bat

# 3. install the 4 dependencies
pip install -r requirements.txt

# 4. run the automated tests (216 tests, about 2 seconds, needs NO internet)
python -m unittest discover -s tests -t . -v

# 5. start the web app, then open http://127.0.0.1:8000
python wsgi.py

# 6. (optional) try everything offline with the bundled demo site
#    terminal A:   python -m demo_site.server                 # serves http://127.0.0.1:8001
#    terminal B:   ALLOW_PRIVATE_HOSTS=1 python wsgi.py       # (Windows: see note below)
#    then audit  http://127.0.0.1:8001  in the web page

# 7. audit YOUR chosen real website and write RESULTS.md
python scripts/generate_results.py https://www.your-chosen-site.com \
    --why "I chose this site because ..." --max-pages 20

# 8. record the 2-5 minute demo video (script in DEMO_SCRIPT.md)
```

Windows note: `ALLOW_PRIVATE_HOSTS=1 command` only works in macOS/Linux shells. In PowerShell use
`$env:ALLOW_PRIVATE_HOSTS="1"` on its own line first.

### Command line (no web page needed)

```bash
python -m app.cli https://www.example.com                # readable summary
python -m app.cli https://www.example.com --json         # full JSON
python -m app.cli https://www.example.com --max-pages 10 --no-llm
```

### API with curl

```bash
curl -s -X POST http://127.0.0.1:8000/api/audit \
  -H "Content-Type: application/json" \
  -d '{"url": "https://www.example.com", "max_pages": 10}'
```

### Turn on the LLM action list (so it says "Written by an LLM")

If you see `No LLM configured ... actions written by built-in rules`, no key was found. Fix it in 4 steps:

```bash
# 1. get a FREE key: Gemini https://aistudio.google.com/apikey   or   Groq https://console.groq.com/keys
# 2. create your .env file from the template and paste the key after the = sign
cp .env.example .env                 # Windows: copy .env.example .env
#    open .env and write e.g.  GEMINI_API_KEY=AIza...yourkey   (no quotes, no spaces)
# 3. test the connection (no crawl, takes 2 seconds)
python -m app.cli --check-llm        # expect: LLM check OK: gemini:gemini-2.5-flash answered ...
# 4. restart the web app; the page now shows "Action list will be written by the LLM: gemini (...)"
python wsgi.py
```

* Prefer a local model with no key? Install Ollama, run `ollama pull llama3.2`, then put `LLM_PROVIDER=ollama` in `.env`.
* If the check says `HTTP 404: model name not found`, the provider retired the default model: set `LLM_MODEL=` in `.env` to a current model name.
* A real shell variable always beats `.env`. The key is sent in an HTTP header and never printed or returned by the API.
* If the LLM call fails during an audit, the audit still succeeds with the rule-based list and the note tells you why (for example `HTTP 401: API key rejected`).
* The JSON field `action_plan.source` is `"llm"` or `"rules"`, so you can always see which one wrote the list.

---

## 2. What the app does, step by step

1. **Validate** the URL (scheme, host, length, no credentials). Bare domains such as `example.com` are accepted.
2. **Safety check**: refuse addresses on private networks (localhost, 10.x, 192.168.x, cloud metadata).
3. **Read robots.txt** and obey it for our own crawler (`SEOAuditBot`).
4. **Crawl** breadth-first from the start page: same site only, up to `max_pages` HTML pages (default 20, hard cap 50), 90 second budget.
5. **Check every internal link** found: pages we crawled already have a status; the rest get a HEAD request (GET if HEAD fails).
6. **Compute 5 metrics** from the crawl (pure functions, no network, no LLM).
7. **Compute the overall score** (weighted average).
8. **Ask the LLM** (or the rules) for an action list from the findings, validate it, and return everything as JSON.

---

## 3. The five metrics

| # | Metric | Weight | Pass rule | Mandatory? |
|---|---|---|---|---|
| 1 | Title and meta description | 25 | every page: title 30-60 chars AND description 70-160 chars (inclusive) | yes |
| 2 | Broken internal links | 20 | zero internal links answer HTTP 4xx/5xx | yes |
| 3 | Heading structure (H1) | 15 | every page: exactly one non-empty H1, no skipped levels | my choice |
| 4 | Structured data (JSON-LD) | 20 | >= 80% of pages have valid schema.org JSON-LD, home page has a core type, no broken blocks | my choice (AI search) |
| 5 | AI crawler access | 20 | robots.txt lets all 6 AI crawlers read all pages | my choice (AI search) |

Every metric in the JSON carries its own `why_it_matters`, `how_measured` and `good_vs_bad` text, as the brief requires.
Full reasoning for the three chosen metrics is in `DECISIONS.md`.

**Why these three:** headings are the basic page-topic signal for Google and AI answer engines; structured data
is how AI engines and rich results identify products, prices and FAQs; robots.txt access decides whether ChatGPT,
Perplexity, Claude and Google AI can read the site at all. Together with the two mandatory metrics they cover
click-through (titles), site health (links), content clarity (headings), machine readability (schema) and AI visibility (access).

**AI crawlers checked:** GPTBot, OAI-SearchBot, ChatGPT-User, PerplexityBot, ClaudeBot, Google-Extended.

### Overall score

```
overall = sum(metric_score x weight) / sum(weights of metrics that could be scored)
rating  = Good (80-100) | Needs work (50-79) | Poor (0-49)
```

If a metric cannot be measured (for example robots.txt returns a server error) its score is `null`, it is
left out, and the other weights are re-scaled. A broken measurement is never counted as a zero.

---

## 4. API reference

### POST /api/audit

Request body (JSON):

| Field | Type | Required | Default | Notes |
|---|---|---|---|---|
| url | string | yes | - | `https://example.com` or `example.com` |
| max_pages | integer | no | 20 | 1 to 50 |
| use_llm | boolean | no | true | false forces the rule-based action list |

Response 200 (shortened):

```json
{
  "url": "https://example.com/", "final_url": "https://example.com/",
  "audited_at": "2026-12-02T08:43:50+00:00",
  "crawl": {"pages_fetched": 10, "pages_audited": 7, "max_pages": 20,
            "stopped_reason": "completed", "internal_links_found": 12,
            "skipped_by_robots_txt": [], "fetch_problems": [], "duration_seconds": 1.04},
  "overall": {"score": 66, "rating": "Needs work", "metrics_scored": 5,
              "weights": {"title_meta": 25, "...": 0}, "formula": "..."},
  "metrics": [
    {"id": "title_meta", "name": "Title and meta description", "status": "fail",
     "score": 57, "weight": 25, "summary": "...", "why_it_matters": "...",
     "how_measured": "...", "good_vs_bad": "...", "top_issues": ["..."],
     "details": {"pages": [{"url": "...", "title": "...", "title_length": 51,
                            "meta_description": "...", "meta_description_length": 104,
                            "passes": true, "issues": []}]}},
    {"id": "broken_links", "details": {"broken_links": [
        {"broken_url": "...", "status": 404, "found_on": "..."}]}},
    "... headings, structured_data, ai_crawler_access ..."
  ],
  "action_plan": {"source": "llm | rules", "model": "gemini:gemini-2.5-flash | null",
                  "note": null,
                  "actions": [{"priority": 1, "metric": "broken_links", "action": "...",
                               "why": "...", "effort": "low"}]}
}
```

Other endpoints: `GET /api/health` returns `{"status":"ok","llm":{"configured":true,"provider":"gemini","model":"..."}}`; `GET /` serves the web page.

### Errors (always JSON: `{"error": {"code": "...", "message": "..."}}`)

| HTTP | code | When |
|---|---|---|
| 400 | invalid_json | body is not valid JSON, or not a JSON object |
| 400 | missing_url | `url` missing, null or empty |
| 413 | payload_too_large | request body over 10 KB |
| 422 | invalid_url | not http/https, no host, spaces, credentials in URL, too long, bad port or domain |
| 422 | invalid_max_pages / invalid_use_llm | wrong type or out of range |
| 422 | blocked_target | address resolves to a private/internal network |
| 422 | blocked_by_robots | the site's robots.txt does not allow our crawler on the start page |
| 422 | not_html | start address returns something that is not a web page |
| 429 | busy | already 2 audits running |
| 502 | site_unreachable | DNS failure, timeout, connection refused, bad certificate |
| 502 | start_url_failed | start page answered 4xx/5xx (`upstream_status` included) |
| 404 / 405 | not_found / method_not_allowed | unknown route / wrong method |
| 500 | internal_error | unexpected bug; details are logged, never sent to the client |

---

## 5. Architecture

```
 Browser page (app/static/index.html)        CLI (app/cli.py)        curl / other clients
              \                                   |                       /
               +---------------------------> Flask API (app/api.py) <-----+
                     validate input, error codes, 2-audit limit
                                    |
                              app/audit.py   (orchestrates, builds the JSON)
        +---------------------------+------------------------------+
        |                           |                              |
  app/crawler.py              app/metrics/*.py               app/llm.py
  robots.txt, BFS crawl,      5 pure functions:              builds findings -> prompt ->
  link status checks          crawl result -> metric         validates reply -> action list
        |                     + app/scoring.py (overall)     (falls back to rules)
  app/fetcher.py + app/url_guard.py + app/url_utils.py
  HTTP with timeouts, redirects re-checked, SSRF guard, URL rules
        |
   the audited website
```

| File | Responsibility |
|---|---|
| `app/url_utils.py` | URL validation, canonical form, internal-vs-external decision, link resolving |
| `app/url_guard.py` | blocks private/loopback/link-local targets (SSRF protection) |
| `app/fetcher.py` | HTTP GET/HEAD, manual redirect following, size/time limits, never raises |
| `app/parser.py` | HTML -> title, description, headings, JSON-LD, links |
| `app/crawler.py` | robots.txt, breadth-first crawl, link status checks |
| `app/metrics/` | one file per metric; each returns why / how / good-vs-bad / score / details |
| `app/scoring.py` | weighted overall score and rating |
| `app/llm.py` | LLM providers (Gemini, Groq, Ollama), prompt, output validation, rule-based fallback |
| `app/audit.py` | runs the pipeline in order: crawl, metrics, score, then action list last |
| `app/api.py`, `app/cli.py`, `wsgi.py` | the two interfaces |
| `app/envfile.py` | reads the `.env` file with your API key |
| `demo_site/server.py` | fake product site with known SEO problems (offline demo and integration tests) |
| `scripts/generate_results.py` | writes RESULTS.md from a real audit |
| `scripts/build_readme_pdf.py` | builds README.pdf from this file |

### Key design decisions

* **Metrics are pure functions of the crawl result.** No network and no LLM inside them, so they are easy to test and the numbers cannot be influenced by a model.
* **The LLM sees only a compact findings summary, never raw HTML**, so a hostile web page cannot inject instructions into the prompt. Its answer must be JSON in a fixed shape.
* **Hallucination guard:** an action that quotes a number which is not in the findings is dropped. If nothing valid remains, or the LLM is missing/slow/broken, the rule-based list is used. The response states which one was used.
* **Polite crawler:** obeys robots.txt, identifies itself, pauses between requests, limits pages and time, and never requests disallowed URLs (not even HEAD).
* **No database.** An audit is a one-off computation; nothing needs to be stored, so none was added.
* **Dependency injection** (`create_app(fetcher=..., llm_client=...)`) lets tests run the real pipeline against a fake website with no internet.

---

## 6. Tests

216 automated tests, all offline, about 2 seconds. Run: `python -m unittest discover -s tests -t . -v`
(pytest also works if installed: `pytest -q`).

| File | Tests | What it proves |
|---|---|---|
| `test_url_utils.py` | 18 | valid/invalid URLs, normalisation, link resolving, www/subdomain rules, asset detection |
| `test_parser.py` | 20 | title/meta/headings/JSON-LD extraction, broken HTML, SVG titles, unicode |
| `test_metrics.py` | 48 | boundary values 29/30/60/61 and 69/70/160/161, missing tags, 404/500 with source page, HEAD fallback, redirects, heading cases, schema thresholds, robots rules per AI bot |
| `test_scoring.py` | 8 | weights sum to 100, weighted average, unscored metric re-scaling, rounding, rating bands |
| `test_crawler.py` | 26 | page limit, cycles, duplicates, redirects, robots.txt obedience, time budget, every start-URL failure |
| `test_url_guard.py` | 8 | private/loopback/metadata IPs blocked, DNS failure, real fetcher refusal |
| `test_llm_setup.py` | 12 | .env loading, LLM status in health endpoint, key never in URL or error text, `--check-llm` |
| `test_llm.py` | 30 | JSON validation, invented-number guard, fallback on every failure type, **scores identical with no LLM, good LLM and a lying LLM** |
| `test_api.py` | 29 | valid audit, every error code, oversized body, 404/405, no stack traces, concurrency limit |
| `test_cli.py` | 5 | summary, JSON mode, exit codes |
| `test_integration_demo_site.py` | 12 | real HTTP against the demo site with all expected numbers known in advance |

Edge cases covered on purpose: titles of exactly 30/60 characters, whitespace-only title, two `<title>` tags, SVG `<title>`,
HEAD returning 405 for a file that exists, redirect that lands on a 404, same page reached through a redirect, link cycles,
robots.txt that blocks our own bot, robots.txt returning 500, LLM returning garbage / a made-up number / a crash.

**Mutation check done during development:** deliberately breaking 7 rules (title max 61, description min 71, treating 4xx as fine,
disabling the number guard, not re-scaling weights, ignoring robots.txt, not blocking loopback) made the suite fail for 6 of them.
The 7th is an equivalent change (Python's `ipaddress` already marks 127.0.0.0/8 as private).

---

## 7. Security and robustness

* SSRF guard on every request and every redirect hop; localhost and private ranges refused.
* Credentials inside URLs, non-http(s) schemes, huge URLs and oversized request bodies rejected.
* Timeouts (10 s per request), 2 MB per page, 5 redirects, 90 s per audit, at most 2 audits at once.
* The web page inserts crawled text with `textContent`, never `innerHTML`, so a malicious `<title>` cannot run script.
* API keys come from environment variables only; none are in the repo (`.env` is git-ignored).
* Unexpected errors are logged and returned as a generic JSON 500 without internals.

---

## 8. Known limits (honest list)

* **No JavaScript rendering.** Sites that build their pages in the browser (single-page apps) look nearly empty to this crawler. Choose a server-rendered site to audit.
* **Sample, not census.** At most 50 pages; larger sites are sampled in link order from the start page.
* **Title length is counted in characters.** Google actually truncates by pixel width, so a 58-character title with wide letters can still be cut.
* **DNS rebinding** is not fully prevented (the IP is checked, not pinned).
* **A robots.txt that blocks everything stops the audit** (we obey it), so such sites cannot be audited.
* LLM model names change; if a default model is retired set `LLM_MODEL`.
* The sample `RESULTS.md` in this repository comes from the demo site because the build environment had no internet. Regenerate it (step 7).

---

## 9. Suggested git commit history (the brief says they read it)

Commit as you work. A sensible order if you rebuild step by step:

```
git init && git add . && git commit -m "Project skeleton, requirements, config"
git commit -am "URL validation and normalisation with tests"
git commit -am "SSRF guard and safe HTTP fetcher"
git commit -am "HTML parser: title, meta, headings, JSON-LD, links"
git commit -am "Crawler: robots.txt, BFS, link status checks"
git commit -am "Mandatory metrics: title/meta and broken links"
git commit -am "Chosen metrics: headings, structured data, AI crawler access"
git commit -am "Scoring and audit orchestration"
git commit -am "LLM action list with validation and rule-based fallback"
git commit -am "Flask API and error handling"
git commit -am "Web page and CLI"
git commit -am "Demo site and integration tests"
git commit -am "Docs: README, DECISIONS, AI_USAGE, RESULTS"
```
