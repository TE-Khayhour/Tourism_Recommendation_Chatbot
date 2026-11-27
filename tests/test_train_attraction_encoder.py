import unittest
from unittest.mock import Mock

import torch

from scripts.evaluate_fine_tuned_attractions import compare_checkpoints, select_checkpoint
from scripts.train_attraction_encoder import (
    MARGIN, cosine_terms, microbatch_groups, reference_losses, synthesize_loss_check,
    triplet_embeddings, triplet_loss,
)


class TripletTrainingTests(unittest.TestCase):
    def test_accumulation_retains_all_53_rows_and_weights_the_short_batch(self):
        examples = list(range(53))
        groups = list(microbatch_groups(examples))
        self.assertEqual(len(groups), 7)
        self.assertEqual([len(group) for group in groups], [2] * 7)
        self.assertEqual([len(batch) for batch in groups[-1]], [4, 1])
        self.assertEqual([row for group in groups for batch in group for row in batch], examples)
        values = torch.arange(48.0, 53.0, requires_grad=True)
        for batch in (values[:4], values[4:]):
            (batch.mean() * (len(batch) / len(values))).backward()
        torch.testing.assert_close(values.grad, torch.full((5,), 1 / 5))

    def test_one_microbatch_uses_every_row(self):
        self.assertEqual(list(microbatch_groups([0, 1, 2])), [[[0, 1, 2]]])
        self.assertEqual(list(microbatch_groups([])), [])

    def test_model_receives_query_positive_negative_in_order(self):
        model = Mock(device=torch.device("cpu"))
        model.tokenize.side_effect = [{"input_ids": torch.tensor([[id_value]])} for id_value in (1, 2, 3)]
        model.side_effect = lambda features: {"sentence_embedding": features["input_ids"]}
        rows = [{"negative": "N", "positive": "P", "query": "Q"}]
        output = triplet_embeddings(model, rows, mixed_precision=False)
        self.assertEqual([call.args[0] for call in model.tokenize.call_args_list], [["Q"], ["P"], ["N"]])
        self.assertEqual([value.item() for value in output], [1.0, 2.0, 3.0])

    def test_cosine_triplet_loss_matches_known_forward_and_backward(self):
        self.assertAlmostEqual(synthesize_loss_check(triplet_loss(torch.nn.Identity())), (1 + MARGIN) / 2)
        query = torch.tensor([[1.0, 1.0]], requires_grad=True)
        embeddings = [query, torch.tensor([[0.0, 1.0]]), torch.tensor([[1.0, 0.0]])]
        positive, negative = cosine_terms(embeddings)
        loss = triplet_loss(torch.nn.Identity()).compute_loss_from_embeddings(embeddings, labels=None)
        torch.testing.assert_close(loss, reference_losses(positive, negative).mean())
        loss.backward()
        self.assertTrue(torch.isfinite(query.grad).all())
        self.assertGreater(query.grad.norm().item(), 0.0)


class CheckpointSelectionTests(unittest.TestCase):
    def test_selection_uses_ndcg_then_recall_then_earlier_raw_epoch(self):
        comparison = {"macro_metrics": {
            "ndcg_at_3": {"mean_by_arm": {"B": 1.0, "C1": 0.9, "C2": 0.9, "C3": 0.8, "E3": 1.0}},
            "recall_at_3": {"mean_by_arm": {"C1": 0.7, "C2": 0.8, "C3": 1.0}},
        }}
        self.assertEqual(select_checkpoint(comparison, [1, 2, 3]), 2)
        comparison["macro_metrics"]["recall_at_3"]["mean_by_arm"]["C1"] = 0.8
        self.assertEqual(select_checkpoint(comparison, [1, 2, 3]), 1)

    def test_common_subset_excludes_queries_unjudged_in_any_epoch(self):
        def scores(value):
            return {"metrics": {"precision_at_3": value, "recall_at_3": 1.0, "ndcg_at_3": 1.0, "hit_rate_at_3": value},
                    "top3_judgment_coverage": {"judged": 3, "total": 3}}

        frozen = {key: {"arms": dict.fromkeys(("A", "B", "D"), scores(0.5))} for key in ("q1", "q2")}
        runs = [
            {"epoch": epoch, "queries": [
                {"query_id": key, "arms": {"C": scores(None if epoch == 2 and key == "q2" else 0.5), "E": scores(0.5)}}
                for key in frozen
            ]} for epoch in (1, 2)
        ]
        common = compare_checkpoints(frozen, runs)["macro_metrics"]
        self.assertEqual(common["precision_at_3"]["query_ids"], ["q1"])
        self.assertEqual(common["ndcg_at_3"]["query_ids"], ["q1", "q2"])


if __name__ == "__main__":
    unittest.main()
