import unittest
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest


ROOT = Path(__file__).resolve().parents[1]
LEGACY_UI = ROOT / "archive/guided_demo/guided_demo_ui.py"


class InterfaceTests(unittest.TestCase):
    def test_chat_reveals_new_reply_only_after_submit(self):
        app = AppTest.from_file(str(LEGACY_UI)).run(timeout=20)
        self.assertFalse(app.chat_input[0].proto.is_auto_positioned_at_bottom)
        self.assertFalse(app.get("html"))

        app.chat_input[0].set_value("Siem Reap").run()
        self.assertFalse(app.exception)
        self.assertEqual(len(app.get("html")), 1)
        self.assertEqual(len(app.chat_message), 3)

        app.run()
        self.assertFalse(app.get("html"))
        self.assertEqual(len(app.chat_message), 3)

    def test_results_update_and_reset(self):
        app = AppTest.from_file(str(LEGACY_UI)).run(timeout=20)
        for answer in ("Siem Reap", "history, culture", "20", "2 hours"):
            app.chat_input[0].set_value(answer).run()
            self.assertFalse(app.exception)
        def cards():
            return [item.value for item in app.subheader if item.value.startswith("Demo ") and item.value != "Demo recommendations for you"]
        self.assertEqual(cards(), ["Demo History Museum", "Demo Art Centre", "Demo Food Workshop"])
        self.assertTrue(any("Fictional development data" in item.value for item in app.warning))
        app.chat_input[0].set_value("edit interests").run()
        self.assertEqual(cards(), [])
        app.chat_input[0].set_value("nature, adventure").run()
        self.assertEqual(cards()[0], "Demo Adventure Trail")
        app.chat_input[0].set_value("edit budget").run()
        app.chat_input[0].set_value("0").run()
        self.assertEqual(cards(), ["Demo Nature Garden"])
        self.assertEqual(app.metric[0].value, "$0.00")
        app.chat_input[0].set_value("edit time").run()
        app.chat_input[0].set_value("10").run()
        self.assertEqual(cards(), [])
        self.assertTrue(any("No eligible demo attractions" in item.value for item in app.info))
        app.button[0].click().run()
        self.assertFalse(app.exception)
        self.assertEqual(len(app.chat_message), 1)
        self.assertEqual(len(app.metric), 0)
        self.assertEqual(cards(), [])


class ExploreCambodiaInterfaceTests(unittest.TestCase):
    def setUp(self):
        self.app = AppTest.from_file(str(ROOT / "app/main.py")).run(timeout=20)
        self.assertFalse(self.app.exception)

    def test_launch_shows_welcome_without_mode_selection(self):
        app = self.app
        self.assertFalse(app.sidebar.radio)
        self.assertFalse(app.chat_message)
        self.assertTrue(any("Your journey, your interests, your way." in node.proto.body for node in app.get("html")))
        self.assertEqual(app.chat_input[0].placeholder, "Ask me about your trip to Cambodia...")
        self.assertEqual(len([button for button in app.button if button.key and button.key.startswith("example_")]), 4)
        advanced = next(section for section in app.sidebar.expander if section.label == "Advanced Settings")
        self.assertFalse(advanced.proto.expanded)
        self.assertTrue(app.sidebar.checkbox(key="use_local_qwen").value)

    def test_example_buttons_submit_once_and_new_conversation_clears_state(self):
        app = self.app
        cards = [(button.key, button.label.split("\n\n")[1]) for button in app.button
                 if button.key and button.key.startswith("example_")]
        with patch("chat_view.process_message", return_value={"role": "assistant", "content": "Example reply."}) as process:
            for key, question in cards:
                with self.subTest(key=key):
                    process.reset_mock()
                    app.button(key=key).click().run()
                    self.assertFalse(app.exception)
                    process.assert_called_once_with(question, True)
                    self.assertEqual(len(app.chat_message), 2)
                    self.assertFalse(any(button.key and button.key.startswith("example_") for button in app.button))
                    app.run()
                    process.assert_called_once()
                    app.session_state["pilot_request"].destination = "Kep"
                    app.sidebar.button[0].click().run()
                    self.assertFalse(app.chat_message)
                    self.assertIsNone(app.session_state["pilot_request"].destination)
                    self.assertEqual(len([button for button in app.button if button.key and button.key.startswith("example_")]), 4)

    def test_typed_prompt_uses_advanced_setting_and_renders_plain_language(self):
        app = self.app
        app.sidebar.checkbox(key="use_local_qwen").uncheck().run()
        with patch("chat_view.process_message", return_value={
            "role": "assistant", "content": "The tourism workbook covers Kep.",
        }) as process:
            app.chat_input[0].set_value("What destinations are covered?").run()
            process.assert_called_once_with("What destinations are covered?", False)
            self.assertEqual(app.chat_message[-1].get("text")[0].value, "The tourism dataset covers Kep.")
        app.sidebar.button[0].click().run()
        self.assertFalse(app.sidebar.checkbox(key="use_local_qwen").value)

    def test_welcome_help_is_collapsed_and_uses_verified_categories(self):
        app = self.app
        help_section = next(section for section in app.expander if section.label == "What can I ask?")
        self.assertFalse(help_section.proto.expanded)
        self.assertEqual(help_section.selectbox(key="help_category").options, [
            "Attractions", "Accommodation", "Food", "Trip Planning", "Place Information", "Follow-up Questions",
        ])
        captions = " ".join(caption.value for caption in help_section.caption)
        for information in ("Total stay", "Per room per night", "per bed", "per person", "per dish",
                            "10 supported destinations", "Koh Kong", "live prices", "complete trip costs"):
            self.assertIn(information.casefold(), captions.casefold())

    def test_help_populates_an_editable_draft_without_loading_models_or_submitting(self):
        app = self.app
        with (
            patch("chat_view.process_message", return_value={"role": "assistant", "content": "Example reply."}) as process,
            patch("chat_view._load_original_index") as original,
            patch("chat_view._load_expanded_index") as expanded,
            patch("chat_view.load_generator") as qwen,
        ):
            app.selectbox(key="help_category").select("Accommodation").run()
            app.button(key="help_draft_question").click().run()
            self.assertFalse(app.exception)
            self.assertFalse(app.chat_message)
            self.assertTrue(app.chat_input[0].proto.set_value)
            self.assertEqual(app.chat_input[0].proto.value, "Find a riverside hotel in Kampot under $80 per room.")
            process.assert_not_called()
            original.assert_not_called()
            expanded.assert_not_called()
            qwen.assert_not_called()

            app.chat_input[0].set_value("Find a riverside hotel in Kampot under $70 per room.").run()
            process.assert_called_once_with("Find a riverside hotel in Kampot under $70 per room.", True)
            self.assertEqual(len(app.chat_message), 2)
            self.assertFalse(any(section.label == "What can I ask?" for section in app.expander))

    def test_new_conversation_clears_an_unsent_help_draft_and_keeps_settings(self):
        app = self.app
        app.sidebar.checkbox(key="use_local_qwen").uncheck().run()
        app.button(key="help_draft_question").click().run()
        self.assertTrue(app.chat_input[0].proto.value)
        app.sidebar.button[0].click().run()
        self.assertFalse(app.exception)
        self.assertFalse(app.chat_message)
        self.assertTrue(app.chat_input[0].proto.set_value)
        self.assertEqual(app.chat_input[0].proto.value, "")
        self.assertFalse(app.sidebar.checkbox(key="use_local_qwen").value)
