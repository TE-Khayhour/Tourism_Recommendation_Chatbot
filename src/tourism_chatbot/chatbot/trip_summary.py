"""Summarize trip preferences and recommendations already shown in this chat."""

import re


SUMMARY_REQUEST = re.compile(
    r"(?:please\s+|(?:can|could|would)\s+you\s+)?"
    r"(?:summari[sz]e|recap|give me a summary of)\s+(?:(?:my|our|the|this)\s+)?"
    r"(?:trip|plan|itinerary)(?:\s+so far)?[.!?]*", re.I,
)
SECTION_NAMES = {"attractions": "Sightseeing", "accommodations": "Accommodation", "food": "Food"}


def summarize_trip(request, messages):
    destination = request.trip_destination or request.destination
    if not destination:
        return "Choose a destination to start your trip. I can summarize plans and suggestions as we go."
    preferences = []
    if request.days:
        preferences.append(f"{request.days} {'day' if request.days == 1 else 'days'}")
    if request.travellers:
        preferences.append(f"{request.travellers} {'traveller' if request.travellers == 1 else 'travellers'}")
    if request.visitor:
        preferences.append("Cambodian visitor prices" if request.visitor == "local" else "international visitor prices")
    lines = [f"Trip summary for {destination}"]
    if preferences:
        lines.append(" · ".join(preferences) + ".")
    if request.interest:
        lines.append(f"Sightseeing interests · {request.interest}.")
    if request.excluded_categories or request.excluded_places or request.excluded_activities:
        excluded = ", ".join((*request.excluded_categories, *request.excluded_places, *request.excluded_activities))
        lines.append(f"Sightseeing exclusions · {excluded}.")
    food = request.searches.get("food")
    if food and food.query:
        lines.append(f"Food preference · {food.query}.")
    for section, label in SECTION_NAMES.items():
        search = request.searches.get(section)
        if search is None or search.budget is None:
            continue
        if section == "attractions":
            unit = "total admission per visitor" if request.admission_total else "per visitor, per attraction"
        elif section == "accommodations":
            unit = f"per {search.price_unit}" if search.price_unit else ""
            if search.nightly_budget:
                unit = f"{unit} per night".strip()
        else:
            unit = f"per {search.price_unit or 'person'}"
        bound = "under" if search.strict_budget else "up to"
        price = f"{bound} USD {search.budget:g} {unit}".strip()
        lines.append(f"{label} budget · {price}.")
    if request.trip_budget is not None:
        bound = "under" if request.strict_trip_budget else "up to"
        lines.append(f"Overall trip budget · {bound} USD {request.trip_budget:g}.")

    recent = {}
    for message in reversed(messages):
        if (message.get("destination") != destination or message.get("trip_revision") != request.trip_revision
                or message.get("results") is None):
            continue
        for section in message.get("sections", ()):
            if section == "accommodations" and message.get("travellers") != request.travellers:
                continue
            if "searches" in message and message["searches"].get(section) != request.searches.get(section):
                continue
            recent.setdefault(section, message["results"])
    for section, label in SECTION_NAMES.items():
        result = recent.get(section)
        if result is None:
            lines.append(f"{label} · Yet to be planned for {destination}.")
            continue
        if section == "attractions" and result.plan and any(result.plan):
            for day, visits in enumerate(result.plan, 1):
                names = ", ".join(visit.place.name for visit in visits)
                lines.append(f"Day {day} · {names or 'Open day'}.")
            continue
        places = getattr(result, section)
        if places:
            lines.append(f"{label} · {', '.join(place.name for place in places)}.")
        elif section == "food" and result.food_alternatives:
            names = ", ".join(place.name for place in result.food_alternatives)
            lines.append(f"Food · Conditional per-dish options at {names}. Meal totals need confirmation.")
        else:
            lines.append(f"{label} · The last search found no matches in {destination}.")
    return "\n".join(lines)
