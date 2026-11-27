"""Read explicit exclusions and practical limits separately from positive search text."""

from dataclasses import dataclass
import re


EXCLUSION_TYPES = {
    "museum": r"museums?",
    "genocide museum": r"genocid(?:e|al)\s+(?:museums?|memorials?|cent(?:er|re)s?)",
    "mall": r"(?:shopping\s+)?malls?|shopping\s+cent(?:er|re)s?",
    "night market": r"night[ -]markets?",
    "market": r"markets?",
    "memorial": r"memorials?",
    "temple": r"temples?|pagodas?|wat|prasat",
    "park": r"parks?",
    "beach": r"beach(?:es)?",
    "waterfall": r"waterfalls?",
    "walking": r"walking streets?|hiking|trekking|long walks?",
    "shopping": r"shopping",
    "nature": r"nature|ecotourism",
    "history": r"history|historic(?:al)?(?:\s+(?:attractions?|sites?|places?))?",
    "entertainment": r"entertainment|recreation",
    "casino": r"casinos?",
    "bar": r"bars?|pubs?",
}
VENUE_SECTIONS = {
    "accommodations": r"hotels?|hostels?|resorts?|accommodations?",
    "food": r"food|restaurants?",
    "attractions": r"attractions?",
}
ACTIVITY_TYPES = {
    "snorkeling": r"snorkel(?:l?ing|s)?",
    "swimming": r"swim(?:ming|s)?", "cycling": r"cycl(?:e|ing)|biking", "kayaking": r"kayak(?:ing|s)?",
    "hiking": r"hik(?:e|es|ing)|trek(?:s|king)?",
    "sunset": r"sunsets?|sun\s+set", "sunrise": r"sunrises?|sun\s+rise",
    "photography": r"photograph(?:y|s|ing|ic)?|photos?|pictures?",
    "nightlife": r"night[ -]?life|clubs? and bars?",
    "shopping": r"shopping|shop for|buy souvenirs?",
    "circus": r"circus(?:es)?",
    "performance": r"performances?|concerts?|live music|(?:watch|see|catch)\s+(?:a\s+|some\s+)?shows?",
    "indoor activities": r"indoors?|rainy[- ]day activities",
    "outdoor activities": r"outdoor (?:activities|adventures?|recreation)",
    "recreation": r"fun|entertainment|recreat(?:ion|ional)|leisure|amusement",
    "relaxation": r"relax(?:ing|ation)?|unwind",
    "scenic sightseeing": r"scenic (?:sightseeing|places?|views?|spots?)|panoramic views?|viewpoints?",
}
ACTIVITY_REQUEST = re.compile(r"\b(?:" + "|".join(ACTIVITY_TYPES.values()) + r")\b", re.I)
SNORKEL_MASK = re.compile(r"\bmasks?\b", re.I)
UNDERWATER = re.compile(r"\b(?:underwater|(?:under|below|beneath)\s+(?:the\s+)?(?:water(?:['’]s surface)?|surface))\b", re.I)
WATER_CONTEXT = re.compile(r"\b(?:underwater|water|ocean|sea|coral|reefs?|islands?|beach(?:es)?)\b", re.I)
ACTIVITY_HOURS = {"sunrise": (5 * 60, 7 * 60), "sunset": (16 * 60, 19 * 60)}
QUIET = r"quiet|peaceful|tranquil|serene|away from (?:the )?(?:busy|crowded) (?:tourist )?areas"
CUISINE_TYPES = {
    "khmer": r"khmer|cambodian", "western": r"western", "seafood": r"seafood",
    "thai": r"thai", "chinese": r"chinese", "vietnamese": r"vietnamese",
    "japanese": r"japanese", "korean": r"korean", "italian": r"italian",
    "french": r"french", "indian": r"indian", "asian": r"asian", "international": r"international",
}
DORMITORY = r"(?:shared\s+)?(?:dorm(?:itor(?:y|ies)|s)?|bunk beds?)"
STAY_ENVIRONMENTS = {
    "riverside": r"riverfront|riverside|river view", "quiet": r"quiet|peaceful|relax(?:ed|ing)|tranquil",
    "beachfront": r"beachfront|ocean view|beachside", "family": r"family[- ]friendly",
}
EXCLUDE_PREFIX = re.compile(
    r"\b(?:(?:do\s+not|don['’]t|would\s+rather\s+not|prefer\s+not\s+to)\s+"
    r"(?:(?:really|particularly)\s+)?(?:want(?:\s+to)?|like|visit|see|go\s+to|include|recommend)|"
    r"not\s+(?:really\s+)?interested\s+in|(?:please\s+)?(?:avoid|exclude|skip)|"
    r"somewhere\s+other\s+than|without(?!\s+spending\b)|except|rather\s+than|instead\s+of|no(?=\s+(?:more\s+)?(?:"
    + "|".join((*EXCLUSION_TYPES.values(), *ACTIVITY_TYPES.values(), *CUISINE_TYPES.values(),
                *VENUE_SECTIONS.values(), DORMITORY)) + r")\b))\s+",
    re.I,
)
EXCLUDE_END = re.compile(
    r"[.!?;]|\band\s+(?=(?:please\s+)?(?:recommend|find|show|suggest|plan)\b)|"
    r"\s*,\s*(?=(?:please\s+)?(?:recommend|find|show|suggest|plan)\b)|\s+\b(?:but|except)\s+|"
    r"\s+(?=(?:on\s+(?:Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)days?|"
    r"(?:at|after|before)\s+\d|(?:at|late at)\s+night|in\s+the\s+evening)\b)",
    re.I,
)
EXCLUDE_ITEM = re.compile(r"\s*(?:,|\b(?:or|nor|and)\b)\s*", re.I)
MOBILITY_CUE = re.compile(r"\b(?:walk(?:ing|s)?|stairs?|standing|wheelchair|mobility|step[- ]free|stamina)\b", re.I)
LIMITED_WALKING = re.compile(
    r"\b(?:(?:can(?:not|['’]t)|unable\s+to|struggle\s+to|difficulty|hard\s+to|not\s+able\s+to)"
    r"\b[^.!?;]{0,28}\b(?:walk|stand|climb)\b|"
    r"(?:limited|reduced)\s+mobility|(?:minimal|little|short)\s+(?:walking|walks)|"
    r"(?:avoid|no|without|less)\s+(?:long\s+walks?|stairs)|wheelchair(?:[- ]accessible)?|step[- ]free)\b",
    re.I,
)
SENTENCE_BREAK = re.compile(
    r"(?<=[!?])\s+|(?<=\.)\s+(?=[A-Za-z])|;\s*|"
    r"\s+(?:and|but)\s+(?=(?:i|we)\s+(?:like|prefer|want|would like)\b)",
    re.I,
)
CLEAR = re.compile(
    r"\b(?:clear|remove|forget|reset)\s+(?:my\s+|the\s+)?"
    r"(destination|exclusions?|excluded cuisines|(?:admission|nightly|meal)\s+budget|budget|"
    r"(?:positive\s+)?interests?|(?:visit\s+)?time|"
    r"(?:attraction\s+)?count|visitor\s+type|(?:walking|mobility)\s+(?:limit|constraint))"
    r"\b|\bno\s+(budget limit|exclusions)\b", re.I,
)
TOPIC_CUE = re.compile(
    r"\b(?:learn about|interested in|want to understand|want to explore|places? related to)\b", re.I,
)


