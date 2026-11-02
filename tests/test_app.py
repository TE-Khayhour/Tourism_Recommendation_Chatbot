import unittest
from pathlib import Path

from streamlit.testing.v1 import AppTest


class InterfaceTests(unittest.TestCase):
    def test_chat_summary_edit_and_reset(self):
        app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app/main.py")).run(timeout=20)
        self.assertFalse(app.exception)
        for answer in ("Siem Reap", "history, culture", "20", "2 hours"):
            app.chat_input[0].set_value(answer).run()
            self.assertFalse(app.exception)
        self.assertEqual(app.metric[0].value, "$20.00")
        self.assertEqual(app.metric[1].value, "120 min")
        app.chat_input[0].set_value("edit budget").run()
        self.assertEqual(len(app.metric), 0)
        app.chat_input[0].set_value("0").run()
        self.assertEqual(app.metric[0].value, "$0.00")
        app.button[0].click().run()
        self.assertFalse(app.exception)
        self.assertEqual(len(app.chat_message), 1)
        self.assertEqual(len(app.metric), 0)


if __name__ == "__main__":
    unittest.main()
