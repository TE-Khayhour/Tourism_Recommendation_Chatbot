"""Check whether catalogue text supports a requested activity before ranking."""

import re

from tourism_chatbot.chatbot.intent import ACTIVITY_HOURS, ACTIVITY_TYPES, QUIET
from tourism_chatbot.recommendation.itinerary import overlaps_hours


SCENIC_VIEWS = (
    r"scenic|panoramic|picturesque|viewpoints?|observation towers?|sweeping views?|"
    r"(?:coastal|mountain|river|golden-hour|sunset) views?"
)
SCENERY = rf"{SCENIC_VIEWS}|mountains?|valleys?|forests?|rainforests?|mangroves?|waterfalls?|lagoons?|beach(?:es)?|coves?"
RECREATION = (
    r"entertainment|recreation|leisure|amusement|cinemas?|bowling|arcades?|sports|"
    r"safaris?|zoos?|walking streets?|shopping malls?|riverside promenades?|family activity spaces"
)
PERFORMANCE_ACTIVITIES = {"circus", "performance"}
FLEXIBLE_ACTIVITIES = {"photography", "landscape photography", "scenic sightseeing", "quiet setting", "relaxation", "recreation"}
ISLAND_LOCATION_REQUEST = re.compile(
    r"\b(?:on\s+(?:an?\s+|the\s+)?islands?|island[ -](?:snorkel\w*|attractions?|sights?|spots?))\b", re.I,
)

EVIDENCE = {
    **ACTIVITY_TYPES,
    "nightlife": r"night[ -]?life|(?:night|dance)clubs?|(?:cocktail|sports|live music) bars?",
    "hiking": r"hik(?:e|es|ing)|trek(?:s|king)?|forest trails?",
    "photography": r"photograph(?:y|ing)|photogenic|photo (?:spots?|opportunities)",
    "shopping": r"shopping|markets?|souvenirs?|handicraft stalls?",
    "outdoor activities": r"hik(?:e|es|ing)|trekking|trails?|swim(?:ming)?|kayak(?:ing)?|cycling|picnic|outdoor activities",
    "evening sightseeing": (
        r"(?:illuminated|lit up) at night|(?:evening|night(?:time)?) "
        r"(?:walks?|strolls?|relaxation|views?|sightseeing|atmosphere)|(?:sunset|sun set) (?:view\w*|photograph\w*)"
    ),
    "circus": r"circus|circuses",
    "performance": r"performing arts|live (?:circus|music|shows?|performances?)|performances?|concerts?",
    "indoor activities": r"indoors?|shopping malls?|cinemas?|bowling|theat(?:re|er)s?|galler(?:y|ies)|exhibition halls?|casinos?",
    "sunrise": r"sunrise|sun rise",
    "sunset": r"sunset\s+(?:view\w*|photograph\w*|boat tours?)|views? (?:at|of) sunset|sun\s+set",
}
CONTEXT = {
    "photography": SCENIC_VIEWS,
    "landscape photography": SCENERY,
    "scenic sightseeing": SCENERY,
    "recreation": RECREATION,
    "relaxation": rf"{QUIET}|riverside promenades?|gardens?|picnic areas?|beach(?:es)?|countryside|lake views?",
    "quiet setting": QUIET,
}

ACTIVITY_QUERIES = {
    "snorkeling": "Snorkeling, coral reefs and underwater viewing.",
    "evening activities": "Evening things to do: indoor shopping and leisure, night markets, waterfront walks, illuminated landmarks, performances and recreation.",
    "photography": "Scenic photography, landscape features, viewpoints and distinctive views.",
    "landscape photography": "Landscape photography: waterfalls, mountains, coastal scenery, forest views and viewpoints.",
    "recreation": "Fun things to do: entertainment, sports, family recreation, shopping and visitor activities.",
    "indoor activities": "Indoor visitor activities: shopping malls, entertainment venues, galleries and exhibitions.",
}


def island_location(place):
    """Use location and type fields. Island references in descriptions may be ferry destinations."""
    location = re.sub(rf"\b{re.escape(place.destination)}\b", "", f"{place.area}, {place.district}", flags=re.I)
    return bool(re.search(r"\b(?:islands?|archipelago)\b", f"{location}, {place.sub_category}", re.I)
                or re.search(r"\bkoh\s+[^\W\d_]", location, re.I))


def activity_evidence(place, activity):
    """Require recorded activity details or suitable context for a broad interest."""
    direct = EVIDENCE.get("photography" if activity == "landscape photography" else activity)
    if direct and re.search(
        rf"\b(?:no|without)\s+(?:{direct})\b|\b(?:{direct})\s+(?:is\s+|are\s+)?(?:prohibited|forbidden|not allowed)\b",
        place.description, re.I,
    ):
        return False
    if activity == "nightlife" and re.search(r"^(?:bars?|pubs?|nightclubs?)$", place.sub_category, re.I):
        return True
    if activity == "recreation" and place.category == "Museum & Memorial":
        return False
    return any(re.search(rf"\b(?:{pattern})\b", place.search_text, re.I)
               for pattern in (direct, CONTEXT.get(activity)) if pattern)


def venue_group(place):
    """Use recognizable venue types for diversity within a broad shortlist."""
    label = f"{place.category}. {place.sub_category}"
    for group, pattern in (
        ("Shopping and indoor leisure", r"shopping mall|shopping cent(?:er|re)"),
        ("Walking streets and markets", r"walking street|market"),
        ("Performances", r"performing arts|live circus"),
        ("Nightlife", r"nightlife|casino"),
        ("Waterfront and outdoor sightseeing", r"riverside promenade|nature & ecotourism|beach & island"),
        ("Landmarks", r"landmark|monument"),
        ("Galleries and museums", r"gallery|museum"),
    ):
        if re.search(pattern, label, re.I):
            return group
    return place.sub_category or place.category


def broad_activity_group(place):
    group = venue_group(place)
    if activity_evidence(place, "nightlife"):
        return "Nightlife"
    if group in {"Waterfront and outdoor sightseeing", "Landmarks"}:
        return "Sightseeing"
    return group


def activity_matches(place, activity, weekday, start, end):
    if activity and not activity_evidence(place, activity):
        return False
    if activity in ACTIVITY_HOURS:
        first, last = ACTIVITY_HOURS[activity]
        start, end = max(start if start is not None else 0, first), min(end if end is not None else 1440, last)
    if activity == "nightlife" and start is None and end is None:
        start, end = 17 * 60, 1440
    if activity == "evening sightseeing" and start is not None and start >= ACTIVITY_HOURS["sunset"][1]:
        # A sunset-only listing does not establish sightseeing after dark.
        if not re.search(r"\b(?:evening|night(?:time)?)\b", f"{place.sub_category}. {place.description}", re.I):
            return False
    if weekday is None and start is None and end is None:
        return True
    return overlaps_hours(place, weekday, start if start is not None else 0, end if end is not None else 1440)


def separate_activity_hours(place):
    """Return true where general venue hours do not establish the activity's schedule."""
    return bool(re.search(
        r"performing arts|live circus|sunset boat tours?|individual venues|different facilities|"
        r"cinemas?|bowling|animal shows?|occasional performances?|scheduled (?:shows?|performances?)",
        f"{place.sub_category}. {place.description}. {place.ticket_conditions}", re.I,
    ))