def uses_snorkel_mask(text):
    """Recognize a mask for viewing underwater when the request supplies water context."""
    return bool(SNORKEL_MASK.search(text) and UNDERWATER.search(text) and WATER_CONTEXT.search(text)
                and not re.search(r"\b(?:scuba|free[ -]?div\w*|diving masks?)\b", text, re.I))


@dataclass(frozen=True)
class IntentEdits:
    positive: str
    excluded_categories: tuple[str, ...]
    excluded_places: tuple[str, ...]
    omit_sections: tuple[str, ...]
    limited_walking: bool
    clears: frozenset[str]
    excluded_activities: tuple[str, ...]
    excluded_cuisines: tuple[str, ...]
    private_room: bool


def _exclusion_items(text, destination_pattern):
    text = re.sub(
        r"^(?:to\s+)?(?:visiting|visit|see|go\s+to|include|recommend|(?:stay(?:ing)?|sleep(?:ing)?)\s+in)\s+",
        "", text, flags=re.I,
    )
    text = re.sub(r"\s+(?:in|around|near)\s*$", "", text, flags=re.I)
    if destination_pattern:
        text = re.sub(rf"\s+(?:in|around|near)\s+{destination_pattern.pattern}$", "", text, flags=re.I)
    # A full catalogue name can contain "and". Split only lists of known categories on that word.
    items = re.split(r"\s*(?:,|\b(?:or|nor)\b)\s*", text, flags=re.I)
    for item in items:
        parts = EXCLUDE_ITEM.split(item)
        if any(any(re.fullmatch(pattern, part.strip(), re.I)
                   for pattern in (*EXCLUSION_TYPES.values(), *ACTIVITY_TYPES.values(), *CUISINE_TYPES.values()))
               for part in parts):
            yield from parts
        else:
            yield item


