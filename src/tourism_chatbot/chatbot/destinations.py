"""Recognize province names and compare destinations using workbook attractions."""

from functools import lru_cache
import re

from tourism_chatbot.chatbot.intent import QUIET
from tourism_chatbot.recommendation.semantic import rank_highlights


# NCDD Cambodia Gazetteer, provincial and capital names.
# https://db.ncdd.gov.kh/gazetteer/view/index.castle
PROVINCES = (
    "Banteay Meanchey", "Battambang", "Kampong Cham", "Kampong Chhnang", "Kampong Speu",
    "Kampong Thom", "Kampot", "Kandal", "Koh Kong", "Kratie", "Mondul Kiri", "Phnom Penh",
    "Preah Vihear", "Prey Veng", "Pursat", "Ratanak Kiri", "Siem Reap", "Preah Sihanouk",
    "Stung Treng", "Svay Rieng", "Takeo", "Oddar Meanchey", "Kep", "Pailin", "Tboung Khmum",
)
ALIASES = {
    "Banteay Mean Chey": "Banteay Meanchey",
    "Kracheh": "Kratie",
    "Oddar Mean Chey": "Oddar Meanchey",
    "Otdar Meanchey": "Oddar Meanchey",
    "PP": "Phnom Penh",
    "Ratanakiri": "Ratanak Kiri",
    "Rattanakiri": "Ratanak Kiri",
    "Siem Rep": "Siem Reap",
    "Sihanoukville": "Preah Sihanouk",
    "Tbong Khmum": "Tboung Khmum",
}

DISCOVERY = re.compile(
    r"\b(?:which|what)\s+(?:\w+\s+){0,2}(?:provinces?|destinations?|regions?|city|cities|part of cambodia)\b"
    r".{0,65}\b(?:recommend|suggest|visit|choose|best|better|good|suit\w*)\b"
    r"|\bwhere\s+(?:in\s+cambodia\s+)?(?:(?:should|could|would)\s+(?:i|we)\s+(?:go|visit|travel)|"
    r"(?:is\s+)?(?:best|good))\b",
    re.I,
)
PREFERENCE = re.compile(
    r"\b(?:enjoys?|likes?|loves?|interested in|looking for|(?:best|good|better) for|into)\s+(.+?)[.!?]*$", re.I,
)
THEMES = (
    (r"\b(?:beaches?|coast\w*|islands?|snorkel\w*)\b", {"Beach & Island"}),
    (r"\b(?:nature|outdoor\w*|hiking|wildlife|waterfalls?|forests?|mountains?|ecotourism)\b",
     {"Nature & Ecotourism", "Beach & Island"}),
    (r"\b(?:histor\w*|heritage|cultur\w*|temples?|museums?|architectur\w*)\b",
     {"Historical & Cultural", "Museum & Memorial"}),
)


def _compact(value):
    return re.sub(r"[-\s]+", "", value.casefold())


@lru_cache(maxsize=8)
def _province_lookup(destinations):
    canonical = {_compact(value): value for value in PROVINCES}
    canonical.update({_compact(value): value for value in destinations})
    variants = {name: name for name in (*PROVINCES, *destinations)}
    variants.update(ALIASES)
    variants.update({name.replace("Kampong", "Kompong"): name for name in PROVINCES if name.startswith("Kampong ")})
    lookup = {_compact(alias): canonical[_compact(name)] for alias, name in variants.items()}
    alternatives = [
        r"[\s-]*".join(map(re.escape, alias.split())) for alias in sorted(variants, key=len, reverse=True)
    ]
    return re.compile(r"\b(?:" + "|".join(alternatives) + r")\b", re.I), lookup


def province_mentions(text, destinations):
    """Yield the text and standardized name even for places outside workbook coverage."""
    pattern, lookup = _province_lookup(destinations)
    return [(match[0], lookup[_compact(match[0])]) for match in pattern.finditer(text)]


def discovery_query(text):
    if re.search(rf"\b(?:{QUIET})\b", text, re.I) and re.search(r"\bdestinations?\b", text, re.I):
        return "quiet destination"
    if not DISCOVERY.search(text):
        return ""
    if match := PREFERENCE.search(text):
        return match[1].strip() or "sightseeing"
    if re.search(r"\bfirst[ -]time\b", text, re.I) and not any(re.search(pattern, text, re.I) for pattern, _ in THEMES):
        return "first-time sightseeing"
    return text if any(re.search(pattern, text, re.I) for pattern, _ in THEMES) else "sightseeing"


def suggest_destinations(query, catalogue, ranker):
    """Use relevant attraction records as evidence for a short destination comparison."""
    themes = next((categories for pattern, categories in THEMES if re.search(pattern, query, re.I)), None)
    candidates = [place for place in catalogue.attractions if themes is None or place.category in themes]
    if query == "quiet destination":
        candidates = [place for place in candidates if re.search(rf"\b(?:{QUIET})\b", place.search_text, re.I)]
    if not candidates:
        return "The workbook has no attraction entries in that category. Which other interests would you consider?"
    examples = {}
    ranked = ranker.rank(candidates, query)
    if query == "first-time sightseeing":
        ranked = rank_highlights(ranked)
    for place in ranked:
        if place.destination not in examples and len(examples) == 3:
            continue
        selected = examples.setdefault(place.destination, [])
        if len(selected) < 2:
            selected.append(place)
    lines = ["Here are destinations with matching attractions in the workbook."]
    if query == "quiet destination":
        lines.append("These destinations have listings that describe a quiet setting. Crowd levels vary.")
    for destination, places in examples.items():
        evidence = ", ".join(f"{place.name} ({place.sub_category or place.category})" for place in places)
        lines.append(f"• {destination} — {evidence}")
    return "\n".join((*lines, "Which destination would you like to explore?"))
