from pathlib import Path
import unittest
from unittest.mock import patch

from scripts import evaluate_final_attractions as final
from scripts.evaluate_attraction_baselines import METRICS, score_query


def arm_metrics(**values):
    return {"metrics": dict.fromkeys(METRICS, 1.0) | values}


class PairedFinalScoringTests(unittest.TestCase):
    def test_macro_subsets_use_all_five_arms_and_exclude_per_metric(self):
        complete = dict.fromkeys(final.METHODS, arm_metrics())
        partial = {**complete, "E": arm_metrics(recall_at_3=None, ndcg_at_3=None)}
        empty_top = {**partial, "C": arm_metrics(precision_at_3=None, hit_rate_at_3=None)}
        rows = [{"query_id": key, "arms": values}
                for key, values in (("all", complete), ("partial", partial), ("unjudged", empty_top))]
        result = final.summarize(rows)
        self.assertEqual(result["precision_at_3"]["query_ids"], ["all", "partial"])
        self.assertEqual(result["ndcg_at_3"]["query_ids"], ["all"])
        self.assertEqual(result["hit_rate_at_3"]["evaluable_query_count"], 2)

    def test_pair_reports_signed_deltas_and_query_win_tie_loss(self):
        expected = {"win": (0.6, 0.3), "tie": (0.2, 0.2), "loss": (0.1, 0.7)}
        rows = [{"query_id": key, "arms": {
            **dict.fromkeys(final.METHODS, arm_metrics()),
            "C": arm_metrics(precision_at_3=left), "B": arm_metrics(precision_at_3=right),
        }} for key, (left, right) in expected.items()]
        result = final.paired_differences(rows, final.summarize(rows))["C_vs_B"]["precision_at_3"]
        self.assertAlmostEqual(result["delta"], -0.1)
        self.assertAlmostEqual(result["absolute_delta"], 0.1)
        self.assertEqual((result["wins"], result["ties"], result["losses"]), (1, 1, 1))

    def test_null_grades_remain_unjudged_and_can_bound_precision_ceiling(self):
        query = {"query_id": "T", "candidate_attraction_ids": ["a", "b", "c"]}
        labels = final.load_test_judgments({"split": "test", "judgments": [
            {"query_id": "T", "attraction_id": id_value, "grade": value}
            for id_value, value in (("a", 2), ("b", 0), ("c", None))
        ]}, [query])
        scores = score_query(query["candidate_attraction_ids"], ["a", "b", "c"], labels["T"])
        self.assertIsNone(labels["T"]["c"])
        self.assertIsNone(scores["metrics"]["precision_at_3"])
        self.assertIsNone(scores["metrics"]["recall_at_3"])
        self.assertEqual(scores["maximum_precision_at_3"], {"exact": None, "lower": 1/3, "upper": 2/3})

    def test_frozen_ranking_rejects_drift_and_annotated_scores(self):
        query = {"query_id": "T", "query_text": "Q", "destination": "Kep", "candidate_attraction_ids": ["a"]}
        ranking = {"ranked": [{"attraction_id": "a"}], "warm_latency_ms": [1] * 10}
        entry = {**query, "arms": {"C": ranking}}
        final.compare_rank_records([query], [entry], ("C",))
        with self.assertRaises(ValueError):
            final.compare_rank_records([query], [{**entry, "query_text": "Changed"}], ("C",))
        ranking["ranked"][0]["grade"] = 1
        with self.assertRaises(ValueError):
            final.compare_rank_records([query], [entry], ("C",))

    def test_scoring_does_not_read_annotations_without_a_valid_ranking_freeze(self):
        out = Path("unused-phase4d-test")
        label_path = Path("untouched-labels.json")
        fake_lock = {"status": "rankings_locked_before_annotation_parse",
                     "annotations_parsed": False,
                     "fine_tuned_rankings": {"path": final.FROZEN, "sha256": "locked"}}
        with patch.object(final, "OUTPUT", out), patch.object(Path, "exists", return_value=False), \
             patch.object(final, "verify_inputs", return_value=({}, {}, None, [], {}, label_path)), \
             patch.object(final.baseline, "read_json", return_value=fake_lock) as read_json, \
             patch.object(final.baseline, "digest", return_value="changed"):
            with self.assertRaises(ValueError):
                final.score()
        read_json.assert_called_once_with(out / final.LOCK)


if __name__ == "__main__":
    unittest.main()
