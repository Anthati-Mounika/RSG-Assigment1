# RESULTS

> **SAMPLE REPORT: generated from the bundled 'Acme Analytics' demo site, NOT from a real product website. Regenerate before submitting (see README step 7).**

**Website audited:** http://127.0.0.1:8014/

**Why this website:** PLACEHOLDER: this is a SAMPLE run against the bundled demo site (demo_site/), because the build sandbox had no internet. Replace this file by running the command in the README against your real chosen website, and write your own reasons here.

**Audit date (UTC):** 2026-12-02T08:43:50+00:00  |  **Pages audited:** 7 (fetched 10, limit 20, stopped: completed)

## Overall SEO score: 66/100 (Needs work)

`overall = sum(metric_score x weight) / sum(weights of metrics that could be scored); weights: title_meta 25, broken_links 20, headings 15, structured_data 20, ai_crawler_access 20`

| Metric | Status | Score | Weight | Result |
|---|---|---|---|---|
| Title and meta description | FAIL | 57 | 25 | 4 of 7 pages have a title of the right length and a meta description of the right length (5 titles ok, 5 descriptions ok). |
| Broken internal links | FAIL | 73 | 20 | 3 broken link target(s) out of 11 checked, 3 broken link occurrence(s) in total. |
| Heading structure (H1) | WARN | 64 | 15 | 4 of 7 pages have exactly one H1 and a clean heading outline. |
| Structured data (schema.org JSON-LD) | WARN | 57 | 20 | 4 of 7 pages have valid JSON-LD structured data (1 broken block(s)). |
| AI crawler access (robots.txt) | WARN | 79 | 20 | 4 of 6 AI crawlers can read the site; restricted: GPTBot, ClaudeBot. |

### Title and meta description

- **Why it matters:** The title and description are the headline and blurb shown in Google results and often reused by AI answer engines. Missing, cut-off or vague ones lower the click rate from search, which means fewer visitors without any extra ad spend.
- **How it is measured:** For every crawled HTML page that returned HTTP 200 we read the <title> tag and the <meta name="description"> tag, collapse whitespace and count characters. A page passes only if the title is 30-60 characters AND the description is 70-160 characters (both inclusive). Score = pages passing / pages checked x 100.
- **Good vs bad:** Pass: every page passes. Warn: 60-99% of pages pass. Fail: fewer than 60% pass. Missing or empty tags count as failures.

| Page | Title length | Description length | Result |
|---|---|---|---|
| http://127.0.0.1:8014/ | 51 (ok) | 105 (ok) | PASS |
| http://127.0.0.1:8014/pricing | 7 (too_short) | 105 (ok) | title too short |
| http://127.0.0.1:8014/features | 94 (too_long) | 0 (missing) | title too long; meta description missing |
| http://127.0.0.1:8014/blog | 45 (ok) | 52 (too_short) | meta description too short |
| http://127.0.0.1:8014/about | 44 (ok) | 105 (ok) | PASS |
| http://127.0.0.1:8014/contact | 46 (ok) | 105 (ok) | PASS |
| http://127.0.0.1:8014/blog/post-1 | 48 (ok) | 102 (ok) | PASS |

### Broken internal links

- **Why it matters:** Every broken link sends a visitor (or a search/AI crawler) to an error page. Visitors leave, crawlers waste their visit on dead pages, and the site looks neglected, which hurts both conversions and rankings.
- **How it is measured:** We follow every internal link found on the crawled pages (same site, www and non-www treated as one). Each unique target is requested once (HEAD, then GET if HEAD fails), redirects are followed, and the final status code is recorded. 4xx and 5xx are broken; links that could not be reached at all are listed separately as 'unverified'. Mail, phone and #anchor links are ignored.
- **Good vs bad:** Pass: zero broken links. Fail: one or more. Score is 100 with none; otherwise it is the share of working links, capped at 80.

| Broken link | HTTP status | Found on page |
|---|---|---|
| http://127.0.0.1:8014/old-page | 404 | http://127.0.0.1:8014/ |
| http://127.0.0.1:8014/blog/missing-post | 404 | http://127.0.0.1:8014/blog |
| http://127.0.0.1:8014/api-error | 500 | http://127.0.0.1:8014/contact |

Not checked: http://127.0.0.1:8014/secret (disallowed_by_robots_txt)

### Heading structure (H1)

- **Why it matters:** The H1 is the page's main headline. Search engines and AI assistants use the heading outline to understand what a page is about and to lift answers out of it. A missing or duplicated H1 makes the topic ambiguous; a clean outline also helps people scan.
- **How it is measured:** For each crawled HTML page we list every H1-H6 in order. Pass = exactly one non-empty H1 and no skipped level (an H2 followed by an H4). Warn = one H1 but skipped levels. Fail = no H1, an empty H1, or more than one H1. Pages score 100 / 50 / 0; the metric score is the average.
- **Good vs bad:** Pass: every page passes. Warn: average score 60-99. Fail: average below 60.

| Page | H1 count | Skipped levels | Result |
|---|---|---|---|
| http://127.0.0.1:8014/ | 1 | 0 | PASS |
| http://127.0.0.1:8014/pricing | 1 | 1 | WARN |
| http://127.0.0.1:8014/features | 2 | 0 | FAIL |
| http://127.0.0.1:8014/blog | 1 | 0 | PASS |
| http://127.0.0.1:8014/about | 0 | 0 | FAIL |
| http://127.0.0.1:8014/contact | 1 | 0 | PASS |
| http://127.0.0.1:8014/blog/post-1 | 1 | 0 | PASS |

