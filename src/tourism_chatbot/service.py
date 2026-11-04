"""Application logic, independent of the chat interface."""

from tourism_chatbot.chatbot.conversation import next_question, welcome
from tourism_chatbot.chatbot.preferences import next_missing, parse_answer
from tourism_chatbot.schemas import UserPreferences
from tourism_chatbot.schemas import RecommendationResult
from tourism_chatbot.demo import DEMO_TICKET_CATEGORY, load_demo_catalogue
from tourism_chatbot.recommendation.filters import filter_attractions
from tourism_chatbot.recommendation.baseline import rank_by_interest


def recommend_demo(preferences: UserPreferences) -> RecommendationResult:
    eligible = filter_attractions(load_demo_catalogue(), preferences,
                                 ticket_category=DEMO_TICKET_CATEGORY)
    recommendations = rank_by_interest(eligible, preferences)
    if not recommendations:
        message = ("No eligible demo attractions were found. Try edit destination, edit budget, "
                   "or edit time. Your limits have not been relaxed.")
    else:
        message = (f"Showing {len(recommendations)} of {len(eligible)} eligible demo attractions, "
                   "ordered by matching interests. Each place fits individually; this is not a combined itinerary.")
    message += " Records with unknown costs or durations are excluded. Demo prices use USD general admission."
    return RecommendationResult(method="category_matching", score_kind="interest_overlap",
                                recommendations=recommendations, message=message, is_demo=True)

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