def read_intent(text, mobility_quote="", destination_pattern=None):
    clears = frozenset((match[1] or match[2]).casefold() for match in CLEAR.finditer(text))
    text = CLEAR.sub(" ", text)
    categories, names, sections = [], [], []
    activities, cuisines = [], []
    private_room = False
    limited_walking = False
    cleaned = []
    for clause in SENTENCE_BREAK.split(text):
        if LIMITED_WALKING.search(clause) or (mobility_quote and mobility_quote.casefold() in clause.casefold()):
            limited_walking = True
            # Preserve an explicit search which follows the practical constraint.
            tail = re.search(r"\b(?:recommend|find|show|suggest|what places|where can)\b.+", clause, re.I)
            if not tail:
                continue
            clause = tail[0]
        while prefix := EXCLUDE_PREFIX.search(clause):
            rest = clause[prefix.end():]
            end = EXCLUDE_END.search(rest)
            boundary = end.start() if end else len(rest)
            for item in _exclusion_items(rest[:boundary].strip(" .,!?'\""), destination_pattern):
                term = re.sub(r"^(?:a|an|any|the|more)\s+", "", item.strip(), flags=re.I).casefold()
                if term in {"", "please", "thanks"}:
                    continue
                category = next((key for key, pattern in EXCLUSION_TYPES.items() if re.fullmatch(pattern, term)), "")
                section = next((key for key, pattern in VENUE_SECTIONS.items() if re.fullmatch(pattern, term)), "")
                activity = next((key for key, pattern in ACTIVITY_TYPES.items() if re.fullmatch(pattern, term)), "")
                cuisine = next((key for key, pattern in CUISINE_TYPES.items() if re.fullmatch(
                    rf"(?:{pattern})(?:[- ]style)?(?:\s+(?:restaurants?|food|cuisine|dishes))?", term,
                )), "")
                if re.fullmatch(DORMITORY + r"(?:\s+rooms?)?", term):
                    private_room = True
                elif cuisine:
                    cuisines.append(cuisine)
                elif category:
                    categories.append(category)
                elif activity:
                    activities.append(activity)
                elif section:
                    sections.append(section)
                elif not re.fullmatch(r"(?:expensive|pricey|upscale)\s+restaurants?", term):
                    names.append(term)
            clause = clause[:prefix.start()] + (rest[end.end():] if end else "")
        if re.search(r"\w", clause) and not re.fullmatch(
            r"(?:i(?: am|['’]m)?|we(?: are|['’]re)?)(?: would rather)?", clause.strip(), re.I,
        ):
            cleaned.append(clause.strip())
    return IntentEdits(
        " ".join(cleaned), tuple(categories), tuple(names), tuple(sections), limited_walking, clears,
        tuple(activities), tuple(cuisines), private_room,
    )
