from copy import deepcopy
from dataclasses import replace
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from test_activity_requests import CatalogueOrder, attraction, food
from tourism_chatbot.catalogue import Catalogue
from tourism_chatbot.chatbot.engine import TripRequest, update_request
from tourism_chatbot.chatbot.trip_summary import SUMMARY_REQUEST, summarize_trip
from tourism_chatbot.recommendation.itinerary import schedule_visits
from tourism_chatbot.recommendation.trip import TripResults, recommend_trip


class TripRefinementTests(unittest.TestCase):
    def test_natural_highlights_are_broad_only_when_no_subject_is_named(self):
        request = TripRequest()
        self.assertIsNone(update_request(request, "It's my first time in Siem Reap and I only have one day. What should I not miss?"))
        self.assertEqual((request.days, request.destination, request.interest, request.highlights), (1, "Siem Reap", "", True))
        request = TripRequest()
        self.assertIsNone(update_request(request, "Plan a one-day trip to Phnom Penh with must-see museums."))
        self.assertIn("museums", request.searches["attractions"].query)
        request = TripRequest()
        self.assertIsNone(update_request(
            request,
            "Plan a two-day sightseeing trip to Phnom Penh for an international visitor with an admission budget of \N{DOLLAR SIGN}40.",
        ))
        self.assertEqual(request.interest, "")
        self.assertEqual(request.searches["attractions"].budget, 40)

    def test_landmark_survives_shorter_routes_in_a_day_and_on_a_shared_budget(self):
        landmark = attraction("Large Landmark", estimated_visit_minutes=180, is_main_attraction=True, popularity_score=100)
        nearby = [attraction(f"Short visit {i}", estimated_visit_minutes=45) for i in range(7)]
        ranked = [landmark, *nearby]
        request = TripRequest(days=1)
        plan = schedule_visits(ranked, request, lambda days: True, highlights=True)
        self.assertIn(landmark, [visit.place for visit in plan[0]])
        self.assertEqual(next(v.end - v.start for v in plan[0] if v.place == landmark), 180)
        request = TripRequest(days=2, admission_total=True)
        plan = schedule_visits(ranked, request, lambda days: 37 * sum(map(bool, days)) <= 40, highlights=True)
        self.assertIn(landmark, [visit.place for visit in plan[0]])
        self.assertEqual(sum(bool(day) for day in plan), 1)
        plan = schedule_visits(ranked, request, lambda days: all(v.place != landmark for day in days for v in day), highlights=True)
        self.assertTrue(any(plan))
        self.assertNotIn(landmark, [v.place for day in plan for v in day])

    def test_food_budget_units_keep_conditional_dishes_out_of_confirmed_matches(self):
        dish = food("Seafood Counter", "10:00–20:00")
        cheap = replace(dish, place_id="cheap", name="Cheaper Counter", min_price_usd=2, max_price_usd=8)
        above = replace(dish, place_id="costly", min_price_usd=10, max_price_usd=15)
        unknown = replace(dish, place_id="unknown", min_price_usd=None, max_price_usd=None)
        for unit, prices in (("person", [cheap, dish]), ("dish", [])):
            with self.subTest(unit=unit):
                request = TripRequest()
                self.assertIsNone(update_request(request, f"Find food in Phnom Penh under \N{DOLLAR SIGN}10 per {unit}."))
                result = recommend_trip(Catalogue([], [], [dish, above, unknown, cheap]), CatalogueOrder(), request)
                self.assertEqual(result.food_alternatives, prices)
                if unit == "person":
                    self.assertEqual(result.food, [])
                    self.assertTrue(any("total cost of a meal" in note for note in result.notes))
                else:
                    self.assertEqual(result.food, [cheap, dish])
                    self.assertEqual(result.budget_statuses["food"], {
                        cheap: "confirmed", dish: "possible", above: "above", unknown: "unknown",
                    })

    def test_unspecified_unit_explains_per_person_assumption_and_can_be_corrected(self):
        dish = food("Dish Counter", "10:00–20:00")
        meal = replace(dish, place_id="meal", price_unit="per_person", max_price_usd=8)
        request = TripRequest()
        self.assertIsNone(update_request(request, "Find food in Phnom Penh under \N{DOLLAR SIGN}10."))
        result = recommend_trip(Catalogue([], [], [dish, meal]), CatalogueOrder(), request)
        self.assertEqual(result.food, [meal])
        self.assertFalse(result.food_alternatives)
        self.assertTrue(any("meal budget per person" in note for note in result.notes))
        self.assertIsNone(update_request(request, "Per dish instead."))
        result = recommend_trip(Catalogue([], [], [dish, meal]), CatalogueOrder(), request)
        self.assertEqual(result.food, [dish])
        self.assertFalse(request.searches["food"].price_unit_assumed)

    def test_party_and_destination_updates_preserve_trip_preferences(self):
        destinations = ("Kampot", "Battambang", "Kep")
        request = TripRequest()
        self.assertIsNone(update_request(request, "Plan a two-day trip to Kampot. I enjoy nature.", destinations))
        original = deepcopy(request)
        self.assertIn("2 travellers", update_request(request, "I'm travelling with another person.", destinations))
        self.assertEqual(request, replace(original, travellers=2))
        self.assertIsNone(update_request(request, "Find accommodation under \N{DOLLAR SIGN}50 per night.", destinations))
        self.assertIsNone(update_request(request, "What about local food?", destinations))
        self.assertIn("Battambang", update_request(
            request, "Actually, let's change the destination to Battambang.", destinations,
        ))
        self.assertEqual((request.destination, request.trip_destination, request.days, request.travellers),
                         ("Battambang", "Battambang", 2, 2))
        self.assertIn("nature", request.interest)
        self.assertEqual(request.searches["accommodations"].budget, 50)
        self.assertTrue(SUMMARY_REQUEST.fullmatch("Can you summarize my trip?"))
        summary = summarize_trip(request, [{
            "destination": "Kampot", "trip_revision": original.trip_revision,
            "sections": ("attractions",), "results": TripResults(attractions=[attraction("Kampot Garden")]),
        }])
        self.assertNotIn("Kampot Garden", summary)
        self.assertEqual(summary.count("Yet to be planned for Battambang"), 3)
        self.assertIn("under USD 50 per night", summary)

    def test_category_specific_destination_keeps_main_trip_and_valid_results(self):
        request = TripRequest()
        destinations = ("Kampot", "Kep")
        self.assertIsNone(update_request(request, "Plan a two-day trip to Kampot.", destinations))
        result = TripResults(attractions=[attraction("Kampot Garden")])
        messages = [{"destination": "Kampot", "trip_revision": request.trip_revision,
                     "sections": ("attractions",), "results": result}]
        self.assertIsNone(update_request(request, "Find accommodation in Kep under \N{DOLLAR SIGN}50 per night.", destinations))
        self.assertEqual((request.destination, request.trip_destination), ("Kep", "Kampot"))
        self.assertIn("Kampot Garden", summarize_trip(request, messages))
        self.assertIsNone(update_request(request, "What about local food?", destinations))
        self.assertEqual(request.destination, "Kampot")
        self.assertIsNone(update_request(request, "What about accommodation again?", destinations))
        self.assertEqual((request.destination, request.trip_destination), ("Kep", "Kampot"))
