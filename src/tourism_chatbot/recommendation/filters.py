"""Conservative eligibility; no implicit currency or ticket conversion."""
import math

from tourism_chatbot.chatbot.preferences import next_missing
from tourism_chatbot.schemas import Attraction, UserPreferences


def filter_attractions(catalogue: list[Attraction], preferences: UserPreferences,
                       *, ticket_category: str) -> list[Attraction]:
    if next_missing(preferences) is not None:
        raise ValueError("Complete all preferences before requesting recommendations.")
    budget = preferences.admission_budget_usd
    minutes = preferences.available_time_minutes
    if not math.isfinite(budget) or budget < 0 or not math.isfinite(minutes) or minutes <= 0:
        raise ValueError("Budget must be nonnegative and time must be positive and finite.")
    return [
        item for item in catalogue
        if item.destination.casefold() == preferences.destination.casefold()
        and item.currency == "USD"
        and item.ticket_category == ticket_category
        and item.admission_cost is not None
        and math.isfinite(item.admission_cost)
        and 0 <= item.admission_cost <= budget
        and item.estimated_visit_minutes is not None
        and math.isfinite(item.estimated_visit_minutes)
        and 0 < item.estimated_visit_minutes <= minutes
    ]
