"""Summarize trip preferences and recommendations already shown in this chat."""

import re
from tourism_chatbot.recommendation.trip import admission_total, listed_admissions


SUMMARY_REQUEST = re.compile(
    r"(?:please\s+|(?:can|could|would)\s+you\s+)?"
    r"(?:summari[sz]e|recap|give me a summary of)\s+(?:(?:my|our|the|this)\s+)?"
    r"(?:trip|plan|itinerary)(?:\s+so far)?[.!?]*", re.I,
)
SECTION_NAMES = {"attractions": "Sightseeing", "accommodations": "Accommodation", "food": "Food"}
ADMISSION_FOLLOWUP = re.compile(
    r"(?:(?:how much (?:would|does|will) (?:it|that|this|we|i)\s+(?:cost|spend|pay)|"
    r"how much (?:do|will|would) (?:they|these|those|all of them) cost|"
    r"(?:what is|what['’]s) the (?:total |admission )?cost (?:for|of) (?:these|those|them)))"
    r"(?:\s+(?:for|in)\s+(?:1|one|a|the same)\s+day)?[.!?]*", re.I,
)
SCHEDULE_REFERENCE = re.compile(
    r"\b(?:schedule|fit|plan)\b(.{0,55}?)\b(?:them|those|these|the same places|the same attractions)\b", re.I,
)


def latest_attractions(request, messages):
    for message in reversed(messages):
        if (message.get("destination"), message.get("trip_revision")) != (request.destination, request.trip_revision):
            continue
        result = message.get("results")
        if result is not None and "attractions" in message.get("sections", ()):
            return result if result.attractions else None
    return None


def summarize_admission(request, result, message):
    if result is None:
        return "Which attractions should I price? I can use the last recommendations for your current destination."
    one_day = bool(re.search(r"\b(?:1|one|a|the same)\s+day\b", message, re.I)) or (
        result.plan is None and request.same_day_visits
    )
    days = ([result.attractions] if one_day else
            [[visit.place for visit in day] for day in result.plan] if result.plan else None)
    lines = ["Listed admission for " + ", ".join(place.name for place in result.attractions) + "."]
    for visitor in (request.visitor,) if request.visitor else ("local", "foreign"):
        price = admission_total(days, visitor) if days else listed_admissions(result.attractions, visitor)
        label = "Cambodian" if visitor == "local" else "international"
        estimate = "unavailable because ticket information is missing" if price is None else f"${price:g}"
        lines.append(f"Estimated admission per {label} visitor · {estimate}.")
        if price is not None and request.travellers and request.travellers > 1 and not request.children:
            lines.append(f"Estimated admission for {request.travellers} {label} visitors · ${price * request.travellers:g}.")
        if days is None and (same_day := result.same_day_admission.get(visitor)) is not None:
            lines.append(f"If visited on one eligible day, estimated admission per {label} visitor · ${same_day:g}.")
    if one_day:
        lines.append("This estimate assumes the selected places are visited on the same day and applies listed shared-ticket rules.")
    elif days is None:
        lines.append("A shared-ticket discount can depend on which days you visit.")
    lines.append("Allow separately for transport, meals, stays and optional charges. Check current ticket conditions.")
    return "\n".join(lines)


def summarize_trip(request, messages):
    destination = request.trip_destination or request.destination
    if not destination:
        return "Choose a destination to start your trip. I can summarize plans and suggestions as we go."
    preferences = []
    if request.days:
        preferences.append(f"{request.days} {'day' if request.days == 1 else 'days'}")
    elif request.same_day_visits:
        preferences.append("same-day attraction visits")
    if request.nights is not None:
        preferences.append(f"{request.nights} {'night' if request.nights == 1 else 'nights'}")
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
            elif search.stay_budget_basis == "stay":
                unit = "for the stay"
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
