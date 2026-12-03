# AI_USAGE

## Tools and what I used them for
* **Claude (chat)**: drafted the first version of the crawler, metrics, API, tests, demo site and docs from the brief, which I then read, ran and corrected.
* **An LLM inside the product** (Gemini / Groq / Ollama, my choice via env var): only to write the action list from crawler findings. It never produces a number.
* The brief was read by me first; the decisions in DECISIONS.md are the ones I can explain.

## Cases where the AI was wrong or weak, and how it was noticed
1. **URL validation crashed on unicode domains.** The generated code called `host.encode("idna", "ignore")`; Python's idna codec does not accept `"ignore"`. The first test run showed 6 errors (`UnicodeError: unsupported error handling`). Fix: catch `UnicodeError`, raise a clean `InvalidURL`.
2. **A wrong assumption about robots.txt.** The AI's test expected `User-agent: * / Disallow: /` to mark all AI bots as blocked. In reality that rule also blocks *our* crawler, so the audit is refused. The test errored with `StartUrlError`; I changed the test to block each AI bot by name and added a separate test for the refusal.
3. **Same page counted twice.** On the first run against the demo site the report said 8 pages; I knew the site has 7. `/team` redirects to `/about`, so `/about` was stored twice. Fix: remember final URLs already stored; a test covers it.
4. **The LLM was told to quote limits it was never given.** The prompt asked for advice using "30-60 characters", but the findings did not contain those numbers, so my own number-guard rejected the answer. Fix: pass each metric's `how_measured` text into the findings.
5. **Fallback was too narrow.** The LLM wrapper only caught network errors; a plain crash inside a provider would have returned HTTP 500 for the whole audit. Found while cleaning a placeholder test. It now falls back to rules on any exception.

## One part I wrote or checked without AI
[WRITE THIS IN YOUR OWN WORDS before submitting. Suggestion: open 3 pages of your chosen site, use "View source", count the title and description characters by hand, and compare with the app's numbers; say what matched and why you did it.]

## What I would improve with one more day
Render JavaScript pages with Playwright; seed the crawl from sitemap.xml; measure title width in pixels; check canonical and noindex tags; pin the resolved IP to close the DNS-rebinding gap; store audit history to show change over time; make the score weights configurable per team.
