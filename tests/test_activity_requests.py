from dataclasses import replace
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tourism_chatbot.catalogue import Catalogue, CataloguePlace, FoodPlace
from tourism_chatbot.chatbot.engine import TripRequest, interpret_request, optional_follow_up
from tourism_chatbot.chatbot.scope import validate_scope
from tourism_chatbot.recommendation.itinerary import schedule_visits
from tourism_chatbot.recommendation.trip import recommend_trip


class CatalogueOrder:
    def rank(self, candidates, query, **options):
        return list(candidates)


def attraction(name, destination="Phnom Penh", label="Public Attraction", description="", **fields):
    return CataloguePlace(
        name, name, destination, fields.pop("category", "Historical & Cultural"), label, description, "", (11.55, 104.93),
        fields.pop("open_days", "Mon–Sun"), None, None, fields.pop("opening_hours", "00:00–24:00"),
        estimated_visit_minutes=fields.pop("estimated_visit_minutes", 60), **fields,
    )


def food(name, hours, meals="Dinner"):
    return FoodPlace(
        name, name, "Phnom Penh", "Restaurant", "Khmer", "Menu Ordering", "", meals, False,
        "", "", hours, "Mon–Sun", "per_dish", 4, 12, None, None, None, "", "",
    )


class ActivityRequestsTests(unittest.TestCase):
    def setUp(self):
        self.daytime = attraction("Daytime Museum", label="Museum", opening_hours="08:00–17:00")
        self.weekend = attraction(
            "Weekend Street", label="Walking Street & Nightlife",
            open_days="Sat–Sun", opening_hours="18:00–23:00",
        )
        self.casino = attraction("Night Complex", label="Integrated Resort & Casino", description="Nightlife venues.")
        self.lit = attraction("Lit Monument", description="It is illuminated at night.")
        self.quay = attraction("Public Quay")
        self.pub = attraction("Music Street", "Siem Reap", "Nightlife & Dining District",
                              "The pedestrian area has bars and music venues.", opening_hours="17:00–05:00")
        self.sunset_label = attraction(
            "Hill Ruins", "Siem Reap", "Temple & Sunset Viewpoint", opening_hours="06:00–19:00",
        )
        self.sunset_text = attraction(
            "Hill Park", "Siem Reap", description="A popular sunset viewing spot.", opening_hours="06:00–19:00",
        )
        self.sunrise = attraction(
            "Royal Pagoda", "Siem Reap", "Temple & Pagoda", "Reflection ponds at sunrise.", opening_hours="05:00–18:00",
        )
        self.stage = attraction(
            "Theatre", "Siem Reap", "Live Circus & Performing Arts", opening_hours="08:00–21:00",
        )
        self.bridge = attraction("Old Bridge", "Kampot", description="Known for evening strolls.")
        self.late_food = food("Late Kitchen", "17:00–01:00")
        self.catalogue = Catalogue(
            [self.daytime, self.quay, self.weekend, self.casino, self.lit, self.pub,
             self.sunset_label, self.sunset_text, self.sunrise, self.stage, self.bridge],
            [], [food("Lunch Place", "09:00–17:00", "All Day"), self.late_food],
        )

    def submit(self, question, request=None):
        request = request if request is not None else TripRequest()
        scope = validate_scope(request, question, self.catalogue)
        answer = scope.answer or interpret_request(request, scope.message, self.catalogue.destinations)
        return request, answer if answer else recommend_trip(self.catalogue, CatalogueOrder(), request)

    def test_nightlife_and_sightseeing_use_distinct_listing_evidence(self):
        for query, expected in (
            ("Is there any nightlife attraction in Phnom Penh?", [self.weekend, self.casino]),
            ("Night life in Siem Reap.", [self.pub]),
            ("What can I do in Phnom Penh at night?", [self.weekend, self.casino, self.lit]),
            ("What can I do in Phnom Penh after dark?", [self.weekend, self.casino, self.lit]),
            ("Where can I go after 8 PM in Siem Reap?", [self.pub]),
            ("Recommend evening activities in Kampot.", [self.bridge]),
            ("What can I do on a Monday night in Phnom Penh?", [self.casino, self.lit]),
            ("What can I do on Monday evening in Phnom Penh?", [self.casino, self.lit]),
        ):
            with self.subTest(query=query):
                request, result = self.submit(query)
                self.assertEqual(result.attractions, expected)
                self.assertIsNone(result.plan)
                self.assertEqual(request.sections, ("attractions",))
        _, result = self.submit("Nightlife in Phnom Penh.")
        self.assertTrue(any("Optional evening sightseeing · Lit Monument" in note for note in result.notes))
        self.assertTrue(any("limited coverage" in note for note in result.notes))

    def test_snorkeling_requires_activity_evidence_and_respects_island_location(self):
        mainland = attraction("Coastal Reef", "Kep", "Beach & Coastline", "Snorkeling reef near the ferry for Turtle Island.")
        offshore = replace(mainland, attraction_id="offshore", name="Sheltered Cove", area="Koh Turtle",
                           description="The sheltered coral reef offers snorkelling.")
        swim_only = replace(offshore, attraction_id="swimming", name="Shallow Bay",
                            description="Visitors can swim in shallow waters.")
        prohibited = replace(offshore, attraction_id="protected", name="Protected Reef",
                             description="Snorkeling is prohibited.")
        harbor = replace(mainland, attraction_id="harbor", name="Provincial Harbor", destination="Koh Kong",
                         area="Koh Kong", district="Koh Kong")
        self.catalogue = Catalogue([mainland, offshore, swim_only, prohibited, harbor], [], [])

        request, result = self.submit("Where can we snorkel in Kep?")
        self.assertEqual(request.activity, "snorkeling")
        self.assertEqual(result.attractions, [mainland, offshore])
        for query in ("Show island snorkeling spots in Kep.",
                      "On an island in Kep, where could we use our masks to look beneath the water?"):
            with self.subTest(query=query):
                request, result = self.submit(query)
                self.assertEqual(request.activity, "snorkeling")
                self.assertEqual(result.attractions, [offshore])
        _, result = self.submit("Show island snorkeling spots in Koh Kong.")
        self.assertFalse(result.attractions)

    def test_mask_without_underwater_context_does_not_trigger_snorkeling(self):
        request, _ = self.submit("Find museum exhibits with ceremonial masks in Phnom Penh.")
        self.assertNotEqual(request.activity, "snorkeling")

    def test_sunset_sunrise_and_show_evidence_use_correct_fields(self):
        request, result = self.submit("Where can I watch the sunset in Siem Reap?")
        self.assertEqual(result.attractions, [self.sunset_label, self.sunset_text])
        self.assertEqual(optional_follow_up(request, ("attractions",)), "")
        _, result = self.submit("Where can I see the sunrise in Siem Reap?")
        self.assertEqual(result.attractions, [self.sunrise])
        _, result = self.submit("Where can I watch a show in Siem Reap in the evening?")
        self.assertEqual(result.attractions, [self.stage])
        self.assertTrue(any("specific show" in note for note in result.notes))

    def test_late_dining_uses_food_hours_without_assuming_all_day_meal_tags(self):
        request, result = self.submit("Where can I eat late at night in Phnom Penh?")
        self.assertEqual(request.sections, ("food",))
        self.assertEqual(result.food, [self.late_food])
        self.assertEqual(result.attractions, [])

    def test_qualitative_food_budget_uses_listed_prices_without_setting_a_cap(self):
        expensive = replace(self.late_food, place_id="expensive", name="Premium Kitchen", price_level="Premium")
        affordable = replace(self.late_food, price_level="Mid-range", min_price_usd=2, max_price_usd=5)
        self.catalogue.food[:] = [expensive, affordable]
        request, result = self.submit("Where can I eat Khmer food in Phnom Penh without spending too much?")
        self.assertIsNone(request.searches["food"].budget)
        self.assertEqual(request.searches["food"].cuisines, ("khmer",))
        self.assertEqual(result.food, [affordable, expensive])

    def test_exclusions_and_weekday_follow_ups_keep_the_nightlife_search(self):
        request, reply = self.submit("I want nightlife activities but no casinos or bars.")
        self.assertIn("Which destination", reply)
        self.assertEqual(request.excluded_categories, ("casino", "bar"))
        _, result = self.submit("Phnom Penh", request)
        self.assertEqual(result.attractions, [self.weekend])
        _, result = self.submit("On Monday instead", request)
        self.assertEqual(result.attractions, [])
        self.assertIsNone(result.plan)
        self.assertEqual((request.activity, request.weekday), ("nightlife", 0))
        _, result = self.submit("Recommend museums in Siem Reap.", request)
        self.assertEqual((request.activity, request.start_minute, request.weekday, request.excluded_categories),
                         ("", None, None, ()))

    def test_early_morning_hours_respect_the_previous_opening_day(self):
        overnight = replace(self.pub, open_days="Sat–Sun")
        self.catalogue.attractions[self.catalogue.attractions.index(self.pub)] = overnight
        for day, expected in (("Monday", [overnight]), ("Saturday", [])):
            with self.subTest(day=day):
                _, result = self.submit(f"Nightlife in Siem Reap after 1 AM on {day}.")
                self.assertEqual(result.attractions, expected)
        request, _ = self.submit("Where can I go after 8 PM in Siem Reap?")
        _, result = self.submit("On Monday instead.", request)
        self.assertEqual(result.attractions, [])
        self.assertIsNone(result.plan)

    def test_natural_time_destination_and_group_preferences(self):
        request, _ = self.submit("Anything fun to do in PP?")
        self.assertEqual(request.destination, "Phnom Penh")
        request, result = self.submit("I have half a day in Siem Reap. What should I see?")
        self.assertEqual((request.days, request.available_minutes), (1, 240))
        self.assertTrue(any("about 4 hours" in note for note in result.notes))
        request, _ = self.submit("We're a family of four with two children. Plan a relaxing two-day trip to Kampot.")
        self.assertEqual((request.travellers, request.children, request.days, request.pace), (4, 2, 2, "relaxed"))
        request, result = self.submit("I don't really like temples or museums. What else can I do in Siem Reap?")
        self.assertEqual(request.excluded_categories, ("temple", "museum"))
        self.assertNotIn(self.sunrise, result.candidates["attractions"])
        self.assertNotIn(self.sunset_label, result.candidates["attractions"])

    def test_excluding_an_old_interest_reopens_the_candidate_pool(self):
        request, result = self.submit("Recommend temples in Siem Reap.")
        self.assertIn(self.sunrise, result.attractions)
        _, result = self.submit("No more temples, please.", request)
        self.assertEqual(request.excluded_categories, ("temple",))
        self.assertIn(self.stage, result.candidates["attractions"])
        self.assertNotIn(self.sunrise, result.candidates["attractions"])
        _, result = self.submit("Actually, I would like to visit temples now.", request)
        self.assertFalse(request.excluded_categories)
        self.assertIn(self.sunrise, result.candidates["attractions"])

    def test_activity_candidates_require_positive_evidence_before_ranking(self):
        swimming = attraction("River Pools", label="Freshwater Swimming Zone")
        prohibited = attraction("Reservoir", description="Swimming is prohibited.")
        trail = attraction("Forest Walk", description="Visitors hike through an old forest.")
        archive = attraction("Photo Archive", description="The archive contains historical photographs.")
        self.catalogue.attractions.extend([swimming, prohibited, trail, archive])
        for question, expected in (
            ("Where can I swim in Phnom Penh?", [swimming]),
            ("Find somewhere to hike in Phnom Penh.", [trail]),
            ("Where can I do photography in Phnom Penh?", []),
        ):
            with self.subTest(question=question):
                _, result = self.submit(question)
                self.assertEqual(result.candidates["attractions"], expected)

    def test_evening_shortlist_diversifies_and_keeps_dedicated_nightlife_strict(self):
        mall = attraction(
            "Riverside Mall", label="Modern Shopping Mall & Leisure", category="Market & Shopping",
            description="An indoor shopping centre with a cinema and bowling.", opening_hours="09:00–22:00",
        )
        twin = replace(mall, attraction_id="annex", name="Market District Mall")
        closes_early = replace(mall, attraction_id="early", name="Daytime Mall", opening_hours="09:00–18:00")
        self.catalogue.attractions[:0] = [mall, twin, closes_early]
        _, evening = self.submit("What can I do in Phnom Penh at night?")
        self.assertIn(mall, evening.attractions)
        self.assertNotIn(twin, evening.attractions)
        self.assertNotIn(closes_early, evening.candidates["attractions"])
        self.assertTrue(any("cinema" in note for note in evening.notes))
        _, nightlife = self.submit("Where can I find nightlife in Phnom Penh?")
        self.assertEqual(nightlife.attractions, [self.weekend, self.casino])
        _, fun = self.submit("Anything fun to do in PP?")
        self.assertIn(mall, fun.attractions)
        self.assertNotIn(self.daytime, fun.candidates["attractions"])
        _, indoor = self.submit("Recommend some indoor activities in Phnom Penh.")
        self.assertIn(mall, indoor.attractions)
        self.assertNotIn(self.weekend, indoor.candidates["attractions"])

    def test_landscape_context_supports_photo_opportunities(self):
        landscape = attraction("Hillside Park", "Kampot", description="A forest trail with panoramic views.")
        photo_archive = attraction("Local Archive", "Kampot", description="An archive of historic photographs.")
        no_photos = attraction("Restricted Gardens", "Kampot", description="Scenic gardens. No photography allowed.")
        self.catalogue.attractions.extend([landscape, photo_archive, no_photos])
        _, result = self.submit("I want to take beautiful landscape photos in Kampot.")
        self.assertEqual(result.attractions, [landscape])
        self.assertTrue(any("Suggested photo opportunities" in note for note in result.notes))

    def test_history_survives_specific_exclusions_and_time_refinements(self):
        self.catalogue.attractions[:] = [self.daytime, replace(self.quay, category="Nature & Ecotourism")]
        museum = attraction(
            "History Gallery", label="History & Archaeology Museum", description="Indoor exhibitions of municipal history.",
            opening_hours="09:00–20:00",
        )
        genocide = replace(museum, attraction_id="genocide", name="Genocide Museum")
        center = replace(museum, attraction_id="center", name="Genocidal Center")
        garden = attraction("Heritage House", description="A historic residence with period architecture.", opening_hours="09:00–20:00")
        self.catalogue.attractions.extend([genocide, center, museum, garden])
        request, result = self.submit("I like history but don't want to visit genocide museums in Phnom Penh.")
        self.assertEqual(request.excluded_categories, ("genocide museum",))
        self.assertEqual(result.attractions, [self.daytime, museum, garden])
        _, result = self.submit("What about after 6 PM instead?", request)
        self.assertEqual(result.attractions, [museum, garden])
        _, result = self.submit("I prefer indoor activities instead.", request)
        self.assertEqual(request.activity, "indoor activities")
        self.assertIn(museum, result.attractions)
        self.assertNotIn(garden, result.attractions)
        self.assertNotIn(genocide, result.candidates["attractions"])

    def test_circus_is_conditional_without_an_event_schedule(self):
        request, result = self.submit("Plan a trip to Siem Reap including a circus performance.")
        self.assertEqual(result.attractions, [self.stage])
        self.assertIsNone(result.plan)
        self.assertTrue(any("specific show" in note for note in result.notes))
        _, result = self.submit("Two days.", request)
        self.assertIsNotNone(result.plan)
        self.assertNotIn(self.stage, result.attractions)
        self.assertTrue(any("Requested performance option · Theatre" in note for note in result.notes))

    def test_long_main_attraction_can_win_selection_without_breaking_budget(self):
        landmark = attraction(
            "Main Landmark", estimated_visit_minutes=190, is_main_attraction=True,
            popularity_score=99, rating=4.8, review_count=14000,
        )
        short_stops = [attraction(f"Short stop {i}", estimated_visit_minutes=30) for i in range(8)]
        ranked = [*short_stops[:2], landmark, *short_stops[2:]]
        request = TripRequest(days=2, available_minutes=240)
        plan = schedule_visits(ranked, request, lambda plan: True)
        self.assertIn(landmark, [visit.place for visit in plan[0]])
        plan = schedule_visits(ranked, request, lambda plan: all(
            visit.place != landmark for day in plan for visit in day
        ))
        self.assertNotIn(landmark, [visit.place for day in plan for visit in day])
        self.assertTrue(all(plan))