### Structured data (schema.org JSON-LD)

- **Why it matters:** Structured data is a machine-readable label that says 'this is a product, a price, an FAQ, an organisation'. Google uses it for rich results (stars, prices, FAQs) and AI answer engines use it to identify and cite facts correctly, so it directly affects how visible and how accurately described the brand is in AI search.
- **How it is measured:** On every crawled HTML page we read each <script type="application/ld+json"> block, parse it as JSON and collect the schema.org @type values (including @graph). A page counts if it has at least one valid block. Score = pages with valid structured data / pages checked x 100. The home page must also declare an Organization, WebSite, Product or SoftwareApplication type.
- **Good vs bad:** Pass: at least 80% of pages, the home page has a core type and no block is broken. Warn: 40-79% of pages, or a broken block / missing home-page type. Fail: under 40%.

| Page | Schema types | Problems |
|---|---|---|
| http://127.0.0.1:8014/ | Organization, WebSite |  |
| http://127.0.0.1:8014/pricing | SoftwareApplication |  |
| http://127.0.0.1:8014/features | (none) |  |
| http://127.0.0.1:8014/blog | (none) | invalid JSON: Expecting property name enclosed in double quotes: line 1 column 22 (char 21) |
| http://127.0.0.1:8014/about | Organization, WebSite |  |
| http://127.0.0.1:8014/contact | SoftwareApplication |  |
| http://127.0.0.1:8014/blog/post-1 | (none) |  |

### AI crawler access (robots.txt)

- **Why it matters:** ChatGPT, Perplexity, Claude and Google's AI features can only quote or recommend a site they are allowed to read. If robots.txt blocks their crawlers the brand silently disappears from AI answers, a growing source of discovery. Blocking can be intentional (e.g. to stop model training), so this is flagged for a decision.
- **How it is measured:** We download /robots.txt and, for each of 6 known AI crawlers (GPTBot, OAI-SearchBot, ChatGPT-User, PerplexityBot, ClaudeBot, Google-Extended), test every crawled page URL with the standard robots.txt rules. Per bot: allowed (all pages), partly blocked, or blocked. Score = share of (bot, page) combinations that are allowed. Missing robots.txt (404) means everything is allowed.
- **Good vs bad:** Pass: all six bots may read all pages. Warn: some bots or some pages blocked. Fail: all bots blocked. Unknown (not scored): robots.txt could not be read because of a server error.

| AI crawler | State | Purpose |
|---|---|---|
| GPTBot | blocked | OpenAI: trains/improves ChatGPT models |
| OAI-SearchBot | allowed | OpenAI: ChatGPT search results |
| ChatGPT-User | allowed | OpenAI: fetches pages when a ChatGPT user asks |
| PerplexityBot | allowed | Perplexity: answer-engine index |
| ClaudeBot | partly blocked | Anthropic: Claude model training crawler |
| Google-Extended | allowed | Google: Gemini / AI features opt-out token |

## Prioritised action list for this week

_Written by: built-in rules (no LLM key configured). Numbers above come from the crawler only._

1. **Rewrite the titles to 30-60 characters (main keyword + brand) and add a 70-160 character description that states the benefit and invites the click. For example: http://127.0.0.1:8014/pricing: title too short.**  
   Why: Title and meta description is rated 'fail'. 4 of 7 pages have a title of the right length and a meta description of the right length (5 titles ok, 5 descriptions ok). (metric: title_meta, effort: low)
2. **Add JSON-LD: Organization + WebSite on the home page, Product/SoftwareApplication on product pages and FAQPage where questions are answered. Validate with Google's Rich Results Test. For example: http://127.0.0.1:8014/blog: invalid JSON-LD (invalid JSON: Expecting property name enclosed in double quotes: line 1 column 22 (char 21)).**  
   Why: Structured data (schema.org JSON-LD) is rated 'warn'. 4 of 7 pages have valid JSON-LD structured data (1 broken block(s)). (metric: structured_data, effort: medium)
3. **Fix or remove each broken link, or add a 301 redirect from the old address to the closest live page. For example: http://127.0.0.1:8014/old-page returns HTTP 404 (linked from http://127.0.0.1:8014/).**  
   Why: Broken internal links is rated 'fail'. 3 broken link target(s) out of 11 checked, 3 broken link occurrence(s) in total. (metric: broken_links, effort: low)
4. **Give every page one H1 that states its main topic in plain words, and use H2/H3 in order for sub-sections. For example: http://127.0.0.1:8014/pricing: 1 skipped heading level(s), e.g. H2 followed directly by H4.**  
   Why: Heading structure (H1) is rated 'warn'. 4 of 7 pages have exactly one H1 and a clean heading outline. (metric: headings, effort: low)
5. **Review robots.txt: remove 'Disallow' rules for the AI crawlers you want to be quoted by (at least OAI-SearchBot and PerplexityBot), and keep blocks only where they are a deliberate choice. For example: GPTBot is blocked by robots.txt (OpenAI: trains/improves ChatGPT models).**  
   Why: AI crawler access (robots.txt) is rated 'warn'. 4 of 6 AI crawlers can read the site; restricted: GPTBot, ClaudeBot. (metric: ai_crawler_access, effort: low)

_Note: No LLM configured (set GEMINI_API_KEY or GROQ_API_KEY); actions written by built-in rules._

## Limits of this report

- The crawler reads server-delivered HTML only; content that appears after JavaScript runs is not seen.
- At most 20 pages were fetched; a larger site is sampled, not fully covered.
- Pages blocked by robots.txt were not fetched: http://127.0.0.1:8014/secret.
