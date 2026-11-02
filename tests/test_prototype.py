import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tourism_chatbot.schemas import UserPreferences
from tourism_chatbot.service import handle_message
from tourism_chatbot.chatbot.preferences import next_missing


class ConversationTests(unittest.TestCase):
    def test_complete_edit_and_restart(self):
        preferences = UserPreferences()
        for answer in ("Siem Reap", "history, culture, history", "0", "1.5 hours"):
            handle_message(preferences, answer)
        self.assertIsNone(next_missing(preferences))
        self.assertEqual(preferences.interests, ["history", "culture"])
        self.assertEqual(preferences.admission_budget_usd, 0)
        self.assertEqual(preferences.available_time_minutes, 90)
        handle_message(preferences, "edit budget")
        handle_message(preferences, "$12.50")
        self.assertEqual(preferences.admission_budget_usd, 12.5)
        self.assertEqual(preferences.destination, "Siem Reap")
        handle_message(preferences, "restart")
        self.assertEqual(preferences, UserPreferences())

    def test_invalid_answers_do_not_advance(self):
        preferences = UserPreferences()
        handle_message(preferences, "Paris")
        self.assertEqual(next_missing(preferences), "destination")
        handle_message(preferences, "Kep")
        handle_message(preferences, "unknown")
        self.assertEqual(next_missing(preferences), "interests")
        handle_message(preferences, "nature")
        for answer in ("-5", "nan", "5000 KHR", "10 or 20"):
            handle_message(preferences, answer)
            self.assertIsNone(preferences.admission_budget_usd)
        handle_message(preferences, "free")
        for answer in ("0", "-2 hours", "tomorrow", "2 hours 30 minutes"):
            handle_message(preferences, answer)
            self.assertIsNone(preferences.available_time_minutes)

    def test_sessions_are_independent(self):
        first, second = UserPreferences(), UserPreferences()
        handle_message(first, "Kampot")
        self.assertIsNone(second.destination)


if __name__ == "__main__":
    unittest.main()
