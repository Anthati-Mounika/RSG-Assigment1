"""Overall SEO score = weighted average of the metric scores. No LLM involved."""
from . import config

RATINGS = [(80, "Good"), (50, "Needs work"), (0, "Poor")]


def rating_for(score: int) -> str:
    for floor, label in RATINGS:
        if score >= floor:
            return label
    return "Poor"


def overall_score(metrics) -> dict:
    """Metrics whose score is None (could not be measured) are left out and the
    remaining weights are re-scaled, so an unreadable robots.txt does not count as a zero."""
    scored = [m for m in metrics if m.score is not None]
    weight_sum = sum(m.weight for m in scored)
    if not scored or weight_sum == 0:
        return {"score": None, "rating": "Not available", "metrics_scored": 0,
                "weights": dict(config.WEIGHTS), "formula": _formula()}
    value = sum(m.score * m.weight for m in scored) / weight_sum
    score = int(value + 0.5)
    return {"score": score, "rating": rating_for(score), "metrics_scored": len(scored),
            "weights": dict(config.WEIGHTS), "formula": _formula()}


def _formula() -> str:
    return ("overall = sum(metric_score x weight) / sum(weights of metrics that could be scored); "
            "weights: " + ", ".join(f"{k} {v}" for k, v in config.WEIGHTS.items()))
