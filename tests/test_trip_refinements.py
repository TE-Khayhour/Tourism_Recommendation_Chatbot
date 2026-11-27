from copy import deepcopy
from dataclasses import replace
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from test_activity_requests import CatalogueOrder, attraction, food
from tourism_chatbot.catalogue import Accommodation, Catalogue
from tourism_chatbot.chatbot.engine import TripRequest, update_request
from tourism_chatbot.chatbot.trip_summary import ADMISSION_FOLLOWUP, SUMMARY_REQUEST, summarize_admission, summarize_trip
from tourism_chatbot.recommendation.itinerary import schedule_visits
from tourism_chatbot.recommendation.trip import TripResults, recommend_trip


class TripRefinementTests(unittest.TestCase):
    def test_explicit_stay_request_supersedes_pending_admission_and_accepts_currency_forms(self):
        for amount in ("150$", "$150", "USD 150", "150 dollars"):
            with self.subTest(amount=amount):
                request = TripRequest()
                self.assertIn("visitor prices", update_request(request, "Find three temples in Siem Reap under $40."))
                reply = update_request(request, f"find me {amount} accommodation with 2 people for 3 days")
                self.assertIn("entire stay or per night", reply)
                self.assertIn("How many nights", reply)
                self.assertEqual(request.sections, ("accommodations",))
                self.assertEqual(request.destination, "Siem Reap")
                self.assertEqual(request.travellers, 2)
                self.assertIsNone(request.nights)
                self.assertIsNone(request.days)
                self.assertEqual(request.searches["accommodations"].budget, 150)
                self.assertIn("How many nights", update_request(request, "the entire stay"))
                self.assertIsNone(update_request(request, "two nights"))
                self.assertIsNone(update_request(request, "My budget is $120."))
                self.assertEqual(request.nights, 2)
                self.assertEqual((request.searches["accommodations"].budget,
                                  request.searches["accommodations"].stay_budget_basis), (120, "stay"))

    def test_new_food_request_drops_pending_stay_basis(self):
        request = TripRequest()
        question = update_request(request, "I have $100 budget, recommend accommodation in Phnom Penh for three nights.")
        self.assertIn("entire stay or per night", question)
        self.assertIsNone(update_request(request, "Recommend food with a 10$ budget."))
        self.assertEqual(request.sections, ("food",))
        self.assertEqual(request.destination, "Phnom Penh")
        self.assertEqual(request.searches["food"].budget, 10)
        self.assertIsNone(request.searches["accommodations"].budget)

    def test_stay_clarification_can_supply_basis_and_nights_together(self):
        request = TripRequest()
        self.assertIn("How many nights", update_request(
            request, "Find $100 accommodation in Phnom Penh for three days."
        ))
        self.assertIsNone(update_request(request, "The entire stay, two nights."))
        self.assertEqual(request.nights, 2)
        self.assertEqual(request.searches["accommodations"].stay_budget_basis, "stay")

    def test_stay_total_scales_rooms_and_beds_and_retains_unknown_price(self):
        room = Accommodation("room", "Garden Hotel", "Phnom Penh", "Hotel", "", "", None, "Budget",
                             "per_room", 20, 30, "Double", "Family Room", False, 3, None, None, None, "")
        dorm = replace(room, accommodation_id="dorm", name="Garden Hostel", kind="Hostel",
                       price_unit="per_bed", min_price_usd=10, max_price_usd=15, has_dorm=True)
        unknown = replace(room, accommodation_id="unknown", min_price_usd=None, max_price_usd=None)
        expensive = replace(room, accommodation_id="expensive", min_price_usd=40, max_price_usd=45)
        catalogue = Catalogue([], [room, dorm, unknown, expensive], [])
        request = TripRequest()
        self.assertIsNone(update_request(
            request, "Recommend accommodation in Phnom Penh for two people for three nights with a total accommodation budget of $100."
        ))
        result = recommend_trip(catalogue, CatalogueOrder(), request)
        statuses = result.budget_statuses["accommodations"]
        self.assertEqual((statuses[room], statuses[unknown], statuses[expensive]), ("possible", "unknown", "above"))
        self.assertIn("$60–$90", result.stay_estimates[room])
        self.assertIn("$60–$90", result.stay_estimates[dorm])
        request = TripRequest()
        self.assertIsNone(update_request(
            request, "Recommend hostel dorms in Phnom Penh for two people for three nights with $50 per bed for the entire stay."
        ))
        result = recommend_trip(catalogue, CatalogueOrder(), request)
        self.assertEqual(result.accommodations, [dorm])
        self.assertIn("2 beds", result.stay_estimates[dorm])

    def test_group_trip_budget_does_not_become_a_cap_on_every_category(self):
        request = TripRequest()
        self.assertIsNone(update_request(
            request, "Plan a three-day, two-night trip in Phnom Penh for two international visitors "
                     "with a total budget of $250, including attractions, accommodations and food."
        ))
        self.assertEqual((request.days, request.nights, request.travellers, request.visitor), (3, 2, 2, "foreign"))
        self.assertEqual(request.trip_budget, 250)
        self.assertTrue(all(search.budget is None for search in request.searches.values()))
        record = attraction("Museum", admission_price_foreign_usd=8)
        result = recommend_trip(Catalogue([record], [], []), CatalogueOrder(), request)
        self.assertIn("admission for 2 · $16", result.trip_budget_note)
        self.assertIn("$234 remains", result.trip_budget_note)

    def test_cost_followup_prices_the_displayed_places_with_shared_ticket(self):
        temple = attraction("Listed Temple", admission_price_foreign_usd=37,
                            ticket_conditions="Angkor Pass: $37 1-day.", extra_fee_note="Shared Angkor Pass")
        another = replace(temple, attraction_id="another", name="Another Temple")
        query = "how much would it spend for 1 day"
        self.assertTrue(ADMISSION_FOLLOWUP.fullmatch(query))
        answer = summarize_admission(TripRequest(visitor="foreign", travellers=2), TripResults(
            attractions=[temple, another],
        ), query)
        self.assertIn("Listed Temple, Another Temple", answer)
        self.assertIn("per international visitor · $37", answer)
        self.assertIn("2 international visitors · $74", answer)
        flexible = summarize_admission(TripRequest(visitor="foreign"), TripResults(
            attractions=[temple, another], same_day_admission={"foreign": 37},
        ), "How much does it cost?")
        self.assertIn("If visited on one eligible day, estimated admission per international visitor · $37", flexible)

    def test_broad_planning_diversifies_and_prefers_a_listed_dusk_window(self):
        malls = [attraction(f"Mall {i}", category="Market & Shopping", label="Shopping Mall") for i in range(3)]
        alternative = attraction("History Museum", category="Museum & Memorial", label="Museum")
        dusk = attraction("Evening View", description="A dusk spectacle.", category="Nature & Ecotourism",
                          label="Cave", estimated_visit_minutes=30)
        request = TripRequest(days=1, stops=3)
        plan = schedule_visits([*malls, alternative, dusk], request, lambda _: True, highlights=True, preferred=(dusk,))
        self.assertIn(alternative, [visit.place for visit in plan[0]])
        self.assertGreaterEqual(next(visit.start for visit in plan[0] if visit.place == dusk), 16 * 60)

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
        self.assertEqual(result.food_alternatives, [dish])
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
