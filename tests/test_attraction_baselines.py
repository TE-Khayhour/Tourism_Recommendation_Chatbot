import math
import unittest
from unittest.mock import patch

from scripts.evaluate_attraction_baselines import (
    ARMS, check_ranking, paired_metrics, rank_query, score_query,
)
from scripts.finalize_attraction_review import grade_value
from tourism_chatbot.catalogue import CataloguePlace


class AttractionMetricTests(unittest.TestCase):
    def test_binary_and_graded_metrics(self):
        result = score_query(["a", "b", "c"], ["c", "b", "a"], {"a": 2, "b": 1, "c": 0})
        scores = result["metrics"]
        self.assertEqual(scores["precision_at_3"], 2 / 3)
        self.assertEqual(scores["recall_at_3"], 1)
        self.assertEqual(scores["hit_rate_at_3"], 1)
        self.assertAlmostEqual(scores["ndcg_at_3"], (1 / math.log2(3) + 3 / 2) / (3 + 1 / math.log2(3)))
        self.assertEqual(result["maximum_precision_at_3"]["exact"], 2 / 3)

    def test_unjudged_in_top_three_withholds_headline_metrics(self):
        result = score_query(["a", "b", "c"], ["a", "b", "c"], {"a": 1, "b": None})
        self.assertTrue(all(value is None for value in result["metrics"].values()))
        self.assertEqual(result["top3_judgment_coverage"], {"judged": 1, "total": 3, "fraction": 1 / 3})
        self.assertEqual(result["relevant_candidate_count"], {"exact": None, "lower": 1, "upper": 3})
        self.assertEqual(result["maximum_precision_at_3"], {"exact": None, "lower": 1 / 3, "upper": 1})
        self.assertEqual(result["top3_verified_relevant_hits"], 1)

    def test_unjudged_outside_top_three_keeps_precision_and_hit_rate(self):
        result = score_query(["a", "b", "c", "d"], ["a", "b", "c", "d"], {"a": 2, "b": 0, "c": 0, "d": None})
        self.assertEqual(result["metrics"], {
            "precision_at_3": 1 / 3, "hit_rate_at_3": 1, "recall_at_3": None, "ndcg_at_3": None,
        })
        self.assertEqual(result["candidate_judgment_coverage"]["fraction"], 0.75)

    def test_ceiling_is_exact_when_at_least_three_relevant_already_judged(self):
        result = score_query(["a", "b", "c", "d"], ["a", "b", "c", "d"], {"a": 2, "b": 1, "c": 1})
        self.assertIsNone(result["relevant_candidate_count"]["exact"])
        self.assertEqual(result["maximum_precision_at_3"], {"exact": 1, "lower": 1, "upper": 1})

    def test_empty_results_have_zero_hits_and_no_returned_coverage_denominator(self):
        result = score_query(["a"], [], {"a": 2})
        self.assertEqual(result["metrics"], dict.fromkeys(result["metrics"], 0))
        self.assertEqual(result["top3_judgment_coverage"], {"judged": 0, "total": 0, "fraction": None})

    def test_fewer_than_three_results_keep_fixed_precision_denominator(self):
        result = score_query(["a", "b"], ["a"], {"a": 1, "b": 2})
        self.assertEqual(result["metrics"]["precision_at_3"], 1 / 3)
        self.assertEqual(result["metrics"]["recall_at_3"], 1 / 2)
        self.assertEqual(result["metrics"]["hit_rate_at_3"], 1)
        self.assertEqual(result["top3_judgment_coverage"]["fraction"], 1)
        self.assertEqual(result["maximum_precision_at_3"]["exact"], 2 / 3)

    def test_zero_relevant_candidates_yield_miss_and_undefined_recall_and_ndcg(self):
        for candidates, ranked, grades in [(["a"], ["a"], {"a": 0}), ([], [], {})]:
            with self.subTest(candidates=candidates):
                result = score_query(candidates, ranked, grades)
                self.assertEqual(result["metrics"], {
                    "precision_at_3": 0, "hit_rate_at_3": 0, "recall_at_3": None, "ndcg_at_3": None,
                })
                self.assertEqual(result["maximum_precision_at_3"]["exact"], 0)
                self.assertEqual(result["unavailable_reasons"]["recall_at_3"], "zero_relevant_candidates")

    def test_invalid_or_duplicate_ranks_and_unexpected_grade_fail(self):
        for ranked, grades in [(["outside"], {}), (["a", "a"], {}), (["a"], {"a": True})]:
            with self.subTest(ranked=ranked, grades=grades), self.assertRaises(ValueError):
                score_query(["a"], ranked, grades)

    def test_paired_summary_uses_same_query_subset_across_arms_per_metric(self):
        judged = score_query(["a", "b"], ["a", "b"], {"a": 1, "b": 0})
        unjudged = score_query(["a", "b"], ["b"], {"a": 1, "b": None})
        rows = [
            {"query_id": "all", "arms": dict.fromkeys(ARMS, judged)},
            {"query_id": "partial", "arms": {"A": judged, "B": judged, "D": unjudged}},
        ]
        summary = paired_metrics(rows)
        self.assertEqual(summary["precision_at_3"]["query_ids"], ["all"])
        self.assertEqual(summary["precision_at_3"]["mean_by_arm"], dict.fromkeys(ARMS, 1 / 3))
        self.assertEqual(summary["recall_at_3"]["evaluable_query_count"], 1)

    def test_workbook_blank_is_null_and_never_grade_zero(self):
        self.assertIsNone(grade_value("Blank"))
        self.assertIsNone(grade_value(None))
        self.assertEqual(grade_value(0), 0)
        with self.assertRaises(ValueError):
            grade_value("unknown")


class CandidatePoolTests(unittest.TestCase):
    def test_check_ranking_rejects_omissions_and_replacements(self):
        for ids in [("a",), ("a", "a"), ("a", "outside")]:
            with self.subTest(ids=ids), self.assertRaises(ValueError):
                check_ranking(["a", "b"], [{"attraction_id": key} for key in ids])

    def test_all_arms_rank_the_same_pool_when_hybrid_prioritizes_evidence(self):
        places = [
            CataloguePlace("a", "Town hall", "Kep", "Landmark & Monument", "Landmark", "Architecture",
                           "", None, "", None, None),
            CataloguePlace("b", "Sandy Beach", "Kep", "Beach & Island", "Beach & Coastline",
                           "Swimming is popular here.", "", None, "", None, None),
        ]
        query = {"query_id": "sample", "query_text": "Which beaches in Kep would be good for swimming?",
                 "destination": "Kep", "candidate_attraction_ids": ["a", "b"]}
        with patch("scripts.evaluate_attraction_baselines.cosine_rank", return_value=(places, {
            places[0]: 0.9, places[1]: 0.2,
        })):
            arms = rank_query(query, places, places, ("Kep",), None)
        for arm in ARMS:
            self.assertEqual({p["attraction_id"] for p in arms[arm]["ranked"]}, {"a", "b"})
        self.assertEqual([p["attraction_id"] for p in arms["B"]["ranked"]], ["a", "b"])
        self.assertEqual([p["attraction_id"] for p in arms["D"]["ranked"]], ["b", "a"])
        self.assertEqual(arms["D"]["ranked"][0]["evidence_partition"], "supported")


if __name__ == "__main__":
    unittest.main()
