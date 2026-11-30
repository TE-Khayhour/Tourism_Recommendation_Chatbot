import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from evaluate_heldout import CONFIG, METHODS, RANKINGS, baseline, common_metrics, paired, sha, verify_lock


class HeldoutAdapterTests(unittest.TestCase):
    def test_frozen_ranking_lock_rejects_changed_payload(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)
            config = {"heldout_labels_parsed": False}
            (path / CONFIG).write_text(json.dumps(config), encoding="utf-8")
            frozen = path / RANKINGS
            frozen.write_text("original ranks", encoding="utf-8")
            lock = {"status": "rankings_locked_before_annotation_parse", "annotations_parsed": False,
                    "configuration_sha256": sha(path / CONFIG), "rankings_sha256": sha(frozen),
                    "rankings_path": RANKINGS}
            verify_lock(config, lock, config, path)
            frozen.write_text("changed ranks", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "changed"):
                verify_lock(config, lock, config, path)

    def test_common_subsets_intersect_all_seven_arms_per_metric(self):
        def row(key):
            return {"query_id": key, "arms": {arm: {"metrics": dict.fromkeys(baseline.METRICS, 1.0)}
                                              for arm in METHODS}}
        one, two = row("one"), row("two")
        two["arms"]["G"]["metrics"]["ndcg_at_3"] = None
        result = common_metrics([one, two])
        self.assertEqual(result["ndcg_at_3"]["query_ids"], ["one"])
        self.assertEqual(result["precision_at_3"]["query_ids"], ["one", "two"])
        self.assertEqual(set(result["ndcg_at_3"]["mean_by_arm"]), set("ABCDEFG"))

    def test_relative_difference_and_wins_ties_losses(self):
        def row(key, original, expanded):
            return {"query_id": key, "arms": {
                arm: {"metrics": dict.fromkeys(baseline.METRICS, expanded if arm == "F" else original)}
                for arm in METHODS}}
        rows = [row("one", 0.0, 0.5), row("two", 0.75, 0.5), row("three", 0.5, 0.5)]
        result = paired(rows, common_metrics(rows))["F_vs_B"]["ndcg_at_3"]
        self.assertAlmostEqual(result["delta"], 1 / 12)
        self.assertAlmostEqual(result["absolute_delta"], 1 / 12)
        self.assertAlmostEqual(result["relative_delta_percent"], 20)
        self.assertIsNone(result["paired_queries"][0]["relative_delta_percent"])
        self.assertEqual((result["wins"], result["ties"], result["losses"]), (1, 1, 1))

    def test_null_is_unjudged_under_inherited_metrics(self):
        ids = ["a", "b", "c", "d"]
        judgments = {"a": 2, "b": 0, "c": 0, "d": None}
        within = baseline.score_query(ids, ["a", "d", "b", "c"], judgments)
        outside = baseline.score_query(ids, ["a", "b", "c", "d"], judgments)
        self.assertTrue(all(score is None for score in within["metrics"].values()))
        self.assertEqual(outside["metrics"]["precision_at_3"], 1 / 3)
        self.assertIsNone(outside["metrics"]["ndcg_at_3"])
        self.assertEqual(outside["candidate_judgment_coverage"]["judged"], 3)


if __name__ == "__main__":
    unittest.main()
