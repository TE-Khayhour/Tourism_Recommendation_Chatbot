import unittest

from train_expanded import Validation, choose, load_training, model_and_config, pilot, ranking, verify_epoch
from tourism_chatbot.catalogue import load_catalogue


class ExpandedTrainingAdapterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config, _, _, _ = model_and_config()
        cls.catalogue = load_catalogue()

    def test_frozen_datasets_load_without_heldout_paths(self):
        paths = self.config["paths_relative_to_phase5d2"]
        self.assertFalse(any("heldout" in path for path in paths.values()))
        examples = load_training(paths, self.catalogue)
        validation = Validation(paths, self.catalogue)
        self.assertEqual((len(examples), len(validation.queries)), (345, 20))
        self.assertEqual(sum(len(pool) for pool in validation.pools.values()), 292)
        self.assertEqual(sum(None in grades.values() for grades in validation.labels.values()), 2)

    def test_accumulation_and_final_singleton(self):
        groups = list(pilot.microbatch_groups(list(range(345))))
        self.assertEqual((len(groups), sum(len(group) for group in groups)), (44, 87))
        self.assertTrue(all(list(map(len, group)) == [4, 4] for group in groups[:-1]))
        self.assertEqual(groups[-1], [[344]])
        updates = [{"microbatches": list(map(len, group)), "optimizer_step": index,
                    "gradient_l2": 1.0, "tracked_delta_l2": 0.001}
                   for index, group in enumerate(groups, 45)]
        batches = [{"update_weight": len(batch) / sum(map(len, group))} for group in groups for batch in group]
        record = {"optimizer_updates": updates, "batches": batches, "triplets": 345}
        verify_epoch(record, 2)
        record["batches"][-1]["update_weight"] = 0.5
        with self.assertRaisesRegex(ValueError, "weighting"):
            verify_epoch(record, 2)

    def test_hybrid_selection_and_raw_diagnostic_are_separate(self):
        ndcg = dict(G1=0.8, G2=0.9, G3=0.9, F1=0.93, F2=0.9, F3=0.89)
        recall = dict(G1=0.7, G2=0.8, G3=0.81, F1=0.8, F2=0.8, F3=0.8)
        comparison = {"macro_metrics": {"ndcg_at_3": {"mean_by_arm": ndcg}, "recall_at_3": {"mean_by_arm": recall}}}
        self.assertEqual((choose(comparison, "G"), choose(comparison, "F")), (3, 1))
        recall["G3"] = recall["G2"]
        self.assertEqual(choose(comparison, "G"), 2)
        ndcg["G2"] = None
        with self.assertRaises(ValueError):
            choose(comparison, "G")

    def test_missing_grades_preserve_common_metric_policy(self):
        ids = ["a", "b", "c", "d"]
        labels = {"a": 2, "b": 0, "c": 0, "d": None}
        first = ranking.score_query(ids, ids, labels)["metrics"]
        other = ranking.score_query(ids, ["a", "d", "b", "c"], labels)["metrics"]
        self.assertEqual(first, {"precision_at_3": 1 / 3, "recall_at_3": None,
                                 "ndcg_at_3": None, "hit_rate_at_3": 1})
        self.assertTrue(all(value is None for value in other.values()))


if __name__ == "__main__":
    unittest.main()
