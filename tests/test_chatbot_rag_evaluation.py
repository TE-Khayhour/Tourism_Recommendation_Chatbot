from dataclasses import asdict
import unittest
from unittest.mock import patch

from scripts import evaluate_chatbot_rag as capture
from scripts.grade_chatbot_rag import atomic_facts, body_claims, facet_checks, grade_rag
from tourism_chatbot.catalogue import CataloguePlace


class Phase4ERagTests(unittest.TestCase):
    def test_only_attractions_use_tuned_encoder(self):
        original, tuned, other = object(), object(), object()
        attraction = CataloguePlace("a", "A", "Kep", "", "", "", "", None, "", None, None)
        self.assertEqual(capture.choose_encoder(original, tuned, [attraction]),
                         (tuned, "epoch03_attractions_only"))
        self.assertEqual(capture.choose_encoder(original, tuned, [other]), (original, "original"))
        self.assertEqual(capture.choose_encoder(original, None, [attraction]), (original, "original"))
        with self.assertRaises(ValueError):
            capture.choose_encoder(original, tuned, [attraction, other])

    def test_nested_time_is_assigned_to_only_one_stage(self):
        timer = capture.StageTimer()
        with patch.object(capture, "perf_counter", side_effect=[0.0, 0.1, 0.4, 0.6]):
            with timer.span("interpretation"):
                with timer.span("qwen"):
                    pass
        self.assertAlmostEqual(timer.exclusive["interpretation"], 300)
        self.assertAlmostEqual(timer.exclusive["qwen"], 300)
        self.assertAlmostEqual(sum(timer.exclusive.values()), 600)

    def test_interpretation_only_has_no_context_or_groundedness_score(self):
        result = grade_rag({"facets": []}, {"qwen_calls": [
            {"purpose": "intent_interpretation", "retrieved_snippets": {}},
        ]}, [])
        self.assertIsNone(result["groundedness"]["rate"])
        self.assertIsNone(result["context_relevance"]["rate"])

    def test_visible_selected_fact_and_supplied_context_are_scored_separately(self):
        run = {
            "qwen_calls": [{"purpose": "rag_detail_selection", "record_id": "a",
                           "retrieved_snippets": {"1": "There is a public archive.", "2": "The building is red."}}],
            "selected_evidence": {"a": "There is a public archive."},
            "explanations": [{"record_id": "a", "status": "model_selected"}],
        }
        case = {"facets": [{"source_ids": ["a"], "text_patterns": ["archive"]}]}
        scores = grade_rag(case, run, ["a"])
        self.assertEqual(scores["groundedness"]["rate"], 1.0)
        self.assertEqual(scores["context_relevance"]["rate"], 0.5)
        self.assertIsNone(grade_rag(case, run, [])["groundedness"]["rate"])

    def test_facets_require_visible_evidence_from_each_required_recommendation(self):
        case = {"facets": [{"id": "swim", "required": "Two sites", "source_ids": ["a", "b"],
                            "text_patterns": ["snorkeling"], "minimum_matches": 2}],
                "evidence": {name: {"description": "snorkeling listed"} for name in ("a", "b")}}
        cards = [({"id": "a"}, [{"text": "snorkeling listed"}]), ({"id": "b"}, [{"text": "a sandy beach"}])]
        self.assertEqual(facet_checks(case, cards)[0]["status"], "missing_requested_fact")
        cards[1][1][0]["text"] = "snorkeling listed here too"
        self.assertEqual(facet_checks(case, cards)[0]["status"], "supported_answer")

    def test_unknown_price_disclosure_is_not_counted_as_a_price_claim(self):
        place = CataloguePlace("a", "A", "Kep", "", "", "", "", None, "", None, None)
        run = {"answer_text": "Estimated admission for one Cambodian visitor · unavailable because of missing ticket information.",
               "plan": None, "selected_records": {"attractions": [{"id": "a", **asdict(place)}]}}
        claims, disclosures = body_claims(run, [])
        self.assertEqual(claims, [])
        self.assertEqual(len(disclosures), 1)

    def test_advice_is_excluded_from_checkable_facts(self):
        self.assertEqual(atomic_facts("The museum is open daily. Check current opening hours."), ["The museum is open daily"])


if __name__ == "__main__":
    unittest.main()
