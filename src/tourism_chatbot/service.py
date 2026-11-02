"""Application logic, independent of the chat interface."""

from tourism_chatbot.chatbot.conversation import next_question, welcome
from tourism_chatbot.chatbot.preferences import next_missing, parse_answer
from tourism_chatbot.schemas import UserPreferences

EDIT_FIELDS = {
    "edit destination": "destination",
    "edit interests": "interests",
    "edit budget": "admission_budget_usd",
    "edit time": "available_time_minutes",
}


def handle_message(preferences: UserPreferences, message: str) -> str:
    command = message.strip().lower()
    if command in ("restart", "reset"):
        fresh = UserPreferences()
        preferences.__dict__.update(fresh.__dict__)
        return welcome()
    if command in EDIT_FIELDS:
        field = EDIT_FIELDS[command]
        setattr(preferences, field, [] if field == "interests" else None)
        return next_question(preferences)
    field = next_missing(preferences)
    if field is None:
        return "Your preferences are complete. Use edit destination, edit interests, edit budget, edit time, or restart."
    try:
        answer = parse_answer(field, message)
    except ValueError as error:
        return str(error)
    setattr(preferences, field, answer)
    return next_question(preferences)
