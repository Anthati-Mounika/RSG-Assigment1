import unittest

from app import config
from app.metrics.base import MetricResult
from app.scoring import overall_score, rating_for


def metric(mid, score, weight=None):
    return MetricResult(id=mid, name=mid, why_it_matters="w", how_measured="h", good_vs_bad="g",
                        score=score, weight=config.WEIGHTS[mid] if weight is None else weight)


class ScoringTests(unittest.TestCase):
    def all_with(self, score):
        return [metric(k, score) for k in config.WEIGHTS]

    def test_weights_add_up_to_100(self):
        self.assertEqual(sum(config.WEIGHTS.values()), 100)

    def test_all_perfect_is_100(self):
        self.assertEqual(overall_score(self.all_with(100))["score"], 100)

    def test_all_zero_is_0(self):
        self.assertEqual(overall_score(self.all_with(0))["score"], 0)

    def test_weighted_average_is_correct(self):
        ms = [metric("title_meta", 100), metric("broken_links", 0), metric("headings", 0),
              metric("structured_data", 0), metric("ai_crawler_access", 0)]
        self.assertEqual(overall_score(ms)["score"], 25)          # only the 25-weight metric scores

    def test_unscored_metric_is_excluded_and_weights_rescaled(self):
        ms = self.all_with(80)
        ms[-1].score = None
        result = overall_score(ms)
        self.assertEqual(result["score"], 80)                     # not dragged down by a missing metric
        self.assertEqual(result["metrics_scored"], 4)

    def test_nothing_scored_gives_none(self):
        result = overall_score([metric("title_meta", None)])
        self.assertIsNone(result["score"])
        self.assertEqual(result["rating"], "Not available")

    def test_rounding_is_half_up(self):
        ms = [metric("title_meta", 50, 1), metric("broken_links", 51, 1)]     # 50.5
        self.assertEqual(overall_score(ms)["score"], 51)

    def test_rating_bands(self):
        self.assertEqual([rating_for(s) for s in (100, 80, 79, 50, 49, 0)],
                         ["Good", "Good", "Needs work", "Needs work", "Poor", "Poor"])


if __name__ == "__main__":
    unittest.main()
