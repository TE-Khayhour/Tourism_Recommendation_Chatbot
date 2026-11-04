import sys
import unittest
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from tourism_chatbot.schemas import UserPreferences
from tourism_chatbot.demo import load_demo_catalogue, DEMO_TICKET_CATEGORY
from tourism_chatbot.recommendation.filters import filter_attractions
from tourism_chatbot.recommendation.baseline import rank_by_interest
from tourism_chatbot.service import recommend_demo


class RecommendationTests(unittest.TestCase):
    def setUp(self):
        self.preferences = UserPreferences("Phnom Penh", ["history", "culture"], 5, 60)

    def test_constraints_and_exact_boundaries(self):
        result = recommend_demo(self.preferences)
        self.assertTrue(result.is_demo)
        self.assertEqual(result.method, "category_matching")
        self.assertEqual(result.recommendations[0].name, "Demo History Museum")
        for item in result.recommendations:
            self.assertEqual(item.destination, "Phnom Penh")
            self.assertLessEqual(item.admission_cost, 5)
            self.assertLessEqual(item.estimated_visit_minutes, 60)
        self.assertEqual(result.recommendations[0].score, 2)

    def test_free_empty_and_unknown(self):
        free = recommend_demo(replace(self.preferences, admission_budget_usd=0))
        self.assertEqual([item.name for item in free.recommendations], ["Demo Nature Garden"])
        self.assertIn("No direct interest match", free.recommendations[0].explanation)
        self.assertEqual(recommend_demo(replace(self.preferences, available_time_minutes=1)).recommendations, [])
        self.assertEqual(recommend_demo(replace(self.preferences, destination="Unknown area")).recommendations, [])

    def test_invalid_facts_currencies_and_ticket_categories(self):
        item = load_demo_catalogue()[0]
        invalid = [replace(item, **change) for change in (
            {"admission_cost": None}, {"admission_cost": -1}, {"admission_cost": float("nan")},
            {"estimated_visit_minutes": None}, {"estimated_visit_minutes": 0},
            {"currency": "KHR"}, {"ticket_category": "International adult"},
        )]
        self.assertEqual(filter_attractions(invalid, self.preferences, ticket_category=DEMO_TICKET_CATEGORY), [])

    def test_ties_are_stable_and_interests_are_unique(self):
        item = load_demo_catalogue()[0]
        candidates = [replace(item, attraction_id=value) for value in ("D", "B", "A", "C")]
        preferences = replace(self.preferences, interests=["history", "History", "culture"])
        ranked = rank_by_interest(candidates, preferences)
        self.assertEqual([item.attraction_id for item in ranked], ["A", "B", "C"])
        self.assertEqual([item.score for item in ranked], [2, 2, 2])
        self.assertEqual(ranked, rank_by_interest(list(reversed(candidates)), preferences))

    def test_incomplete_or_invalid_preferences_rejected(self):
        for preferences in (UserPreferences(), replace(self.preferences, admission_budget_usd=-1),
                            replace(self.preferences, available_time_minutes=float("inf"))):
            with self.assertRaises(ValueError):
                recommend_demo(preferences)

    def test_each_supported_destination_has_demo_results(self):
        for destination in ("Phnom Penh", "Siem Reap", "Kampot", "Kep"):
            result = recommend_demo(replace(self.preferences, destination=destination))
            self.assertTrue(result.recommendations)
            self.assertTrue(all(item.destination == destination for item in result.recommendations))
