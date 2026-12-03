# DECISIONS

## Assumptions I made, and why
1. **Length rules are inclusive** (title 30-60, description 70-160). The brief gives ranges; every SEO tool I checked treats them as inclusive. Tested at 29/30/60/61 and 69/70/160/161.
2. **Length = characters after collapsing whitespace**, not pixels. Google cuts titles by pixel width, but the brief says characters and pixels need font metrics. Listed as a limit.
3. **"Internal link" = same host, ignoring a leading `www.` and http vs https.** `blog.example.com` is treated as external. A marketer would likely count it as theirs; I chose the stricter, predictable rule.
4. **"Broken" = final HTTP status 4xx or 5xx after following redirects.** A HEAD that fails is retried with GET first, because many servers answer HEAD wrongly. A timeout is *not* an HTTP status, so it is shown as "unverified", not broken.
5. **Crawl scope: 20 pages by default (max 50), HTML only, no JavaScript, 90 s budget.** The brief gives no size. This keeps an audit under about a minute and polite to the site.
6. **The crawler obeys robots.txt** for its own user agent and never requests blocked URLs. Consequence: a site that blocks all bots cannot be audited (clear error returned).
7. **Overall score = weighted average of metric scores** (title/meta 25, broken links 20, headings 15, structured data 20, AI access 20). Weights are my judgement: search snippets and AI visibility drive most discovery.
8. **Metric scores are 0-100 with partial credit.** The brief defines pass/fail only for the two mandatory metrics; a score needs a number, so I added one (e.g. share of pages passing).
9. A bare domain (`example.com`) is accepted and upgraded to https. Redirects are followed; the final page is the one audited.

## Unclear or missing in the brief, and how I resolved it
* "Top 5 metrics" but "three are your choice": read as 2 mandatory + 3 chosen = 5.
* No formula for the overall score, no crawl limit, no definition of "internal": see 3, 5, 7.
* Pass rules for my three metrics are mine (written in each metric's `good_vs_bad`).
* Is blocking AI crawlers a defect? It can be a deliberate business choice, so it scores **warn** and the text says "decide on purpose".
* "Metric values must come from the crawler, never the LLM": the LLM runs last, receives only findings, and a test proves scores are identical with no LLM, a good LLM and a lying LLM.
* Product website: see RESULTS.md. The build environment had no internet, so the bundled sample is from the demo site until regenerated.

## The three choices I would most want to revisit
1. **The weights (25/20/15/20/20).** Judgement, not data. With real analytics (which pages bring revenue) I would weight by page importance, not equally per page.
2. **No JavaScript rendering plus a page cap.** Single-page-app sites will look empty. A headless browser (Playwright) and sitemap.xml seeding would give a more honest picture.
3. **Strict rules for headings and AI access.** Google says several H1s are acceptable, and some brands block AI training bots on purpose. I chose "exactly one H1" and "all bots allowed = pass" as clear, explainable defaults; a marketer may want them configurable.
