"""Chosen metric 2: schema.org structured data (JSON-LD)."""
from collections import Counter

from .. import config
from .base import FAIL, MetricResult, PASS, WARN, pct

ID = "structured_data"
HOME_TYPES = {"organization", "website", "product", "softwareapplication", "webpage", "corporation",
              "localbusiness", "onlinestore", "brand"}


def evaluate(crawl) -> MetricResult:
    pages, types = [], Counter()
    for page in crawl.html_pages:
        valid = [b for b in page.parsed.json_ld if b.valid]
        invalid = [b for b in page.parsed.json_ld if not b.valid]
        found = sorted({t for b in valid for t in b.types})
        types.update(found)
        pages.append({"url": page.url, "has_valid_json_ld": bool(valid), "types": found,
                      "invalid_blocks": [b.error for b in invalid]})

    total = len(pages)
    with_data = sum(1 for p in pages if p["has_valid_json_ld"])
    score = pct(with_data, total)
    home = next((p for p in pages if p["url"] == crawl.final_start_url), pages[0] if pages else None)
    home_ok = bool(home and any(t.lower() in HOME_TYPES for t in home["types"]))
    invalid_total = sum(len(p["invalid_blocks"]) for p in pages)

    if score >= config.SCHEMA_PASS_RATE and home_ok and invalid_total == 0:
        status = PASS
    elif score >= config.SCHEMA_WARN_RATE:
        status = WARN
    else:
        status = FAIL

    top = []
    if home and not home_ok:
        top.append(f"Home page {home['url']} has no Organization / WebSite / Product schema")
    top += [f"{p['url']}: invalid JSON-LD ({p['invalid_blocks'][0]})" for p in pages if p["invalid_blocks"]][:2]
    top += [f"{p['url']}: no structured data" for p in pages
            if not p["has_valid_json_ld"] and not p["invalid_blocks"]][:3]

    return MetricResult(
        id=ID,
        name="Structured data (schema.org JSON-LD)",
        why_it_matters=("Structured data is a machine-readable label that says 'this is a product, a price, an "
                        "FAQ, an organisation'. Google uses it for rich results (stars, prices, FAQs) and AI "
                        "answer engines use it to identify and cite facts correctly, so it directly affects "
                        "how visible and how accurately described the brand is in AI search."),
        how_measured=("On every crawled HTML page we read each <script type=\"application/ld+json\"> block, "
                      "parse it as JSON and collect the schema.org @type values (including @graph). A page "
                      "counts if it has at least one valid block. Score = pages with valid structured data / "
                      "pages checked x 100. The home page must also declare an Organization, WebSite, "
                      "Product or SoftwareApplication type."),
        good_vs_bad=(f"Pass: at least {config.SCHEMA_PASS_RATE}% of pages, the home page has a core type and no "
                     f"block is broken. Warn: {config.SCHEMA_WARN_RATE}-{config.SCHEMA_PASS_RATE - 1}% of pages, or a "
                     f"broken block / missing home-page type. Fail: under {config.SCHEMA_WARN_RATE}%."),
        status=status, score=score,
        summary=(f"{with_data} of {total} pages have valid JSON-LD structured data"
                 f"{'' if not invalid_total else f' ({invalid_total} broken block(s))'}."),
        top_issues=top[:5],
        fix_hint=("Add JSON-LD: Organization + WebSite on the home page, Product/SoftwareApplication on product "
                  "pages and FAQPage where questions are answered. Validate with Google's Rich Results Test."),
        details={"pages_checked": total, "pages_with_valid_json_ld": with_data,
                 "home_page_has_core_type": home_ok, "invalid_blocks": invalid_total,
                 "types_found": dict(types.most_common()), "pages": pages},
    )
