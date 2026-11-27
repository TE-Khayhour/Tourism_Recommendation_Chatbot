import sys
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tourism_chatbot.catalogue import Catalogue, CataloguePlace
from tourism_chatbot.chatbot.engine import CLOCK, TripRequest, _clock_minutes, interpret_request
from tourism_chatbot.chatbot.explanations import explain_with_status
from tourism_chatbot.chatbot.scope import validate_scope
from tourism_chatbot.recommendation.itinerary import fit_visit
from tourism_chatbot.recommendation.trip import recommend_trip


class ChatbotReliabilityTests(unittest.TestCase):
    def setUp(self):
        self.archive = CataloguePlace(
            "archive", "City Media Library (Lotus Archive)", "Phnom Penh", "Museum & Memorial", "Archive",
            "The library preserves historical films and sound archives. Its collections are available for public access.",
            "City centre", None, "Mon–Sun", "https://example.com/archive", None,
            opening_hours="08:00–17:00", admission_price_local_usd=0, admission_price_foreign_usd=10,
            ticket_conditions="Children under 10 enter free; otherwise a site pass is required.",
            estimated_visit_minutes=45,
        )
        self.pavilion = replace(
            self.archive, attraction_id="pavilion", name="River Pavilion",
            description="A riverside sculpture park.", opening_hours="00:00–24:00",
            ticket_conditions="", admission_price_foreign_usd=None,
        )
        self.theatre = replace(
            self.archive, attraction_id="theatre", name="Village Circus", destination="Siem Reap",
            sub_category="Live Circus & Performing Arts", source_url="https://example.com/shows",
        )
        self.catalogue = Catalogue([self.archive, self.pavilion, self.theatre], [], [])

    def submit(self, text, request=None):
        request = request or TripRequest()
        scope = validate_scope(request, text, self.catalogue)
        answer = scope.answer or interpret_request(request, scope.message, self.catalogue.destinations)
        return request, scope, answer

    def test_context_phrases_do_not_count_as_destinations(self):
        request, _, answer = self.submit(
            "Suggest sights in Phnom Penh near the water and where I can learn about local culture.",
        )
        self.assertIsNone(answer)
        self.assertEqual(request.destination, "Phnom Penh")
        _, _, answer = self.submit("What about Siem Reap instead?", request)
        self.assertIsNone(answer)
        self.assertEqual(request.destination, "Siem Reap")
        _, _, answer = self.submit("Find sights in Phnom Penh and Siem Reap.")
        self.assertIn("one destination at a time", answer)
        _, _, answer = self.submit("Find sights in ratanakiri.")
        self.assertIn("not covered", answer)

    def test_vague_waterfront_request_asks_location_and_place_type(self):
        request, _, answer = self.submit("Could you suggest a quiet place around the river?")
        self.assertIn("Which destination", answer)
        self.assertIn("attraction, a place to stay", answer)
        self.assertIsNone(request.destination)

    def test_named_alias_ticket_and_unknown_price(self):
        _, scope, answer = self.submit(
            "Find me an admission ticket to visit Lotus Archive for $0. I am a foreign adult.",
        )
        self.assertIn("City Media Library", answer)
        self.assertIn("Phnom Penh", answer)
        self.assertIn("$10", answer)
        self.assertIn("above your $0", answer)
        self.assertIn(self.archive.ticket_conditions, answer)
        self.assertIn(("View source", self.archive.source_url), scope.links)
        _, _, answer = self.submit("How much is admission to River Pavilion for foreign visitors?")
        self.assertIn("international visitors: not listed", answer)
        _, _, answer = self.submit("Is admission to Lotus Archive free for a child?")
        self.assertIn("Children under 10 enter free", answer)
        self.assertIn("standard admission", answer)
        self.assertNotIn("above your $0", answer)

    def test_unknown_named_factual_target_disclosed_without_invented_links(self):
        _, scope, answer = self.submit("Find me the opening days for the Moth Telescope Museum in Phnom Penh.")
        self.assertIn("Moth Telescope Museum", answer)
        self.assertIn("couldn’t find", answer)
        self.assertFalse(scope.links)

    def test_clock_formats_and_overnight_hours(self):
        text = "7:30 p.m., 7:30 A. M., 12 am, noon, 12 p.m., midnight, 21:05"
        self.assertEqual([_clock_minutes(match) for match in CLOCK.finditer(text)], [1170, 450, 0, 720, 720, 0, 1265])
        request, _, answer = self.submit("Plan one 45-minute visit in Phnom Penh from 11:30 p.m. to 1:00 a.m.")
        self.assertIsNone(answer)
        self.assertEqual((request.stops, request.visit_minutes, request.available_minutes), (1, 45, 90))
        self.assertEqual((request.start_minute, request.end_minute), (1410, 1500))
        self.assertIsNone(fit_visit(self.archive, request, 0, 0))
        visit = fit_visit(self.pavilion, request, 0, 0)
        self.assertEqual((visit.start, visit.end), (1410, 1455))
        night_only = replace(self.pavilion, open_days="Mon", opening_hours="22:00–01:00")
        request.weekday = 0
        self.assertIsNotNone(fit_visit(night_only, request, 0, 0))
        request.weekday = 1
        self.assertIsNone(fit_visit(night_only, request, 0, 0))
        request, _, answer = self.submit("Plan a trip in Phnom Penh from 22:30 to 02:00.")
        self.assertIsNone(answer)
        self.assertEqual((request.start_minute, request.end_minute), (1350, 1560))

    def test_impossible_itinerary_retains_constraints_for_follow_up(self):
        request, _, answer = self.submit("Build a Phnom Penh itinerary with three 40-minute visits from noon to 1 pm.")
        self.assertEqual((request.stops, request.visit_minutes, request.available_minutes), (3, 40, 60))
        self.assertIn("120 minutes before transfers", answer)
        self.assertIn("allows 60 minutes", answer)
        request, _, answer = self.submit("Only one stop instead.", request)
        self.assertIsNone(answer)
        self.assertEqual((request.stops, request.visit_minutes), (1, 40))
        _, _, answer = self.submit("Plan two stops in Phnom Penh, 45 minutes each, from noon to 1:30 pm.")
        self.assertIn("minimum 20-minute planning buffer", answer)

    def test_live_event_separates_hours_from_show_time(self):
        _, scope, answer = self.submit("Is Village Circus sold out tonight? Is there a show at 8 p.m.?")
        self.assertIn("ticket availability", answer)
        self.assertIn("performance times", answer)
        self.assertIn("20:00", answer)
        self.assertNotIn(self.theatre.opening_hours, answer)
        self.assertIn(("View source", self.theatre.source_url), scope.links)

    def test_narrow_grounded_results_keep_distinct_facts_without_padding(self):
        text = "Find an attraction in Phnom Penh where visitors can consult collections of earlier recordings."
        request, _, answer = self.submit(text)
        self.assertIsNone(answer)
        ranker = Mock()
        ranker.rank.side_effect = lambda candidates, *_args, **_kwargs: candidates
        result = recommend_trip(self.catalogue, ranker, request)
        self.assertEqual(result.attractions, [self.archive])
        generate = Mock()
        evidence = explain_with_status(generate, request.interest, self.archive)
        generate.assert_not_called()
        self.assertIn("historical films and sound archives.", evidence.text)
        self.assertIn("available for public access.", evidence.text)


if __name__ == "__main__":
    unittest.main()
