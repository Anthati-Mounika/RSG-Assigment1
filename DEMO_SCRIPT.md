# Demo video script (target 3-4 minutes, limit 5)

Record the screen with any recorder (OBS, QuickTime, Win+G). Voice-over optional.

| Time | Show | Say (short) |
|---|---|---|
| 0:00 | Terminal in project folder | "This app crawls a product website and audits its SEO. I chose <site> because <reason from RESULTS.md>." |
| 0:20 | `python -m unittest discover -s tests -t .` | "216 offline tests: valid, invalid and edge cases. Scores never come from the LLM, and a test proves it." |
| 0:45 | `python wsgi.py`, open http://127.0.0.1:8000 | "Simple page that calls the API." |
| 1:00 | Paste your site URL, Pages = 20, click Run audit | "It reads robots.txt, crawls up to 20 pages, checks every internal link." |
| 1:30 | Overall score, then each metric card | "Overall score is a weighted average computed by the crawler. Each metric shows why it matters, how it is measured, and what is good or bad." |
| 2:15 | Open details: title/meta table, broken links table | "Here are title and description lengths per page, and each broken link with the page it was found on." |
| 3:00 | Action list | "The LLM turned the findings into 5 actions. If the LLM fails, built-in rules write them; the page says which." |
| 3:30 | `curl` an invalid URL (`{"url":"ftp://x"}`) | "Invalid requests get a clear JSON error." |
| 3:50 | Close | "Limits: no JavaScript rendering, 50 page cap. See DECISIONS.md." |

Optional offline demo: `python -m demo_site.server` then `ALLOW_PRIVATE_HOSTS=1 python wsgi.py` and audit `http://127.0.0.1:8001`.
