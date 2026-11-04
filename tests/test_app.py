import unittest
from pathlib import Path
from streamlit.testing.v1 import AppTest


class InterfaceTests(unittest.TestCase):
    def test_results_update_and_reset(self):
        app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app/main.py")).run(timeout=20)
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
