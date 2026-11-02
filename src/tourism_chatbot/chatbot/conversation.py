from tourism_chatbot.chatbot.preferences import next_missing
from tourism_chatbot.schemas import UserPreferences

QUESTIONS = {
    "destination": "Where would you like to explore? Enter Phnom Penh, Siem Reap, Kampot, or Kep.",
    "interests": "What do you enjoy? Choose history, culture, nature, beaches, food, or adventure. Separate choices with commas, for example: history, culture.",
    "admission_budget_usd": "What is your maximum admission budget per person for an attraction, in USD? Enter a number such as 10, or 0 for free admission.",
    "available_time_minutes": "How much time do you have for an attraction visit? Try 90 minutes or 2 hours. A number without a unit means minutes.",
}


def next_question(preferences: UserPreferences) -> str:
    field = next_missing(preferences)
    if field:
        return QUESTIONS[field]
    return (
        "Your preferences are ready! Review your trip summary below. "
        "Attraction recommendations will be available once the verified catalogue and ranking model are connected. "
        "To change an answer, type edit destination, edit interests, edit budget, or edit time."
    )


def welcome() -> str:
    return "Hello! Let's find out what you would like to explore in Cambodia. " + QUESTIONS["destination"]
