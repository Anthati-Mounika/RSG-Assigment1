"""All tunable numbers live here so a reviewer can find and change them quickly."""
import os

USER_AGENT = "SEOAuditBot/1.0 (marketing SEO audit; respects robots.txt)"
ROBOTS_AGENT = "SEOAuditBot"          # token matched against robots.txt groups

# --- network behaviour -------------------------------------------------------
REQUEST_TIMEOUT = 10                  # seconds per HTTP request
MAX_REDIRECTS = 5
MAX_BODY_BYTES = 2_000_000            # never read more than ~2 MB of one page
CRAWL_DELAY = 0.1                     # polite pause between page fetches (seconds)
AUDIT_TIME_BUDGET = 90                # whole audit must finish inside this many seconds
LINK_CHECK_WORKERS = 6
LINK_CHECK_LIMIT = 150                # max extra (non-crawled) links to status-check

# --- crawl size ----------------------------------------------------------------
DEFAULT_MAX_PAGES = 20
HARD_MAX_PAGES = 50
MAX_CONCURRENT_AUDITS = 2

# --- the two mandatory rules from the brief (inclusive on both ends) ---------------
TITLE_MIN, TITLE_MAX = 30, 60
DESC_MIN, DESC_MAX = 70, 160

# --- AI-search crawlers we check in robots.txt -----------------------------------
AI_BOTS = [
    ("GPTBot", "OpenAI: trains/improves ChatGPT models"),
    ("OAI-SearchBot", "OpenAI: ChatGPT search results"),
    ("ChatGPT-User", "OpenAI: fetches pages when a ChatGPT user asks"),
    ("PerplexityBot", "Perplexity: answer-engine index"),
    ("ClaudeBot", "Anthropic: Claude model training crawler"),
    ("Google-Extended", "Google: Gemini / AI features opt-out token"),
]

# --- structured data thresholds -----------------------------------------------------
SCHEMA_PASS_RATE = 80                 # % of pages with valid JSON-LD to count as "pass"
SCHEMA_WARN_RATE = 40

# --- scoring weights (must add up to 100) --------------------------------------------
WEIGHTS = {
    "title_meta": 25,
    "broken_links": 20,
    "headings": 15,
    "structured_data": 20,
    "ai_crawler_access": 20,
}

# --- action list ------------------------------------------------------------------------
MAX_ACTIONS = 5
LLM_TIMEOUT = 30


def allow_private_hosts() -> bool:
    return os.environ.get("ALLOW_PRIVATE_HOSTS", "").strip().lower() in {"1", "true", "yes"}
