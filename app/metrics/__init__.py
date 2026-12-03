from .. import config
from . import ai_crawler_access, broken_links, headings, structured_data, title_meta

ORDER = [title_meta, broken_links, headings, structured_data, ai_crawler_access]


def evaluate_all(crawl):
    """Run every metric on the crawl result. Pure functions: no network, no LLM."""
    results = []
    for module in ORDER:
        result = module.evaluate(crawl)
        result.weight = config.WEIGHTS[result.id]
        results.append(result)
    return results
