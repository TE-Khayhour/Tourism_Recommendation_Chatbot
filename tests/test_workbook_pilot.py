import sys
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tourism_chatbot.catalogue import Accommodation, Catalogue, CataloguePlace, FoodPlace
from tourism_chatbot.chatbot.explanations import explain_place
from tourism_chatbot.chatbot.engine import (
    PlaceSearch, TripRequest, arrange_days, interpret_request, optional_follow_up, select_places, update_request,
)
from tourism_chatbot.recommendation.itinerary import (
    ScheduledVisit, _prioritize_days, lunch_break, opening_days, opening_hours, scheduled_lunch,
)
from tourism_chatbot.recommendation.semantic import matches_kind
from tourism_chatbot.recommendation.trip import admission_total, budget_status, recommend_trip, shared_ticket_notes


def place(name, longitude):
    return CataloguePlace(
        name, name, "Siem Reap", "Historical & Cultural", "", "Historic place.",
        "", (13.4, longitude), "", None, None,
    )


class WorkbookPilotTests(unittest.TestCase):
    def test_general_places_prioritize_main_attractions_without_burying_specific_matches(self):
        destination = {"destination": "Phnom Penh"}
        regular = replace(place("Local Museum", 104), **destination)
        main = replace(place("Royal Palace", 104), is_main_attraction=True, **destination)
        catalogue = Catalogue([regular, main], [], [])
        ranker = Mock()
        ranker.rank.side_effect = lambda candidates, *args, **kwargs: list(candidates)

        for prompt in (
            "recommend me places in phnom",
            "recommend me some attractions in phnom penh",
            "Can you recommend a few places to visit in Phnom Penh?",
            "What are some attractions in Phnom Penh?",
            "What can I see in Phnom Penh?",
        ):
            with self.subTest(prompt=prompt):
                request = TripRequest()
                self.assertIsNone(update_request(request, prompt, catalogue.destinations))
                self.assertEqual(request.destination, "Phnom Penh")
                self.assertEqual(recommend_trip(catalogue, ranker, request).attractions, [main, regular])

        self.assertIsNone(update_request(request, "Can you recommend some museums?", catalogue.destinations))
        self.assertEqual(recommend_trip(catalogue, ranker, request).attractions, [regular])
        self.assertIsNone(update_request(request, "What are some attractions for kids?", catalogue.destinations))
        self.assertIn("kids", request.interest)
        self.assertEqual(recommend_trip(catalogue, ranker, request).attractions, [regular, main])

    def test_request_keeps_interest_while_asking_for_the_destination(self):
        request = TripRequest()
        self.assertIn("Which destination", update_request(request, "I want museums about history."))
        self.assertIsNone(update_request(request, "Phnom Penh"))
        self.assertEqual(request.destination, "Phnom Penh")
        self.assertIn("museums", request.interest)
        self.assertEqual(len(select_places(request, [place(str(i), 104) for i in range(5)])), 3)

    def test_typed_attraction_search_ranks_by_requested_topic(self):
        museum = replace(place("Specialist Museum", 104), destination="Phnom Penh")
        palace = replace(place("Royal Palace", 104), destination="Phnom Penh", is_main_attraction=True)
        catalogue = Catalogue([palace, museum], [], [])
        ranker = Mock()
        ranker.rank.return_value = [museum]
        request = TripRequest()
        self.assertIsNone(update_request(request, "Find museums about Cambodian history in Phnom Penh"))
        self.assertEqual(recommend_trip(catalogue, ranker, request).attractions, [museum])
        ranker.rank.assert_called_once_with([museum], "Cambodian history", highlights=False)

    def test_plan_honors_count_and_pairs_the_closest_stops(self):
        request = TripRequest()
        self.assertIsNone(update_request(request, "Plan three days in Siem Reap with four temples."))
        self.assertEqual((request.days, request.stops, request.kind), (3, 4, "temple"))
        angkor = place("Angkor Wat", 103.87)
        distant = place("Distant Temple", 104.1)
        nearby = place("Nearby Temple", 103.88)
        fourth = place("Fourth Temple", 103.98)
        fifth = place("Fifth Temple", 103.99)
        ranked = [angkor, distant, nearby, fourth, fifth]
        days = arrange_days(select_places(request, ranked), request.days)
        self.assertEqual(days, [[angkor, nearby], [distant], [fourth]])
        self.assertTrue(matches_kind(angkor, "temple"))

    def test_light_last_day_and_invalid_count(self):
        request = TripRequest()
        self.assertIn("between", update_request(request, "Plan -1 days in Siem Reap with temples."))
        self.assertIsNone(request.destination)
        self.assertIsNone(update_request(request, "Plan 3 days in Siem Reap with temples, keep the last day light."))
        ranked = [place(str(i), 104 + i / 100) for i in range(8)]
        self.assertEqual(
            [len(day) for day in arrange_days(select_places(request, ranked), request.days, request.light_last_day)],
            [2, 2, 1],
        )

    def test_rag_uses_selected_records_and_skips_unsupported_price_claims(self):
        generator = Mock()
        generator.generate.return_value = "Nearby Temple costs $5."
        self.assertEqual(explain_place(generator, "old temples", place("Nearby Temple", 103.88)), "")
        _, context = generator.generate.call_args.args
        self.assertIn("Nearby Temple", context)
        self.assertIn("Historic place.", context)
        self.assertIn("old temples", context)
        generator.generate.return_value = "1"
        self.assertEqual(
            explain_place(generator, "old temples", place("Nearby Temple", 103.88)),
            "Nearby Temple · Historic place.",
        )

    def test_mixed_request_keeps_budgets_and_filters_with_each_category(self):
        request = TripRequest()
        self.assertIsNone(update_request(
            request,
            "Plan 2 days in Kampot with 3 attractions, a 3-star hotel under $50 per room, and vegan dinner under $6 per dish.",
            ("Kampot", "Kep"),
        ))
        self.assertEqual(request.sections, ("attractions", "accommodations", "food"))
        self.assertEqual((request.destination, request.days, request.stops), ("Kampot", 2, 3))
        stay, food = request.searches["accommodations"], request.searches["food"]
        self.assertEqual((stay.stars, stay.budget, stay.price_unit), (3, 50, "room"))
        self.assertEqual((food.vegan, food.meal, food.budget, food.price_unit), (True, "dinner", 6, "dish"))

    def test_prices_and_districts_filter_before_ranking(self):
        waterfall = replace(place("Example Waterfall", 104), district="Central", admission_price_foreign_usd=0)
        unknown = replace(waterfall, attraction_id="unknown", admission_price_foreign_usd=None)
        hostel = Accommodation(
            accommodation_id="hostel", name="Example Hostel", destination="Siem Reap", kind="Hostel",
            environment="", area="", star_class=None, price_tier="Budget", price_unit="per_bed_min_per_room_max",
            min_price_usd=7, max_price_usd=35, entry_room_type="Dorm", top_room_type="Private room",
            has_dorm=True, max_guests=3, popularity_score=50, map_url=None, website_url=None, date_checked="",
        )
        food = FoodPlace(
            place_id="food", name="Example Restaurant", destination="Siem Reap", kind="Restaurant",
            cuisine="Khmer", dining_style="", environment="", meals="Dinner", vegan_friendly=True,
            district="Central", area="", opening_hours="", open_days="", price_unit="per_dish",
            min_price_usd=3, max_price_usd=8, map_url=None, website_url=None, source_url=None,
            verification_status="", date_checked="",
        )
        other_food = replace(food, place_id="far", district="Other")
        catalogue = Catalogue([unknown, waterfall], [hostel], [other_food, food])
        ranker = Mock()
        ranker.rank.side_effect = lambda candidates, *args, **kwargs: list(candidates)
        request = TripRequest()
        self.assertIsNone(update_request(
            request, "Free attractions for international visitors, hostel under $10 per bed, and vegan dinner in Siem Reap",
        ))
        result = recommend_trip(catalogue, ranker, request)
        self.assertEqual(result.attractions, [waterfall])
        self.assertEqual(result.accommodations, [hostel])
        self.assertEqual(result.food, [food, other_food])
        self.assertTrue(result.notes)
        self.assertIsNone(update_request(request, "hostel under $10 per room instead"))
        self.assertEqual(recommend_trip(catalogue, ranker, request).empty, ["accommodations"])

    def test_shared_pass_note_lists_covered_places_once(self):
        first = replace(
            place("Angkor Wat", 103.87), admission_price_foreign_usd=37,
            ticket_conditions="Covered by Angkor Pass ($37 1-day / $62 3-day / $72 7-day).",
            extra_fee_note="Shared Angkor Pass",
        )
        second = replace(first, attraction_id="bayon", name="Bayon")
        notes = shared_ticket_notes([first, second], "foreign")
        self.assertEqual(len(notes), 1)
        self.assertIn("Angkor Wat, Bayon", notes[0])
        self.assertEqual(notes[0].count("$37"), 1)

    def test_admission_category_reply_keeps_attraction_interest(self):
        request = TripRequest()
        self.assertIn("visitor", update_request(request, "Museums under $6 admission in Phnom Penh"))
        self.assertIsNone(update_request(request, "I'm Cambodian"))
        self.assertEqual(request.visitor, "local")
        self.assertIn("Museums", request.interest)

    def test_budget_with_thousands_separator_keeps_full_amount(self):
        request = TripRequest()
        self.assertIsNone(update_request(request, "Hotels in Siem Reap under $1,200 per room."))
        self.assertEqual(request.searches["accommodations"].budget, 1200)

    def test_counted_attraction_request_keeps_budget_and_results_with_attractions(self):
        for prior_turns in (
            (),
            (
                "Find museums about Cambodian history in Phnom Penh",
                "Find accommodations around $50 in Phnom Penh",
            ),
        ):
            with self.subTest(prior_turns=prior_turns):
                request = TripRequest()
                for turn in prior_turns:
                    self.assertIsNone(update_request(request, turn))
                clarification = update_request(
                    request, "recommend 6 attractions in 1 days in phnom penh, my budget around $100",
                )
                self.assertIn("for all selected stops", clarification)
                self.assertEqual(request.sections, ("attractions",))
                self.assertEqual((request.days, request.stops, request.kind), (1, 6, ""))
                self.assertEqual(request.searches["attractions"].budget, 100)
                self.assertTrue(request.admission_total)
                self.assertEqual(request.searches["attractions"].query, "")
                self.assertIsNone(update_request(request, "International visitors"))
                self.assertEqual(request.sections, ("attractions",))
                self.assertEqual((request.days, request.stops, request.visitor), (1, 6, "foreign"))
                if prior_turns:
                    self.assertEqual(request.searches["accommodations"].budget, 50)

    def test_scheduled_stops_respect_shared_budget_visit_window_and_open_days(self):
        first = replace(
            place("A museum", 104), open_days="Mon–Fri", opening_hours="08:00–10:00, 14:00–17:00",
            estimated_visit_minutes=50, admission_price_foreign_usd=7,
        )
        second = replace(first, attraction_id="b", name="B museum", opening_hours="09:00–12:00")
        third = replace(second, attraction_id="c", name="C museum", admission_price_foreign_usd=3)
        closed = replace(third, attraction_id="d", name="D museum", open_days="Sat–Sun")
        unknown = replace(third, attraction_id="e", name="E museum", estimated_visit_minutes=None)
        catalogue = Catalogue([first, second, third, closed, unknown], [], [])
        ranker = Mock()
        ranker.rank.side_effect = lambda candidates, *args, **kwargs: list(candidates)
        request = TripRequest()
        self.assertIsNone(update_request(
            request, "Find two museums in Siem Reap on Monday 09:00 to 11:00 with $10 for international visitors.",
        ))
        result = recommend_trip(catalogue, ranker, request)
        self.assertEqual(result.candidates["attractions"], [first, second, third])
        self.assertEqual(result.attractions, [first, third])
        self.assertEqual(result.admission_totals, {"foreign": 10})
        self.assertEqual([(visit.start, visit.end) for visit in result.plan[0]], [(540, 590), (610, 660)])
        self.assertIsNone(update_request(request, "Only one hour instead."))
        self.assertEqual(request.searches["attractions"].budget, 10)
        self.assertEqual(recommend_trip(catalogue, ranker, request).attractions, [first])

    def test_pass_costs_use_the_scheduled_days_and_keep_unknown_distinct(self):
        first = replace(
            place("Angkor Wat", 103.87), admission_price_foreign_usd=37,
            ticket_conditions="Covered by Angkor Pass ($37 1-day / $62 3-day / $72 7-day).",
            extra_fee_note="Shared Angkor Pass",
        )
        second = replace(first, attraction_id="bayon", name="Bayon")
        standalone = replace(first, attraction_id="optional", admission_price_foreign_usd=5, extra_fee_note="Angkor Pass or standalone")
        self.assertEqual(admission_total([[first, second, standalone]], "foreign"), 37)
        self.assertEqual(admission_total([[first], [second]], "foreign"), 62)
        self.assertEqual(admission_total([[standalone]], "foreign"), 5)
        self.assertIsNone(admission_total([[first]], "local"))
        self.assertEqual(opening_days("Mon, Wed–Thu, Sat"), {0, 2, 3, 5})
        self.assertEqual(opening_hours("17:00–05:00"), ((1020, 300),))

    def test_counted_food_and_stay_followups_preserve_category_constraints(self):
        request = TripRequest()
        self.assertIsNone(update_request(
            request, "Find two vegetarian-friendly restaurants and one hotel under $30 in Siem Reap.",
        ))
        self.assertEqual(request.sections, ("food", "accommodations"))
        self.assertTrue(request.searches["food"].vegetarian)
        self.assertEqual(request.searches["food"].count, 2)
        self.assertEqual(request.searches["accommodations"].count, 1)
        self.assertIsNone(update_request(request, "Find hotels under $25 instead."))
        self.assertIsNone(update_request(request, "Under $18 instead."))
        self.assertEqual(request.searches["accommodations"].kind, "hotel")
        self.assertEqual(request.searches["accommodations"].budget, 18)
        self.assertTrue(request.searches["accommodations"].strict_budget)

    def test_highlights_use_popularity_and_diversify_categories(self):
        records = [
            replace(place("Low-ranked museum", 104), category="Museum", is_main_attraction=True, popularity_score=50),
            replace(place("Leading museum", 104), category="Museum", is_main_attraction=True, popularity_score=99),
            replace(place("Another museum", 104), category="Museum", is_main_attraction=True, popularity_score=96),
            replace(place("Distinct landmark", 104), category="Landmark", is_main_attraction=True, popularity_score=94),
        ]
        ranker = Mock()
        ranker.rank.side_effect = lambda candidates, *args, **kwargs: list(candidates)
        request = TripRequest()
        self.assertIsNone(update_request(request, "What are the must-visit attractions in Siem Reap?"))
        self.assertTrue(request.highlights)
        result = recommend_trip(Catalogue(records, [], []), ranker, request)
        self.assertEqual(result.attractions[:2], [records[1], records[3]])

    def test_budget_statuses_use_both_endpoints_and_respect_strict_caps(self):
        search = PlaceSearch(budget=10)
        self.assertEqual(budget_status(4, 10, search), "confirmed")
        self.assertEqual(budget_status(4, 10, replace(search, strict_budget=True)), "possible")
        self.assertEqual(budget_status(4, None, search), "possible")
        self.assertEqual(budget_status(11, None, search), "above")
        self.assertEqual(budget_status(None, 11, search), "unknown")
        self.assertEqual(budget_status(None, None, search), "unknown")
        self.assertEqual(budget_status(0, 0, replace(search, budget=0)), "confirmed")

    def test_combined_budget_keeps_its_own_scope_and_nightly_prices_keep_room_unit(self):
        request = TripRequest()
        self.assertIsNone(update_request(
            request, "Plan a two-day trip to Kampot including attractions, accommodation, and restaurants with a budget of $150.",
            ("Kampot", "Siem Reap"),
        ))
        self.assertEqual((request.days, request.trip_budget), (2, 150))
        self.assertEqual(request.sections, ("attractions", "accommodations", "food"))
        self.assertTrue(all(search.budget is None for search in request.searches.values()))
        ranker = Mock()
        ranker.rank.return_value = []
        result = recommend_trip(Catalogue([], [], []), ranker, request)
        self.assertIn("combined estimate is unavailable", result.trip_budget_note)
        self.assertIsNone(update_request(request, "Find me a private hotel room in Siem Reap for under $30 per night."))
        self.assertIsNone(request.trip_budget)
        search = request.searches["accommodations"]
        self.assertEqual((search.price_unit, search.nightly_budget, search.budget), ("room", True, 30))

    def test_full_day_reserves_lunch_and_buffers_longer_transfers(self):
        first = replace(
            place("First attraction", 104), open_days="Mon–Sun", opening_hours="09:00–18:00",
            estimated_visit_minutes=150,
        )
        second = replace(first, attraction_id="second", name="Second attraction", coordinates=(13.4, 104.09))
        ranker = Mock()
        ranker.rank.side_effect = lambda candidates, *args, **kwargs: list(candidates)
        request = TripRequest()
        self.assertIsNone(update_request(request, "Recommend two attractions in Siem Reap for one day."))
        result = recommend_trip(Catalogue([first, second], [], []), ranker, request)
        first_visit, second_visit = result.plan[0]
        self.assertEqual(scheduled_lunch(request, result.plan[0]), (720, 780))
        self.assertLessEqual(first_visit.end, 720)
        self.assertGreaterEqual(second_visit.start, 780)
        self.assertGreater(second_visit.transfer_minutes, 20)

    def test_main_attraction_moves_its_complete_route_to_an_earlier_day(self):
        ordinary = replace(
            place("Old monument", 104), open_days="Mon–Sun", opening_hours="09:00–18:00",
            estimated_visit_minutes=45, popularity_score=60,
        )
        main = replace(
            ordinary, name="Main heritage site", attraction_id="main", is_main_attraction=True,
            popularity_score=98, rating=4.9, review_count=40000,
        )
        nearby = replace(ordinary, name="Nearby shrine", attraction_id="shrine")
        other = replace(ordinary, name="Small monument", attraction_id="small")
        early = [ScheduledVisit(ordinary, 540, 585), ScheduledVisit(other, 605, 650, 20)]
        late = [ScheduledVisit(main, 540, 585), ScheduledVisit(nearby, 605, 650, 20)]
        request = TripRequest(days=2)
        rank = {ordinary: 0, main: 1, nearby: 2, other: 3}
        self.assertEqual(_prioritize_days([early, late], rank, request, lambda _: True), [late, early])
        request.light_last_day = True
        light_plan = [early, late[:1]]
        self.assertEqual(_prioritize_days(light_plan, rank, request, lambda _: True), light_plan)

    def test_earlier_day_preference_respects_opening_days_and_shared_pass_budget(self):
        ordinary = replace(
            place("Old monument", 104), open_days="Mon–Sun", opening_hours="09:00–18:00",
            estimated_visit_minutes=45, admission_price_foreign_usd=0,
        )
        main = replace(
            ordinary, name="Main heritage site", attraction_id="main", is_main_attraction=True,
            admission_price_foreign_usd=37, extra_fee_note="Shared Angkor Pass",
            ticket_conditions="Covered by Angkor Pass ($37 1-day / $62 3-day / $72 7-day).",
        )
        other = replace(main, name="Another heritage site", attraction_id="other", open_days="Thu")
        request = TripRequest(days=4, weekday=0, visitor="foreign")
        plan = [
            [ScheduledVisit(ordinary, 540, 585)], [ScheduledVisit(main, 540, 585)],
            [], [ScheduledVisit(other, 540, 585)],
        ]
        rank = {main: 0, other: 1, ordinary: 2}

        def within_budget(days):
            return admission_total([[visit.place for visit in day] for day in days], "foreign") <= 62

        self.assertTrue(within_budget(plan))
        self.assertFalse(within_budget([plan[1], plan[0], plan[2], plan[3]]))
        self.assertEqual(_prioritize_days(plan, rank, request, within_budget), plan)

        closed_monday = replace(main, open_days="Tue")
        request = TripRequest(days=2, weekday=0)
        plan = [plan[0], [ScheduledVisit(closed_monday, 540, 585)]]
        self.assertEqual(
            _prioritize_days(plan, {closed_monday: 0, ordinary: 1}, request, lambda _: True),
            plan,
        )

    def test_multi_day_planner_uses_the_window_instead_of_two_stops_per_day(self):
        base = replace(
            place("Museum", 104), open_days="Mon–Sun", opening_hours="09:00–18:00",
            estimated_visit_minutes=50,
        )
        records = [replace(base, name=f"Museum {i}", attraction_id=str(i)) for i in range(12)]
        ranker = Mock()
        ranker.rank.side_effect = lambda candidates, *args, **kwargs: list(candidates)
        request = TripRequest()
        self.assertIsNone(update_request(request, "Plan a two-day trip to Siem Reap."))
        result = recommend_trip(Catalogue(records, [], []), ranker, request)
        self.assertEqual(len(result.candidates["attractions"]), 12)
        self.assertEqual([len(day) for day in result.plan], [5, 5])
        self.assertEqual(len({visit.place for day in result.plan for visit in day}), 10)
        self.assertTrue(all(day[-1].end <= 17 * 60 + 30 for day in result.plan))
        self.assertTrue(all(scheduled_lunch(request, day) == (720, 780) for day in result.plan))
        self.assertTrue(all(visit.end - visit.start == 50 for day in result.plan for visit in day))
        self.assertIsNone(update_request(request, "Make it an active itinerary with 30 minutes per attraction."))
        result = recommend_trip(Catalogue(records, [], []), ranker, request)
        self.assertEqual(request.pace, "active")
        self.assertEqual([len(day) for day in result.plan], [6, 6])

    def test_lunch_and_rest_do_not_change_the_requested_category_or_count(self):
        request = TripRequest()
        self.assertIsNone(update_request(
            request, "Plan a one-day trip to Phnom Penh with six attractions, including lunch and rest time.",
        ))
        self.assertEqual((request.sections, request.days, request.stops, request.interest), (("attractions",), 1, 6, ""))
        self.assertNotIn("food", request.searches)
        self.assertIsNone(update_request(request, "Only six hours instead."))
        self.assertEqual(lunch_break(request), (720, 780))
        self.assertEqual(request.sections, ("attractions",))

    def test_visit_duration_overrides_preserve_attraction_interests_and_budget(self):
        request = TripRequest()
        self.assertIsNone(update_request(request, "Plan a one-day trip to Siem Reap with historical and cultural attractions."))
        self.assertIsNone(update_request(request, "I'm an international visitor."))
        interest = request.interest
        self.assertIsNone(update_request(request, "My admission budget is $20."))
        self.assertIsNone(update_request(request, "Allow 45 minutes per attraction, with lunch and rest breaks."))
        self.assertEqual((request.visit_minutes, request.available_minutes, request.interest), (45, None, interest))
        self.assertEqual((request.searches["attractions"].budget, request.visitor, request.admission_total), (20, "foreign", True))
        attraction = replace(
            place("History museum", 104), open_days="Mon–Sun", opening_hours="09:00–18:00",
            estimated_visit_minutes=80, admission_price_foreign_usd=5,
        )
        ranker = Mock()
        ranker.rank.side_effect = lambda candidates, *args, **kwargs: list(candidates)
        catalogue = Catalogue([attraction], [], [])
        visit = recommend_trip(catalogue, ranker, request).plan[0][0]
        self.assertEqual(visit.end - visit.start, 45)
        self.assertIsNone(update_request(request, "I'd like longer visits."))
        visit = recommend_trip(catalogue, ranker, request).plan[0][0]
        self.assertEqual(visit.end - visit.start, 100)
        self.assertIsNone(update_request(request, "Shorter visits, please."))
        visit = recommend_trip(catalogue, ranker, request).plan[0][0]
        self.assertEqual(visit.end - visit.start, 60)
        self.assertEqual((attraction.estimated_visit_minutes, request.interest), (80, interest))

    def test_weekend_and_new_trip_reset_only_for_a_new_plan(self):
        request = TripRequest()
        destinations = ("Phnom Penh", "Kep", "Kampot")
        self.assertIsNone(update_request(
            request, "Plan a three-day trip to Phnom Penh with museums, vegan food and a hostel under $15 per bed.",
            destinations,
        ))
        self.assertIsNone(update_request(
            request, "Plan a relaxing weekend in Kep for two people. I prefer nature, seafood and peaceful accommodation.",
            destinations,
        ))
        self.assertEqual((request.destination, request.days, request.weekday, request.pace, request.travellers), ("Kep", 2, 5, "relaxed", 2))
        self.assertEqual(request.interest, "nature")
        self.assertEqual(request.searches["food"].cuisines, ("seafood",))
        self.assertFalse(request.searches["food"].vegan)
        self.assertEqual(request.searches["accommodations"].environments, ("quiet",))
        self.assertIsNone(request.searches["accommodations"].budget)
        self.assertIsNone(update_request(request, "What if I go to Kampot instead?", destinations))
        self.assertEqual((request.destination, request.days, request.pace, request.interest), ("Kampot", 2, "relaxed", "nature"))
        self.assertEqual(request.searches["food"].cuisines, ("seafood",))

    def test_admission_budget_update_preserves_mixed_trip_preferences(self):
        request = TripRequest()
        self.assertIsNone(update_request(
            request, "Plan two days in Siem Reap with museums, a hostel under $15 per bed and vegan food. I'm an international visitor.",
        ))
        lodging, food = request.searches["accommodations"], request.searches["food"]
        self.assertIsNone(update_request(request, "Set my admission budget to $20."))
        self.assertEqual(request.sections, ("attractions", "accommodations", "food"))
        self.assertEqual((request.interest, request.searches["attractions"].budget), ("museums", 20))
        self.assertEqual((request.searches["accommodations"], request.searches["food"]), (lodging, food))
        self.assertIsNone(request.trip_budget)

    def test_seven_turns_keep_unedited_preferences_and_budget_scope(self):
        request = TripRequest()
        turns = (
            "I'm planning to visit Phnom Penh.",
            "I prefer historical and cultural attractions.",
            "I'm an international visitor and my budget is $20.",
            "I only have 4 hours. Recommend 3 attractions.",
            "Actually, I don't want to visit museums.",
            "What if I increase my budget to $50?",
            "What if I go to Siem Reap instead?",
        )
        for index, message in enumerate(turns):
            with self.subTest(message=message):
                self.assertIsNone(update_request(request, message))
                if index >= 1:
                    self.assertEqual(request.interest, "historical and cultural attractions")
                if index >= 2:
                    self.assertTrue(request.admission_total)
                    self.assertEqual(request.visitor, "foreign")
                    self.assertEqual(request.searches["attractions"].budget, 20 if index < 5 else 50)
        self.assertEqual((request.destination, request.available_minutes, request.stops), ("Siem Reap", 240, 3))
        self.assertEqual(request.excluded_categories, ("museum",))
        self.assertIsNone(update_request(request, "Clear my exclusions"))
        self.assertEqual(request.excluded_categories, ())
        self.assertEqual(request.searches["attractions"].budget, 50)
        self.assertIsNone(update_request(request, "Clear my visit time"))
        self.assertIsNone(request.available_minutes)
        self.assertIsNone(request.days)
        self.assertEqual(request.stops, 3)
        self.assertIn("Which destination", update_request(request, "Clear my destination"))
        self.assertIsNone(request.destination)
        self.assertEqual(request.searches["attractions"].budget, 50)

    def test_category_and_name_exclusions_apply_before_ranking(self):
        records = [
            replace(place("City Museum", 104), sub_category="History Museum"),
            replace(place("City Mall", 104), sub_category="Shopping Mall"),
            replace(place("Palace and Garden", 104), sub_category="Heritage & Architecture"),
            replace(place("Peace Memorial", 104), sub_category="Genocide Memorial", category="Museum & Memorial"),
        ]
        catalogue = Catalogue(records, [], [])
        ranker = Mock()
        ranker.rank.side_effect = lambda candidates, *args, **kwargs: list(candidates)
        request = TripRequest()
        self.assertIsNone(update_request(
            request, "I don't like shopping malls or museums. Recommend 3 attractions in Siem Reap.",
        ))
        self.assertEqual(request.excluded_categories, ("mall", "museum"))
        self.assertEqual(recommend_trip(catalogue, ranker, request).attractions, records[2:])
        self.assertEqual(ranker.rank.call_args.args[0], records[2:])
        self.assertIsNone(update_request(request, "Skip Palace and Garden."))
        self.assertEqual(request.excluded_places, ("palace and garden",))
        self.assertEqual(recommend_trip(catalogue, ranker, request).attractions, records[3:])

    def test_mobility_hint_must_quote_user_and_never_sets_trip_duration(self):
        request = TripRequest()
        generate = Mock(return_value='{"category":"attractions","topic":"","mobility":"needs minimal walking"}')
        self.assertIsNone(interpret_request(
            request, "I like walking in Phnom Penh. What can I visit?", ("Phnom Penh",), generate,
        ))
        self.assertFalse(request.limited_walking)
        self.assertIsNone(update_request(
            request, "My parents cannot walk for more than 20 minutes. What can we visit?",
        ))
        self.assertTrue(request.limited_walking)
        self.assertIsNone(request.available_minutes)
        records = [place("Walking Street", 104), place("Central Temple", 104)]
        ranker = Mock()
        ranker.rank.side_effect = lambda candidates, *args, **kwargs: list(candidates)
        request.destination = "Siem Reap"
        result = recommend_trip(Catalogue(records, [], []), ranker, request)
        self.assertEqual(result.attractions, records[1:])
        self.assertIn("Walking distances", result.notes[0])

    def test_budget_edit_preserves_per_attraction_scope_and_strictness(self):
        request = TripRequest()
        self.assertIsNone(update_request(
            request, "Find attractions in Phnom Penh under $10 per attraction for an international visitor.",
        ))
        self.assertIsNone(update_request(request, "I only have 4 hours. Recommend 3 attractions."))
        self.assertIsNone(update_request(request, "What if I increase my budget to $50?"))
        self.assertFalse(request.admission_total)
        self.assertTrue(request.searches["attractions"].strict_budget)
        self.assertIsNone(update_request(request, "Use up to $50 total for admission."))
        self.assertTrue(request.admission_total)
        self.assertFalse(request.searches["attractions"].strict_budget)

    def test_category_switch_keeps_budget_and_clock_preferences_separate(self):
        request = TripRequest()
        self.assertIsNone(update_request(
            request, "Find 2 temples in Siem Reap on Monday from 09:00 to 12:00 for $45 total admission for international visitors.",
        ))
        self.assertIsNone(update_request(request, "Find a hostel under $10 per night."))
        self.assertEqual(request.sections, ("accommodations",))
        self.assertEqual(request.searches["accommodations"].price_unit, "")
        self.assertIsNone(update_request(request, "Find vegan dinner under $8 per person."))
        food = request.searches["food"]
        self.assertTrue(food.vegan)
        self.assertEqual((food.budget, food.weekday, food.start_minute), (8, None, None))
        self.assertIsNone(update_request(request, "Find dinner in Phnom Penh on Friday at 19:00."))
        self.assertEqual(request.destination, "Phnom Penh")
        self.assertEqual((request.searches["food"].weekday, request.searches["food"].start_minute), (4, 1140))
        self.assertIsNone(update_request(request, "What about attractions again?"))
        self.assertEqual((request.weekday, request.start_minute, request.end_minute), (0, 540, 720))
        self.assertEqual((request.kind, request.stops, request.searches["attractions"].budget), ("temple", 2, 45))
        self.assertEqual(request.searches["accommodations"].budget, 10)
        self.assertIn("Where in Cambodia", update_request(request, "Reset conversation"))
        self.assertEqual(request, TripRequest())

    def test_new_property_and_destination_drop_stale_lodging_filters(self):
        request = TripRequest()
        destinations = ("Siem Reap", "Kampot")

        def submit(message):
            return update_request(request, message, destinations)

        self.assertIsNone(submit("I'm travelling solo. Find budget hostel dorms in Siem Reap under $10 per bed."))
        self.assertIsNone(submit("Find restaurants close to a resort."))
        self.assertEqual(request.searches["accommodations"].kind, "hostel")
        self.assertEqual(request.searches["accommodations"].budget, 10)
        self.assertIsNone(submit("Recommend a quiet riverside resort in Kampot."))
        stay = request.searches["accommodations"]
        self.assertEqual((request.destination, request.travellers), ("Kampot", 1))
        self.assertEqual((stay.kind, stay.dorm, stay.tier, stay.budget, stay.price_unit), ("resort", False, "", None, ""))
        self.assertIsNone(submit("Under $90 per room instead."))
        stay = request.searches["accommodations"]
        self.assertEqual((stay.kind, stay.budget, stay.price_unit), ("resort", 90, "room"))
        self.assertEqual(stay.environments, ("riverside", "quiet"))

    def test_family_search_replaces_solo_capacity_and_dorm_filters(self):
        request = TripRequest()
        self.assertIsNone(update_request(
            request, "Find a hostel dorm room for one in Siem Reap under $10 per bed.",
        ))
        self.assertEqual(request.searches["accommodations"].guests, 1)
        self.assertIsNone(update_request(
            request, "I'm travelling with my family of four now. Find a place to stay under $80 per room.",
        ))
        stay = request.searches["accommodations"]
        self.assertEqual(request.travellers, 4)
        self.assertEqual((stay.kind, stay.dorm, stay.guests, stay.price_unit, stay.budget), ("", False, None, "room", 80))

    def test_family_search_in_another_destination_replaces_prior_resort_filters(self):
        request = TripRequest()
        destinations = ("Siem Reap", "Kampot", "Kep")
        for destination, party, kind, environments, budget, message in (
            ("Siem Reap", 1, "hostel", (), 10,
             "I'm a solo backpacker visiting Siem Reap. Find a hostel under $10 per night."),
            ("Kampot", 1, "resort", ("riverside", "quiet"), None,
             "Recommend a peaceful riverside resort in Kampot."),
            ("Kep", 4, "", (), 80,
             "I'm travelling with my family of four. Find accommodation in Kep under $80 per night."),
        ):
            self.assertIsNone(update_request(request, message, destinations))
            self.assertEqual((request.destination, request.travellers), (destination, party))
            stay = request.searches["accommodations"]
            self.assertEqual((stay.kind, stay.environments, stay.budget), (kind, environments, budget))
            self.assertEqual(optional_follow_up(request, request.sections) != "", budget is None)

    def test_attraction_follow_ups_refine_interest_and_available_time(self):
        request = TripRequest()
        self.assertIsNone(update_request(request, "Recommend attractions in Phnom Penh."))
        self.assertIn("interest you most", optional_follow_up(request, request.sections))
        self.assertEqual(optional_follow_up(request, request.sections), "")
        self.assertIsNone(update_request(request, "History and culture"))
        self.assertEqual(request.interest, "History and culture")
        self.assertIn("How much time", optional_follow_up(request, request.sections))
        self.assertIsNone(update_request(request, "4 hours"))
        self.assertEqual((request.available_minutes, request.interest), (240, "History and culture"))
        self.assertEqual(optional_follow_up(request, request.sections), "")

    def test_lodging_follow_up_accepts_a_number_and_keeps_the_search(self):
        request = TripRequest()
        self.assertIsNone(update_request(request, "Find a quiet hotel in Phnom Penh."))
        query = request.searches["accommodations"].query
        self.assertIn("budget per night", optional_follow_up(request, request.sections))
        self.assertIsNone(update_request(request, "60"))
        stay = request.searches["accommodations"]
        self.assertEqual((stay.budget, stay.nightly_budget, stay.query, stay.environments), (60, True, query, ("quiet",)))
        self.assertEqual(optional_follow_up(request, request.sections), "")

        request = TripRequest()
        self.assertIsNone(update_request(request, "Find a hotel in Phnom Penh. No budget limit."))
        self.assertEqual(optional_follow_up(request, request.sections), "")

    def test_food_follow_up_routes_a_cuisine_reply_and_can_be_declined(self):
        for answer, cuisine in (("International", ("international",)), ("Skip", ())):
            with self.subTest(answer=answer):
                request = TripRequest()
                self.assertIsNone(update_request(request, "Find restaurants in Phnom Penh."))
                self.assertIn("traditional Khmer food", optional_follow_up(request, request.sections))
                update_request(request, answer)
                self.assertEqual(request.searches["food"].cuisines, cuisine)
                self.assertEqual(request.visitor, "")
                self.assertIsNone(update_request(request, "Find restaurants in Siem Reap."))
                self.assertEqual(optional_follow_up(request, request.sections), "")
                if cuisine:
                    local = FoodPlace(
                        "local", "Local Cafe", "Siem Reap", "Restaurant", "Khmer", "Menu Ordering", "",
                        "All day", False, "", "", "", "", "per_person", 4, 9, None, None, None, "", "",
                    )
                    french = replace(local, place_id="french", cuisine="French, Western")
                    ranker = Mock()
                    ranker.rank.side_effect = lambda candidates, *args, **kwargs: list(candidates)
                    result = recommend_trip(Catalogue([], [], [local, french]), ranker, request)
                    self.assertEqual(result.food, [french])

    def test_trip_follow_up_schedules_an_initial_shortlist_after_duration_reply(self):
        request = TripRequest()
        self.assertIsNone(update_request(
            request, "Plan a trip to Siem Reap with attractions, accommodation and restaurants.",
        ))
        self.assertEqual(request.sections, ("attractions", "accommodations", "food"))
        self.assertIsNone(request.days)
        self.assertIn("How many days", optional_follow_up(request, request.sections))
        self.assertIsNone(update_request(request, "two"))
        self.assertEqual(request.days, 2)
        self.assertEqual(request.sections, ("attractions", "accommodations", "food"))
        self.assertEqual(optional_follow_up(request, request.sections), "")

    def test_attraction_topic_takes_priority_over_previous_food_category(self):
        request = TripRequest()
        self.assertIsNone(update_request(request, "Find Khmer restaurants in Phnom Penh for under $10 per person."))
        food = request.searches["food"]
        self.assertIsNone(update_request(request, "I'm interested in ancient Khmer architecture in Siem Reap."))
        self.assertEqual(request.sections, ("attractions",))
        self.assertEqual(request.destination, "Siem Reap")
        self.assertIn("ancient Khmer architecture", request.interest)
        self.assertIsNone(update_request(request, "What about food again?"))
        self.assertEqual(request.sections, ("food",))
        self.assertEqual(request.searches["food"], food)

    def test_changed_lodging_search_clarifies_an_ambiguous_budget(self):
        request = TripRequest()
        self.assertIsNone(update_request(request, "Find hostels in Siem Reap under $15 per night."))
        self.assertIn("earlier $15", update_request(request, "What about resorts?"))
        self.assertIsNone(request.searches["accommodations"].budget)
        self.assertIsNone(update_request(request, "Yes"))
        stay = request.searches["accommodations"]
        self.assertEqual((stay.kind, stay.budget, stay.price_unit, stay.strict_budget), ("resort", 15, "room", True))

        request = TripRequest()
        self.assertIsNone(update_request(request, "I'm travelling solo. Find hostel dorms in Siem Reap under $10 per bed."))
        self.assertIn("$10 per bed", update_request(request, "We are four now."))
        self.assertIsNone(request.searches["accommodations"].budget)
        self.assertIsNone(update_request(request, "$90 per room"))
        stay = request.searches["accommodations"]
        self.assertEqual((request.travellers, stay.kind, stay.dorm, stay.budget, stay.price_unit), (4, "", False, 90, "room"))

    def test_nightly_bed_rates_and_group_room_pricing_use_distinct_evidence(self):
        hostel = Accommodation(
            "hostel", "Shared Hostel", "Siem Reap", "Hostel", "", "", None, "Budget",
            "per_bed_min_per_room_max", 7, 35, "Mixed Dorm", "Family Room", True, 3, None, None, None, "",
        )
        hotel = replace(
            hostel, accommodation_id="hotel", name="Family Hotel", kind="Hotel",
            price_unit="per_room", min_price_usd=20, max_price_usd=40, max_guests=4,
            entry_room_type="Standard Room", has_dorm=False,
        )
        no_rates = replace(hotel, accommodation_id="unknown", min_price_usd=None, max_price_usd=None)
        catalogue = Catalogue([], [hostel, hotel, no_rates], [])
        ranker = Mock()
        ranker.rank.side_effect = lambda candidates, *args, **kwargs: list(candidates)
        request = TripRequest()
        self.assertIsNone(update_request(request, "I'm a solo traveller. Find a hostel in Siem Reap under $10 per night."))
        result = recommend_trip(catalogue, ranker, request)
        self.assertEqual(result.accommodations, [hostel])
        self.assertEqual(result.stay_budget_units[hostel], "bed")
        self.assertEqual(result.budget_statuses["accommodations"][hostel], "possible")
        request = TripRequest()
        self.assertIsNone(update_request(request, "Find a room in Siem Reap under $60 per night for my family of four. No dormitories."))
        result = recommend_trip(catalogue, ranker, request)
        self.assertTrue(request.searches["accommodations"].private_room)
        self.assertFalse(request.excluded_places)
        self.assertEqual(result.accommodations, [hotel])
        self.assertEqual(result.budget_statuses["accommodations"], {hotel: "possible", no_rates: "unknown"})

    def test_food_exclusion_and_meal_budget_use_workbook_evidence(self):
        cafe = FoodPlace(
            "cafe", "Local Cafe", "Siem Reap", "Restaurant", "Khmer", "Menu Ordering", "",
            "Breakfast", True, "", "", "", "", "per_person", 4, 9, None, None, None, "", "",
        )
        nonmatching = [
            replace(cafe, place_id="western", cuisine="Khmer, Western"),
            replace(cafe, place_id="dish", price_unit="per_dish"),
            replace(cafe, place_id="dinner", meals="Dinner"),
            replace(cafe, place_id="diet", vegan_friendly=False),
        ]
        ranker = Mock()
        ranker.rank.side_effect = lambda candidates, *args, **kwargs: list(candidates)
        request = TripRequest()
        self.assertIsNone(update_request(
            request, "Find vegan Khmer breakfast in Siem Reap under $10 per person. I don't want Western restaurants.",
        ))
        self.assertEqual(request.searches["food"].excluded_cuisines, ("western",))
        self.assertFalse(request.excluded_places)
        result = recommend_trip(Catalogue([], [], [*nonmatching, cafe]), ranker, request)
        self.assertEqual(result.food, [cafe])
        self.assertEqual(result.budget_statuses["food"][cafe], "confirmed")

    def test_unscheduled_shared_pass_has_conditional_estimate_and_activities_use_descriptions(self):
        first = replace(
            place("First Temple", 104), admission_price_foreign_usd=37,
            ticket_conditions="Covered by Angkor Pass ($37 1-day / $62 3-day / $72 7-day).",
            extra_fee_note="Shared Angkor Pass",
        )
        second = replace(first, attraction_id="second", name="Second Temple")
        third = replace(first, attraction_id="third", name="Third Temple")
        beach = replace(first, attraction_id="water", name="Riverside", description="Swimming and picnics are popular here.")
        records = [beach, first, second, third]
        ranker = Mock()
        ranker.rank.side_effect = lambda candidates, *args, **kwargs: list(candidates)
        request = TripRequest()
        self.assertIsNone(update_request(request, "Find three attractions in Siem Reap for international visitors, no swimming."))
        self.assertEqual(request.excluded_activities, ("swimming",))
        self.assertFalse(request.excluded_places)
        result = recommend_trip(Catalogue(records, [], []), ranker, request)
        self.assertEqual(result.attractions, records[1:])
        self.assertEqual(result.admission_totals["foreign"], 111)
        self.assertEqual(result.same_day_admission["foreign"], 37)


if __name__ == "__main__":
    unittest.main()
