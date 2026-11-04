"""Rank by unique interest overlap; break ties by ascending attraction ID."""
from tourism_chatbot.schemas import Attraction, Recommendation, UserPreferences


def rank_by_interest(eligible: list[Attraction], preferences: UserPreferences) -> list[Recommendation]:
    interests = {value.casefold() for value in preferences.interests}

    def matches(item):
        return sorted(interests & {value.casefold() for value in item.categories})

    ordered = sorted(eligible, key=lambda item: (-len(matches(item)), item.attraction_id))
    results = []
    for item in ordered[:3]:
        overlap = matches(item)
        explanation = ("Matches your interests in " + ", ".join(overlap) + ". "
                       if overlap else "No direct interest match. ")
        explanation += "Fits your selected destination, admission budget, and available visit time."
        results.append(Recommendation(
            attraction_id=item.attraction_id, name=item.name, destination=item.destination,
            admission_cost=item.admission_cost, currency=item.currency,
            ticket_category=item.ticket_category, estimated_visit_minutes=item.estimated_visit_minutes,
            explanation=explanation, matched_interests=overlap, score=float(len(overlap)),
            admission_note=item.admission_note, source_url=item.source_url,
        ))
    return results
