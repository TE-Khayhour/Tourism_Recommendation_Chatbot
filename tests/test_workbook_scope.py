import sys
import unittest
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tourism_chatbot.catalogue import Accommodation, Catalogue, CataloguePlace, FoodPlace
from tourism_chatbot.chatbot.destinations import suggest_destinations
from tourism_chatbot.chatbot.engine import TripRequest, interpret_request
from tourism_chatbot.chatbot.scope import validate_scope
from tourism_chatbot.recommendation.trip import recommend_trip


class WorkbookScopeTests(unittest.TestCase):
    def setUp(self):
        self.temple = CataloguePlace(
            "temple", "Ancient Royal Temple", "Siem Reap", "Historical & Cultural", "Temple",
            "A historical temple.", "Old town", None, "Mon–Sun", "https://example.com/tickets", None,
            "08:00–17:00", 0, 37, "Covered by Angkor Pass ($37 1-day).",
            estimated_visit_minutes=60, extra_fee_note="Shared Angkor Pass",
        )
        self.palace = replace(self.temple, attraction_id="palace", name="Royal Palace and Gallery", destination="Phnom Penh")
        self.stay = Accommodation(
            "stay", "River Garden Hotel", "Kampot", "Hotel", "Quiet", "Riverside", 3, "Budget",
            "per_room", 32, 125, "Twin", "Family", False, 4, None, None, "https://example.com/stay", "",
        )
        self.catalogue = Catalogue([self.temple, self.palace], [self.stay], [])
        self.request = TripRequest()

    def submit(self, text):
        scope = validate_scope(self.request, text, self.catalogue)
        reply = scope.answer or interpret_request(self.request, scope.message, self.catalogue.destinations)
        return scope, reply

    def test_same_day_budget_filters_shared_admission_without_an_itinerary(self):
        museum = replace(self.temple, attraction_id="museum", name="History Museum", category="Museum & Memorial",
                         sub_category="Museum", admission_price_foreign_usd=2, ticket_conditions="", extra_fee_note="")
        independent = replace(self.temple, attraction_id="ruins", name="Historic Ruins",
                              admission_price_foreign_usd=10, ticket_conditions="", extra_fee_note="")
        second = replace(self.temple, attraction_id="second", name="Second Temple")
        third = replace(self.temple, attraction_id="third", name="Third Temple")
        self.catalogue = Catalogue([museum, independent, self.temple, second, third], [], [])
        ranker = Mock()
        ranker.rank.side_effect = lambda candidates, *args, **kwargs: list(candidates)

        _, reply = self.submit(
            "Recommend three historical attractions in Siem Reap for an international visitor to visit on the same day, "
            "with a total admission budget of $40. Exclude museums."
        )
        self.assertIsNone(reply)
        self.assertTrue(self.request.same_day_visits)
        self.assertFalse(self.request.wants_plan)
        result = recommend_trip(self.catalogue, ranker, self.request)
        self.assertIsNone(result.plan)
        self.assertEqual(result.attractions, [self.temple, second, third])
        self.assertEqual(result.admission_totals, {"foreign": 37})

        _, reply = self.submit("On different days instead.")
        self.assertIsNone(reply)
        self.assertFalse(self.request.same_day_visits)
        result = recommend_trip(self.catalogue, ranker, self.request)
        self.assertEqual(result.attractions, [independent])
        self.assertEqual(result.admission_totals, {"foreign": 10})

    def test_unsupported_location_preserves_state_and_blocks_implicit_fallback(self):
        self.assertIsNone(self.submit("Recommend three historical attractions in Siem Reap.")[1])
        original = deepcopy(self.request)
        self.assertIn("is not covered", self.submit("What about Kratie?")[1])
        self.assertEqual(self.request, replace(original, uncovered_destination="Kratie"))
        self.assertIn("Kratie", self.submit("Why can't you recommend attractions there?")[1])
        self.assertIn("Which covered destination", self.submit("Only four hours.")[1])
        self.assertEqual(self.request, replace(original, uncovered_destination="Kratie"))
        self.assertIsNone(self.submit("Okay, what about Phnom Penh instead?")[1])
        self.assertEqual(self.request.destination, "Phnom Penh")
        self.assertEqual((self.request.interest, self.request.stops), (original.interest, 3))

    def test_scope_recognizes_a_near_spelling_but_keeps_other_places_uncovered(self):
        self.assertIn("Kratie", self.submit("Recommend attractions in Kratie.")[1])
        self.assertIsNone(self.submit("Recommend attractions in Siem Rep.")[1])
        self.assertEqual(self.request.destination, "Siem Reap")
        self.assertIn("one destination at a time", self.submit("Plan a trip to Siem Reap and Bangkok.")[1])
        self.assertIn("Which destination", self.submit("Only two hours.")[1])

    def test_lowercase_countries_and_cities_do_not_reuse_the_last_destination(self):
        self.assertIsNone(self.submit("Recommend attractions in Siem Reap.")[1])
        for prompt, place in (("find me some places in china", "China"), ("what about beijing", "Beijing"),
                              ("find attractions in hanoi", "Hanoi")):
            with self.subTest(prompt=prompt):
                self.assertIn(f"{place} is not covered", self.submit(prompt)[1])
        self.assertIn("destination “imaginaryland”", self.submit("Recommend attractions in imaginaryland")[1])

    def test_catalogue_count_and_list_use_beaches_instead_of_islands(self):
        beaches = [replace(self.temple, attraction_id=str(i), name=f"Coast {i}",
                           category="Beach & Island", sub_category="Beach & Coastline") for i in range(5)]
        island = replace(self.temple, name="Island Cove", category="Beach & Island", sub_category="Island & Cove")
        self.catalogue.attractions[:] = beaches + [island]
        self.assertIn("lists 5 beach and coastline attractions", self.submit("How many beach attractions in Siem Reap?")[1])
        listing = self.submit("List all beaches in Siem Reap.")[1]
        self.assertEqual(listing.count("• "), 5)
        self.assertNotIn(island.name, listing)
        self.assertIn("lists 6 Beach & Island attractions", self.submit(
            "How many attractions in the Beach & Island category in Siem Reap?"
        )[1])

    def test_province_names_and_romanizations_are_recognized_separately_from_coverage(self):
        for message, name in (
            ("What are the best places to visit in Ratanakiri?", "Ratanakiri"),
            ("Any sights in Kompong Thom?", "Kompong Thom"),
            ("What can I visit in Oddar Mean Chey?", "Oddar Mean Chey"),
        ):
            with self.subTest(message=message):
                self.assertIn(f"{name} is not covered", self.submit(message)[1])
                self.assertIsNone(self.request.destination)
        self.assertIsNone(self.submit("Find attractions in Siemreap.")[1])
        self.assertEqual(self.request.destination, "Siem Reap")

    def test_reservations_use_named_venue_links_without_changing_the_plan(self):
        restaurant = FoodPlace(
            "food", "Riverside Garden Restaurant", "Kampot", "Restaurant", "Khmer", "Menu Ordering",
            "Riverside", "Dinner", False, "", "", "", "", "per_dish", 3, 12, None,
            "https://example.com/restaurant", None, "", "",
        )
        self.catalogue.food.append(restaurant)
        self.assertIsNone(self.submit("Recommend attractions in Siem Reap.")[1])
        before = deepcopy(self.request)
        scope, answer = self.submit("Please reserve a table at Riverside Garden Restaurant.")
        self.assertIn("restaurant reservations", answer)
        self.assertIn(("Website", "https://example.com/restaurant"), scope.links)
        self.assertIn("purchase tickets or passes", self.submit("Could you buy an Angkor Pass for me?")[1])
        self.assertIn("make hotel bookings", self.submit("Arrange a reservation at River Garden Hotel.")[1])
        self.assertEqual(self.request, before)
        self.assertIsNone(self.submit("Find a Khmer restaurant in Kampot.")[1])
        self.assertEqual(self.request.sections, ("food",))
        self.assertIsNone(self.submit("Get me a list of hotels in Kampot.")[1])
        self.assertEqual(self.request.sections, ("accommodations",))

    def test_mixed_request_keeps_supported_location_and_acknowledges_live_limits(self):
        for question, expected in (
            ("Recommend attractions in Siem Reap and tell me whether it will rain tomorrow.", "weather"),
            ("Find a hotel in Kampot and estimate my taxi fare to Phnom Penh.", "transportation fares"),
            ("Find attractions in Phnom Penh and check whether River Garden Hotel has rooms free tonight.",
             "live room availability"),
        ):
            with self.subTest(question=question):
                scope, answer = self.submit(question)
                self.assertIsNone(answer)
                self.assertIn(expected, scope.notice)
                self.assertNotIn(expected, scope.message)
                self.assertNotIn("taxi", scope.message)
        scope, reply = self.submit(
            "I'm an international visitor. Recommend attractions in Kampot and tell me the chance of rain.",
        )
        self.assertIsNone(reply)
        self.assertEqual(self.request.visitor, "foreign")
        self.assertIn("live weather forecasts", scope.notice)

    def test_discovery_uses_workbook_attractions_instead_of_the_active_province(self):
        beach = replace(self.temple, name="Sandy Beach", attraction_id="beach", destination="Kampot",
                        category="Beach & Island", sub_category="Beach")
        self.catalogue.attractions.append(beach)
        self.assertIsNone(self.submit("Recommend temples in Siem Reap.")[1])
        before = deepcopy(self.request)
        scope = validate_scope(self.request, "Where should I go if I enjoy beaches and outdoor activities?", self.catalogue)
        self.assertEqual(scope.discovery, "beaches and outdoor activities")
        ranker = Mock()
        ranker.rank.return_value = [beach]
        answer = suggest_destinations(scope.discovery, self.catalogue, ranker)
        ranker.rank.assert_called_once_with([beach], scope.discovery)
        self.assertIn("Kampot", answer)
        self.assertIn("Sandy Beach", answer)
        self.assertNotIn("Siem Reap", answer)
        self.assertEqual(self.request, before)

    def test_chat_and_coverage_questions_do_not_update_search_preferences(self):
        self.assertIsNone(self.submit("Recommend temples in Siem Reap.")[1])
        self.request.pending_follow_up = "attraction_time"
        before = deepcopy(self.request)
        for message, expected in (
            ("Hello, what can you help me with?", "I can suggest"),
            ("Thank you for your recommendations.", "welcome"),
            ("Thanks again.", "welcome"),
            ("Thank you very much.", "welcome"),
            ("Good evening!", "Hello"),
            ("What destinations does your dataset cover?", "Siem Reap"),
        ):
            with self.subTest(message=message):
                self.assertIn(expected, self.submit(message)[1])
                self.assertEqual(self.request, before)

    def test_unknown_place_differs_from_unspecified_and_live_opening_uses_listed_hours(self):
        self.assertIsNone(self.submit("Recommend attractions in Phnom Penh.")[1])
        before = deepcopy(self.request)
        self.assertIn("couldn’t find “Imaginary Castle”", self.submit("How much does it cost to visit Imaginary Castle in Cambodia?")[1])
        self.assertIn("Which place", self.submit("When does the museum open?")[1])
        self.assertIn("couldn’t find “Mystery Museum”", self.submit("When does Mystery Museum open?")[1])
        answer = self.submit("Is Ancient Royal Temple open right now?")[1]
        self.assertIn("08:00–17:00", answer)
        self.assertIn("can’t confirm real-time opening status", answer)
        self.assertEqual(self.request, before)

    def test_visit_quantities_stay_in_the_itinerary_parser(self):
        for quantity in ("four attractions", "4 attractions", "four historical temples", "4 more stops",
                         "the four tourist attractions", "another four museums"):
            with self.subTest(quantity=quantity):
                self.request = TripRequest()
                scope, reply = self.submit(
                    "Plan a one-day trip in Siem Reap from 8 AM to 5 PM. I am an international "
                    f"visitor with a $40 admission budget and want to visit {quantity}."
                )
                self.assertEqual(scope.answer, "")
                self.assertIsNone(reply)
                self.assertEqual(self.request.stops, 4)
                self.assertEqual(self.request.searches["attractions"].budget, 40)

    def test_numbered_venue_names_still_resolve_as_places(self):
        self.catalogue.attractions.append(replace(self.temple, attraction_id="numbered", name="Four Historical Temples"))
        self.assertIn("Four Historical Temples is in Siem Reap.", self.submit(
            "How much does it cost to visit Four Historical Temples in Siem Reap?"
        )[1])
        self.assertIn("couldn’t find “Seven Lanterns Museum”", self.submit(
            "How much does it cost to visit Seven Lanterns Museum in Siem Reap?"
        )[1])
        self.assertIsNone(self.submit("I want to visit a museum in Siem Reap.")[1])

    def test_opening_time_and_admission_identify_the_requested_venue(self):
        for prompt in (
            "What is the admission fee and opening time for the Golden Lotus Sky Museum in Phnom Penh?",
            "What are the opening times at Golden Lotus Sky Museum in Phnom Penh?",
            "What is the closing time of Golden Lotus Sky Museum in Phnom Penh?",
        ):
            with self.subTest(prompt=prompt):
                scope, reply = self.submit(prompt)
                self.assertIn("Golden Lotus Sky Museum” in the tourism workbook", reply)
                self.assertFalse(scope.links)
        _, reply = self.submit("What is the admission fee and opening time for the Royal Palace in Phnom Penh?")
        self.assertIn("Royal Palace and Gallery is in Phnom Penh.", reply)
        self.assertIn("08:00–17:00", reply)
        self.assertIn("Listed admission", reply)

    def test_international_admission_budget_preserves_interest_and_groups_pass_stops(self):
        other = replace(self.temple, name="Second Ancient Temple", attraction_id="second")
        self.catalogue.attractions.append(other)
        self.assertIsNone(
            self.submit("Plan a two-day trip to Siem Reap. I'm an international visitor interested in ancient temples.")[1],
        )
        self.assertIsNone(self.submit("My international admission budget is $40.")[1])
        self.assertEqual((self.request.interest, self.request.days), ("ancient temples", 2))
        self.assertEqual(self.request.searches["attractions"].budget, 40)
        ranker = Mock()
        ranker.rank.side_effect = lambda candidates, *args, **kwargs: list(candidates)
        result = recommend_trip(self.catalogue, ranker, self.request)
        self.assertEqual(result.admission_totals["foreign"], 37)
        self.assertEqual(sorted(map(len, result.plan)), [0, 2])
        self.assertIsNone(self.submit("What about Phnom Penh instead?")[1])
        self.assertEqual((self.request.interest, self.request.destination), ("ancient temples", "Phnom Penh"))

    def test_direct_place_facts_and_live_questions_leave_search_state_unchanged(self):
        self.assertIsNone(self.submit("Plan a one-day trip with three attractions in Phnom Penh.")[1])
        before = deepcopy(self.request)
        scope, text = self.submit("I'm an international visitor. I want to visit Ancient Royal Temple with a $5 admission budget.")
        self.assertIn("$37 per visitor, above your $5", text)
        self.assertIn("Angkor Pass", text)
        self.assertIn(("View source", "https://example.com/tickets"), scope.links)
        self.assertIn("17:00", self.submit("What time does the Royal Palace close?")[1])
        scope, text = self.submit("Is there a room available at River Garden Hotel tonight?")
        self.assertIn("live room availability", text)
        self.assertIn(("Website", "https://example.com/stay"), scope.links)
        self.assertIn("$32–$125 per room", self.submit("How much does it cost to stay at River Garden Hotel?")[1])
        self.assertIn("exchange rates", self.submit("What is the exchange rate between USD and riel?")[1])
        self.assertIn("Cambodia tourism", self.submit("Teach me how to write Python code.")[1])
        self.assertEqual(self.request, before)

    def test_partial_request_keeps_recommendations_without_transport_as_interest(self):
        scope, reply = self.submit("Recommend attractions and tell me exact transportation and admission costs in Siem Reap.")
        self.assertIsNone(reply)
        self.assertIn("exact transportation fares", scope.notice)
        self.assertEqual((self.request.destination, self.request.interest), ("Siem Reap", ""))

    def test_a_shared_place_prefix_asks_for_clarification(self):
        self.catalogue.attractions.append(replace(
            self.temple, attraction_id="gallery", name="Ancient Royal Gallery", destination="Kampot",
        ))
        scope, text = self.submit("What time does Ancient Royal close?")
        self.assertIn("Which place", text)
        self.assertIn("Ancient Royal Temple", text)
        self.assertIn("Ancient Royal Gallery", text)
        self.assertFalse(scope.links)
        self.assertEqual(self.request, TripRequest())

    def test_unrecorded_fares_are_distinct_from_listed_attraction_charges(self):
        self.assertIn("exact transportation fares", self.submit("How much is a tuk-tuk to the Royal Palace?")[1])
        self.assertIn("does not list that fare", self.submit("What is the boat fare for Ancient Royal Temple?")[1])
        self.catalogue.attractions[0] = replace(self.temple, extra_fee_note="Boat fare $20 per international visitor")
        self.assertIn("Boat fare $20", self.submit("What is the boat fare for Ancient Royal Temple?")[1])

    def test_large_count_reports_eligible_records_instead_of_invalid_count(self):
        self.assertIsNone(self.submit("Recommend 20 attractions in Siem Reap.")[1])
        ranker = Mock()
        ranker.rank.side_effect = lambda candidates, *args, **kwargs: list(candidates)
        result = recommend_trip(self.catalogue, ranker, self.request)
        self.assertEqual(result.attractions, [self.temple])
        self.assertTrue(any("1 of the 20" in note and "1 eligible" in note for note in result.notes))

    def test_independent_search_replaces_conflicting_filters_and_refinement_keeps_them(self):
        self.assertIsNone(self.submit("Find two temples in Siem Reap in four hours under $50 total for international visitors.")[1])
        self.assertIsNone(self.submit("My admission budget is $40.")[1])
        self.assertEqual((self.request.available_minutes, self.request.stops, self.request.kind), (240, 2, "temple"))
        self.assertIsNone(self.submit("Recommend museums in Phnom Penh.")[1])
        self.assertEqual((self.request.available_minutes, self.request.stops, self.request.days), (None, None, None))
        self.assertIsNone(self.request.searches["attractions"].budget)
        self.assertIn("museums", self.request.interest)
        self.assertIsNone(self.submit("Find a hostel in Siem Reap under $10 per bed.")[1])
        self.assertIsNone(self.submit("Find a hotel in Kampot.")[1])
        self.assertIsNone(self.request.searches["accommodations"].budget)
        self.assertFalse(self.request.searches["accommodations"].dorm)


if __name__ == "__main__":
    unittest.main()
