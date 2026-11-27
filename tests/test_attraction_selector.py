"""Streamlit widget and conversation behavior with lightweight ranking resources."""

import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "app")]

import chat_view
from tourism_chatbot.catalogue import Catalogue, FoodPlace
from tourism_chatbot.chatbot.engine import TripRequest
from tourism_chatbot.recommendation.encoder_selection import DEFAULT_ATTRACTION_ENCODER, EXPANDED_ENCODER


class AttractionSelectorTests(unittest.TestCase):
    def setUp(self):
        self.directory = self.enterContext(TemporaryDirectory())
        workbook = Path(self.directory) / "catalogue.xlsx"
        workbook.touch()
        self.enterContext(patch.dict(os.environ, {"EXPLORE_CAMBODIA_ATTRACTION_ENCODER": ""}))
        self.enterContext(patch.object(chat_view, "WORKBOOK", workbook))
        catalogue = SimpleNamespace(destinations=("Siem Reap",))
        self.enterContext(patch.object(chat_view, "read_catalogue", return_value=catalogue))
        self.original = self.enterContext(patch.object(chat_view, "_load_original_index", return_value=object()))
        self.expanded = self.enterContext(patch.object(chat_view, "_load_expanded_index", return_value=object()))
        self.app = AppTest.from_file(str(ROOT / "app/main.py")).run()
        self.assertFalse(self.app.exception)

    def choose(self, mode):
        self.app.sidebar.selectbox(key="attraction_encoder").select(mode).run()
        self.assertFalse(self.app.exception)

    def assert_active(self, mode):
        indicator = f"Active attraction encoder: {chat_view.ATTRACTION_ENCODER_LABELS[mode]}"
        self.assertIn(indicator, [element.value for element in self.app.sidebar.caption])
        self.assertEqual(self.app.session_state["active_attraction_encoder"], mode)

    def test_initial_welcome_does_not_load_an_encoder(self):
        self.assertEqual(self.app.sidebar.selectbox(key="attraction_encoder").value, DEFAULT_ATTRACTION_ENCODER)
        self.assertIn("The attraction encoder loads on the first recommendation.",
                      [element.value for element in self.app.sidebar.caption])
        self.assertTrue(any("Explore Cambodia" in element.value for element in self.app.get("html")))
        self.original.assert_not_called()
        self.expanded.assert_not_called()

    def seed_conversation(self):
        self.app.session_state["pilot_request"] = TripRequest(
            destination="Siem Reap", available_minutes=240, visitor="foreign",
            pending_follow_up="trip_duration", trip_budget=70, uncovered_destination="Takeo",
        )
        self.app.session_state["pilot_messages"] = [{"role": "assistant", "content": "Old attraction cards"}]

    def test_round_trip_switch_starts_fresh_conversation(self):
        self.app.sidebar.checkbox(key="use_local_qwen").uncheck().run()
        for mode in (EXPANDED_ENCODER, DEFAULT_ATTRACTION_ENCODER, EXPANDED_ENCODER):
            self.seed_conversation()
            self.choose(mode)
            self.assert_active(mode)
            self.assertFalse(self.app.session_state["pilot_messages"])
            self.assertEqual(self.app.session_state["pilot_request"], TripRequest())
            self.assertFalse(self.app.sidebar.checkbox(key="use_local_qwen").value)
            self.assertTrue(any("new conversation has started" in element.value for element in self.app.sidebar.info))
        self.seed_conversation()
        self.app.sidebar.button[0].click().run()
        self.assertEqual(self.app.session_state["pilot_request"], TripRequest())
        self.assertFalse(self.app.session_state["pilot_messages"])
        self.assert_active(EXPANDED_ENCODER)

    def test_switch_with_fallback_resets_conversation_and_reports_actual_original(self):
        self.expanded.return_value = None
        self.seed_conversation()
        self.choose(EXPANDED_ENCODER)
        self.assert_active(DEFAULT_ATTRACTION_ENCODER)
        self.assertFalse(self.app.session_state["pilot_messages"])
        self.assertEqual(self.app.session_state["pilot_request"], TripRequest())
        self.assertTrue(any("expanded checkpoint could not load" in element.value for element in self.app.sidebar.warning))

    def test_checkpoint_replacement_invalidates_cached_fallback(self):
        checkpoint = Path(self.directory) / "checkpoint"
        checkpoint.mkdir()
        with (
            patch.dict(os.environ, {"EXPLORE_CAMBODIA_EXPANDED_ENCODER_PATH": str(checkpoint)}),
            patch.object(chat_view, "EXPANDED_FILES_SHA256", {"model.safetensors": "fixture"}),
            patch.object(chat_view, "load_expanded_index", side_effect=[None, object()]) as loader,
        ):
            with patch.object(chat_view, "_load_expanded_index", self.real_expanded_cache):
                self.choose(EXPANDED_ENCODER)
                self.assert_active(DEFAULT_ATTRACTION_ENCODER)
                self.app.run()
                self.assertEqual(loader.call_count, 1)
                self.seed_conversation()
                (checkpoint / "model.safetensors").write_bytes(b"restored")
                self.app.run()
                self.assert_active(EXPANDED_ENCODER)
                self.assertEqual(self.app.session_state["pilot_request"], TripRequest())
                self.assertEqual(loader.call_count, 2)

    def test_priced_food_disclosure_is_visible_and_in_copyable_reply_for_either_encoder(self):
        food = FoodPlace(
            place_id="cafe", name="Garden Cafe", destination="Siem Reap", kind="Restaurant",
            cuisine="Cambodian, vegetarian", dining_style="", environment="", meals="Lunch",
            vegan_friendly=True, district="", area="", opening_hours="", open_days="",
            price_unit="per_person", min_price_usd=4, max_price_usd=9,
            map_url=None, website_url=None, source_url=None, verification_status="", date_checked="",
        )
        self.original.return_value = SimpleNamespace(rank=lambda records, *_args, **_kwargs: list(records))
        self.app.sidebar.checkbox(key="use_local_qwen").uncheck().run()
        with patch.object(chat_view, "read_catalogue", return_value=Catalogue([], [], [food])):
            for mode in (DEFAULT_ATTRACTION_ENCODER, EXPANDED_ENCODER):
                if mode == EXPANDED_ENCODER:
                    self.choose(mode)
                self.app.chat_input[0].set_value("Find vegetarian restaurants in Siem Reap.").run()
                self.assertFalse(self.app.exception)
                reply = self.app.session_state["pilot_messages"][-1]
                self.assertEqual(reply["results"].food, [food])
                self.assertEqual(reply["content"].count(chat_view.FOOD_NOTE), 1)
                self.assertTrue(any(chat_view.FOOD_NOTE in element.value
                                    for element in self.app.chat_message[-1].get("text")))

    real_expanded_cache = staticmethod(chat_view._load_expanded_index)
