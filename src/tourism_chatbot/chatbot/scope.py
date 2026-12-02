"""Route factual and unsupported turns before recommendation preferences are updated."""

from dataclasses import dataclass
from difflib import SequenceMatcher
import re

from tourism_chatbot.catalogue import Accommodation, CataloguePlace, FoodPlace
from tourism_chatbot.chatbot.destinations import discovery_query, province_mentions
from tourism_chatbot.chatbot.intent import CUISINE_TYPES, EXCLUSION_TYPES, QUIET, read_intent
from tourism_chatbot.chatbot.engine import (
    ATTRACTION, CLOCK, DURATION, FOLLOW_UP, NUMBER, PRICE, PRICE_UNIT, RESET_REQUEST, SAME_DAY_VISITS,
    SEPARATE_VISIT_DAYS, STOPS, STRICT_PRICE, VISITOR,
    _clock_minutes, _search_section,
)
from tourism_chatbot.chatbot.explanations import relevant_details
from tourism_chatbot.recommendation.itinerary import opening_hours
from tourism_chatbot.recommendation.semantic import matches_kind
from tourism_chatbot.recommendation.trip import MIXED_STAY_PRICE, admission, shared_pass


@dataclass(frozen=True)
class TurnScope:
    message: str
    answer: str = ""
    notice: str = ""
    links: tuple[tuple[str, str], ...] = ()
    discovery: str = ""


CAPABILITIES = {
    "weather": (r"\b(?:weather forecasts?|temperature forecast|how (?:hot|cold|warm) will it be)\b"
     r"|\b(?:chance|likelihood|probability) of rain\b"
     r"|\b(?:what|how|check|tell me)\b.{0,35}\bweather\b"
     r"|\b(?:weather|rain|temperature)\b.{0,45}\b(?:today|tomorrow|this (?:week|weekend)|next week)\b"
     r"|\b(?:it\s+will|will\s+it|is\s+it\s+going\s+to|might\s+it|it\s+might)\s+rain\b",
     "I don’t have live weather forecasts. Check a weather service for your destination and dates."),
    "exchange": (r"\b(?:exchange rates?|convert.{0,50}(?:riel|khr|usd))\b",
     "I don’t have live exchange rates. Check your bank or a currency converter for the current rate."),
    "availability": (r"\b(?:rooms?|beds?|hotels?|tables?|availability|vacancy)\b.{0,55}\b(?:available|availability|vacanc\w*)\b"
     r"|\b(?:available|availability|vacanc\w*)\b.{0,55}\b(?:rooms?|beds?|hotels?|tables?|tonight)\b"
     r"|\b(?:rooms?|beds?|tables?)\s+(?:free|left)\b",
     "I don’t have live room availability. Check the property’s official website or contact it directly."),
    "transport": (r"\b(?:tuk[ -]?tuks?|taxis?|transport(?:ation)?|transfers?|buses?|flights?|trains?|rides?|ferr(?:y|ies)|boats?)"
     r"(?:\s+(?:ticket|ride))?\s+(?:costs?|fares?|prices?|rates?)\b"
     r"|\btransport(?:ation)?\s+and\s+(?:listed\s+)?admission\s+costs?\b"
     r"|\b(?:how much|costs?|fares?|prices?)\b.{0,55}\b(?:tuk[ -]?tuk|taxi|transport(?:ation)?|bus|flight|train|ferry|boat)\b",
     "I don’t have exact transportation fares. Ask a transport provider or check a ride service for the route and date."),
}
TRANSACTION = re.compile(
    r"\b(?:book|reserve|buy|purchase|(?:make|arrange|confirm|cancel|place)\b.{0,30}\b(?:a )?(?:booking|reservation))\b",
    re.I,
)
TICKET = re.compile(r"\b(?:tickets?|pass(?:es)?|admission|entry|entrance)\b", re.I)
TABLE = re.compile(r"\b(?:tables?|restaurants?|dinner reservation)\b", re.I)
LODGING = re.compile(r"\b(?:hotels?|rooms?|hostels?|resorts?|accommodations?|stays?)\b", re.I)
RESERVABLE = re.compile(r"\b(?:bookings?|reservations?|tours?|rides?|taxis?|flights?|trains?|boats?|ferries|tuk[ -]?tuks?)\b", re.I)
REQUEST_CLAUSE_BOUNDARY = re.compile(
    r"(?:[!?;]|(?<![ap]\.m)\.)\s+|\s+(?:and|also|but)\s+(?=(?:tell|show|check|find|recommend|suggest|book|reserve|give|"
    r"buy|purchase|estimate|what|whether|how|will|could|can|is|are)\b)",
    re.I,
)
OUTSIDE_TOPICS = re.compile(
    r"\b(?:write|debug|teach|show|learn|explain|help|generate)\b.{0,45}"
    r"\b(?:programming|python|javascript|software|code|coding|algebra|homework|recipe)\b", re.I,
)
LIMITATIONS = re.compile(r"\b(?:what (?:can|could) you (?:do|help (?:me )?with)|what (?:are|is) your (?:limits|limitations|scope))\b", re.I)
COVERAGE = re.compile(
    r"\b(?:which|what|list (?:the )?)\b.{0,20}\b(?:destinations?|provinces?|regions?|areas?|cities|places)\b"
    r".{0,50}\b(?:cover\w*|supported|in (?:your|the) (?:dataset|workbook|catalogue))\b"
    r"|\bwhere\s+(?:(?:does (?:your|the) (?:dataset|workbook))|do you)\s+cover\b",
    re.I,
)
GREETING = re.compile(r"(?:hello|hi|hey|good (?:morning|afternoon|evening))(?: there| again)?[!. ]*", re.I)
THANKS = re.compile(
    r"(?:thanks|thank you|cheers|much appreciated)(?: (?:very much|so much|a lot|again))?"
    r"(?: for (?:the|your) (?:help|suggestions|recommendations|advice|information))?[!. ]*", re.I,
)
SOCIAL = re.compile(r"(?:how are you(?: doing)?|how['’]s it going|nice to meet you)[?! .]*", re.I)
DESTINATION_UNCERTAINTY = re.compile(
    r"\b(?:not sure|don['’]t know|undecided|haven['’]t decided)\b.{0,45}\b(?:where|which (?:province|city|destination))\b"
    r"|\bwhich (?:province|destination|city) should (?:i|we) (?:visit|choose)\b", re.I,
)
WHY_THERE = re.compile(r"\bwhy\b.{0,75}\b(?:there|covered|recommend|available)\b", re.I)
DIRECT = re.compile(
    r"\b(?:how much|how long|what (?:time|hours|is the|are the)|when (?:does|is|can)|where is|"
    r"(?:want|would like|plan)\s+to visit|can (?:i|we) visit|tell me about)\b", re.I,
)
PLACE_FACTS = re.compile(r"\b(?:hours?|open(?:ing|s)?|clos(?:e[sd]?|ing)|admission|entrance|tickets?|price|cost|fare|located)\b", re.I)
FIND = re.compile(r"\b(?:recommend|suggest|find|plan|show me|where can (?:i|we))\b", re.I)
REQUEST_SIGHTS = re.compile(
    r"\b(?:what|which)\s+(?:(?:are the (?:best|top)|can (?:i|we))\s+)?"
    r"(?:places|attractions|sights|visit|see)\b", re.I,
)
LOCATION_SLOT = re.compile(
    r"\b(?:in|to|around|near)\s+((?!(?:do|see|visit|explore|eat|go|watch|shop|spend)\b)"
    r"[^\W\d_][\w'’.-]*(?:[ -]+[^\W\d_][\w'’.-]*){0,4})",
    re.I,
)
PROPER_PLACE = r"[A-Z][\w'’-]+(?:[ -]+[A-Z][\w'’-]+){0,3}"
OUTSIDE_DESTINATIONS = {
    name.casefold(): name for name in (
        "China", "Beijing", "Shanghai", "Thailand", "Bangkok", "Vietnam", "Hanoi", "Ho Chi Minh City",
        "Laos", "Vientiane", "Singapore", "Malaysia", "Kuala Lumpur", "Japan", "Tokyo", "South Korea", "Seoul",
    )
}
CATALOGUE_LIST = re.compile(r"\b(how many|count|list all|show all)\b", re.I)
EXPLICIT_DESTINATION_SLOT = re.compile(
    r"\b(?:find|recommend|suggest|show|count|how many|list all)\b[^.!?]*"
    r"\b(?:places|attractions|sights|beaches|hotels|restaurants)\s+in\s+([^.!?,;]+)[.!?]*$", re.I,
)
LOCATION_LIST = re.compile(
    rf"\b(?i:in|to|around)\s+({PROPER_PLACE}(?:(?:,\s*|\s+and\s+)(?:and\s+)?{PROPER_PLACE})+)",
)
LOCATION_FOLLOW_UP = re.compile(
    r"^(?:(?:okay|ok|and)[, ]+)?(?:what|how) about\s+(.+?)[.!?]*$", re.I,
)
LOCATION_TAIL = re.compile(
    r"\s+(?:under|below|with|for|from|on|at|by|in|during|near|before|after|within|instead|again|"
    r"today|tonight|tomorrow|but|and|this|next)\b.*$", re.I,
)
NON_LOCATION = re.compile(
    rf"(?:{NUMBER})\b|\b(?:cambodia|here|there|elsewhere|somewhere|walking|budget|weather|relax|explore|"
    r"price|visit(?:s|ing)?|more|shorter|longer|historical|cultural|family|cuisine|food|"
    r"eat|sleep|rest|walk|stay|travel|learn|me|us|morning|afternoon|evening|night|"
    r"monday|tuesday|wednesday|thursday|friday|saturday|sunday|weekend)\b",
    re.I,
)
TRANSPORT_ATTRACTION = re.compile(
    r"\b(?:boat|canoe|ferry)\b.{0,20}\b(?:fare|cost|price|fee)\b"
    r"|\bhow much\b.{0,30}\b(?:boat|canoe|ferry)\b", re.I,
)
LIVE_OPEN = re.compile(
    r"\b(?:open|closed)\b.{0,24}\b(?:now|right now|at (?:the|this) moment|currently|today|tonight)\b"
    r"|\b(?:currently|now|at (?:the|this) moment)\b.{0,24}\b(?:open|closed)\b", re.I,
)
LIVE_EVENT = re.compile(
    r"\bsold[ -]?out\b|\b(?:tickets?|seats?)\b.{0,32}\b(?:left|available|availability)\b"
    r"|\b(?:show|performance)s?\b.{0,45}\b(?:today|tonight|tomorrow|start|begin|at \d)\b"
    r"|\b(?:what time|when|is there|are there)\b.{0,48}\b(?:performers?|shows?|performances?)\b", re.I,
)
PERFORMANCE = re.compile(r"\b(?:circus|acrobatics|performing arts)\b", re.I)
DESCRIPTION_QUESTION = re.compile(
    r"\b(?:what\b.{0,50}\b(?:feature|contain|display|exhibits?|collections?|holdings?|see|explore|learn)\b"
    r"|how\b.{0,60}\b(?:connect|illustrate|tell|show)\w*\b)", re.I,
)
FREE_LIMIT = re.compile(r"\b(?:zero\s+(?:US\s+)?dollars?|for free|free (?:entry|admission|ticket)|is .{1,65} free)\b", re.I)
CHILD_TICKET = re.compile(r"\b(?:child(?:ren)?|kids?|infants?|aged?\s+\d+|\d+[- ]year[- ]olds?)\b", re.I)
FACT_TARGET = re.compile(
    r"\b(?:to visit|stay at|eat at|(?:admission|entry|tickets?) (?:to|for|at))\s+(.+?)"
    r"(?=\s+(?:in|under|with|around|for|free|costs?|and (?:is|do|does|what|when|how))\b|[?!.,]|$)"
    r"|\b(?:when|what time)\s+(?:does|is)\s+(.+?)\s+(?:open|close)\b"
    r"|\b(?:is|are)\s+(.+?)\s+(?:open|closed)\b"
    r"|\b(?:ticket prices?|(?:opening|closing) (?:hours?|times?|days)|(?:admission|entrance|entry) (?:prices?|fees?))\s+(?:of|for|at)\s+(.+?)"
    r"(?=\s+(?:in|under|with|around|and (?:is|do|does|what|when|how))\b|[?!.,]|$)",
    re.I,
)
COUNT_MODIFIERS = re.compile(
    r"(?:(?:more|other|historical|historic|cultural|ancient|local|popular|nearby|buddhist|tourist)\s+)*", re.I,
)


def _words(text):
    return " ".join(re.findall(r"[^\W_]+", text.casefold()))


def _named_records(text, records, destinations):
    """Match normalized names and aliases recorded in parenthetical names."""
    words = f" {_words(text)} "
    locations = {_words(name) for name in destinations}
    matches = []
    for record in records:
        aliases = (record.name, re.sub(r"\([^()]*\)", "", record.name), *re.findall(r"\(([^()]*)\)", record.name))
        for alias in dict.fromkeys(aliases):
            name = _words(alias).removeprefix("the ").split()
            for length in range(len(name), 1, -1):
                phrase = " ".join(name[:length])
                if phrase not in locations and f" {phrase} " in words:
                    matches.append((len(name) == length, length, record))
                    break
            if len(name) == 1 and len(name[0]) >= 5 and words.strip().removeprefix("the ") == name[0]:
                matches.append((True, 1, record))
    best = max(((exact, length) for exact, length, _ in matches), default=None)
    return list(dict.fromkeys(record for exact, length, record in matches if (exact, length) == best))


def _target_records(target, records, destinations):
    phrase = _words(target).removeprefix("the ")
    if not phrase or phrase in {_words(name) for name in destinations}:
        return []
    aliases = [(record, _words(alias).removeprefix("the ")) for record in records for alias in (
        record.name, re.sub(r"\([^()]*\)", "", record.name), *re.findall(r"\(([^()]*)\)", record.name),
    )]
    exact = list(dict.fromkeys(record for record, name in aliases if name == phrase))
    if exact:
        return exact
    if len(phrase.split()) > 1:
        prefixes = list(dict.fromkeys(record for record, name in aliases if name.startswith(phrase + " ")))
        if prefixes:
            return prefixes
    # Correct a single character only in a specific, sufficiently long name.
    return list(dict.fromkeys(record for record, name in aliases if len(phrase) >= 9 and len(phrase.split()) > 1
            and any(a == b for a, b in zip(phrase.split(), name.split()))
            and SequenceMatcher(None, phrase, name).ratio() >= 1 - 1 / max(len(phrase), len(name))))


def _links(record):
    website = getattr(record, "website_url", None)
    source = getattr(record, "source_url", None)
    return tuple((label, url) for label, url in (
        ("Open in Maps", record.map_url), ("Website", website),
        ("View source", source if source != website else None),
    ) if url)


def _usd(amount):
    return "$" + f"{amount:g}"


def _normalized_prices(record):
    minimum, maximum = record.min_price_usd, record.max_price_usd
    if record.price_unit == MIXED_STAY_PRICE:
        prices = [f"from {_usd(minimum)} per dorm bed"] if minimum is not None else []
        if maximum is not None:
            prices.append(f"up to {_usd(maximum)} per private room")
        return ", ".join(prices)
    if minimum is None and maximum is None:
        return ""
    if minimum is None or maximum is None:
        amount = f"up to {_usd(maximum)}" if minimum is None else f"from {_usd(minimum)}"
    else:
        amount = _usd(minimum) if minimum == maximum else f"{_usd(minimum)}–{_usd(maximum)}"
    unit = record.price_unit.replace("_", " ")
    return f"{amount} {unit}".strip()


def _price_budget_note(message, record, price):
    if not price:
        return ""
    unit = PRICE_UNIT.search(message)
    cap = float(price[1].replace(",", ""))
    requested = unit[1].casefold() if unit else ""
    minimum, maximum = record.min_price_usd, record.max_price_usd
    if record.price_unit == MIXED_STAY_PRICE:
        if requested == "bed":
            maximum = None
        elif requested == "room":
            minimum, maximum = None, record.max_price_usd
        else:
            return "Which budget should I compare, a dorm bed or a private room?"
    elif requested not in ("", "night", record.price_unit.removeprefix("per_")):
        return "The listed price uses a different unit from your budget."
    strict = bool(STRICT_PRICE.search(price[0]))
    if minimum is not None and (minimum > cap or (strict and minimum == cap)):
        return f"The lowest listed price exceeds your {_usd(cap)} limit."
    if maximum is not None and (maximum > cap or (strict and maximum == cap)):
        return f"Some listed prices exceed your {_usd(cap)} limit."
    return ""


def _place_answer(message, record):
    lines = [f"{record.name} is in {record.destination}."]
    descriptive = isinstance(record, CataloguePlace) and DESCRIPTION_QUESTION.search(message)
    asks_price = TICKET.search(message) or FREE_LIMIT.search(message) or re.search(
        r"\b(?:cost|price|how much|budget)\b", message, re.I,
    )
    asks_hours = LIVE_OPEN.search(message) or re.search(
        r"\b(?:hours?|opening|opens?|clos(?:e[sd]?|ing)|what time)\b", message, re.I,
    )
    if re.search(r"\b(?:where|located|address|directions)\b", message, re.I):
        area = record.area.strip()
        if area and area.casefold() != record.destination.casefold():
            lines.append(f"Listed area: {area}.")
        if not (asks_price or asks_hours or descriptive):
            return "\n".join(lines)
    if descriptive:
        if details := relevant_details(message, record.description):
            lines.extend(details)
        else:
            lines.append("The workbook does not describe the requested details.")
    if TRANSPORT_ATTRACTION.search(message):
        detail = getattr(record, "extra_fee_note", "")
        if not (re.search(r"\b(?:boat|canoe|ferry)\b", detail, re.I) and "$" in detail):
            return lines[0] + "\nThe workbook does not list that fare. Confirm with the local operator."
        return "\n".join((*lines, f"Listed extra charges: {detail}.", "Confirm current fares at the pier or with the operator."))
    if isinstance(record, CataloguePlace) and re.search(r"\b(?:how long|visit duration)\b", message, re.I):
        duration = record.estimated_visit_minutes
        estimate = f"The workbook estimates {duration} minutes for a visit." if duration else "The workbook has no visit duration estimate."
        return "\n".join((*lines, estimate))
    live_opening = LIVE_OPEN.search(message)
    if asks_hours:
        hours = getattr(record, "opening_hours", "")
        days = getattr(record, "open_days", "")
        if hours:
            lines.append("Listed hours: " + " · ".join(filter(None, (days, hours))) + ".")
            intervals = opening_hours(hours)
            if re.search(r"\bclos(?:e[sd]?|ing)\b", message, re.I) and intervals and all(a < b for a, b in intervals):
                closing = max(end for _, end in intervals)
                lines.append(f"The final listed closing time is {closing // 60:02d}:{closing % 60:02d}.")
            lines.append("Check the official source for changes and closures.")
        else:
            lines.append("The workbook does not list opening hours for this place. Check with the venue.")
        if live_opening:
            lines.append("I can’t confirm real-time opening status or unexpected closures.")
    price = PRICE.search(message)
    asks_price = price or asks_price
    if isinstance(record, CataloguePlace) and (asks_price or not (asks_hours or descriptive)):
        category = next((v for v in VISITOR.finditer(message) if v[3] or re.search(
            r"\badult\s*$", message[:v.start()], re.I,
        )), None)
        visitors = ("local",) if category and category[1] else ("foreign",) if category else ("local", "foreign")
        cap = float(price[1].replace(",", "")) if price else 0 if FREE_LIMIT.search(message) else None
        child_ticket = bool(CHILD_TICKET.search(message))
        for visitor in visitors:
            label = "Cambodian visitors" if visitor == "local" else "international visitors"
            amount = admission(record, visitor)
            value = "not listed" if amount is None else "free" if amount == 0 else f"{_usd(amount)} per visitor"
            if cap is not None and amount is not None and not child_ticket:
                exceeds = amount > cap or (amount == cap and price and STRICT_PRICE.search(price[0]))
                if exceeds:
                    value += f", above your {_usd(cap)} admission limit"
            qualifier = "standard " if child_ticket else ""
            lines.append(f"Listed {qualifier}admission for {label}: {value}.")
        if record.ticket_conditions:
            lines.append(record.ticket_conditions)
        elif child_ticket:
            lines.append("The workbook does not list child ticket conditions for this place.")
        elif pass_name := shared_pass(record):
            lines.append(f"The workbook lists admission under {pass_name}.")
        lines.append("Check the official source for current prices and ticket conditions.")
    elif not isinstance(record, CataloguePlace) and (not asks_hours or asks_price):
        if prices := _normalized_prices(record):
            lines.append(f"Workbook price estimate: {prices}.")
        else:
            lines.append("The workbook does not list a price for this place.")
        if budget_note := _price_budget_note(message, record, price):
            lines.append(budget_note)
        lines.append("Confirm current rates and availability with the property." if isinstance(record, Accommodation)
                     else "Confirm current prices with the venue.")
    return "\n".join(lines)


def _fact_target(text):
    match = FACT_TARGET.search(text)
    if not match:
        return ""
    name = next(value for value in match.groups() if value is not None).strip(" .?!,")
    name = re.sub(r"^visit\s+", "", name, flags=re.I)
    name = re.sub(r"^(?:the )?(?:entrance|doors|gates) (?:at|of|to)\s+", "", name, flags=re.I)
    if (SAME_DAY_VISITS.fullmatch(name) or SEPARATE_VISIT_DAYS.fullmatch(name)
            or re.match(r"(?:in|near|around|for|where)\b", name, re.I)):
        return ""
    generic = _words(name).removeprefix("the ").removeprefix("a ").removeprefix("an ")
    if not generic or re.fullmatch(
        r"(?:(?:main|local|nearest|this|that) )?(?:place|museum|temple|palace|park|zoo|attraction|"
        r"hotel|restaurant|site|it|here|there)",
        generic,
    ):
        return ""
    return name


def _counted_attraction_target(target):
    """Identify a quantity and generic attraction type without consuming numbered venue names."""
    target = re.sub(r"^(?:the|another)\s+", "", target, flags=re.I)
    count = STOPS.fullmatch(target)
    return bool(count and COUNT_MODIFIERS.fullmatch(target[count.end(1):count.start(2)].lstrip()))


def _capabilities(text, named):
    codes = [code for code, (pattern, _) in CAPABILITIES.items() if re.search(pattern, text, re.I)]
    if LIVE_EVENT.search(text) and (TICKET.search(text) or
            re.search(r"\b(?:shows?|performances?|performers?|circus|concerts?|acrobatics)\b", text, re.I)):
        codes.append("performance")
    if TRANSACTION.search(text):
        if TICKET.search(text):
            codes.append("tickets")
        elif TABLE.search(text) or (len(named) == 1 and isinstance(named[0], FoodPlace)):
            codes.append("dining")
        elif LODGING.search(text) or (len(named) == 1 and isinstance(named[0], Accommodation)):
            codes.append("booking")
        elif RESERVABLE.search(text):
            codes.append("reservation")
    if len(named) == 1 and isinstance(named[0], (Accommodation, FoodPlace)) and re.search(
        r"\b(?:available|availability|vacancy|vacancies)\b", text, re.I,
    ):
        if "availability" not in codes:
            codes.append("availability")
    if TRANSPORT_ATTRACTION.search(text) and not re.search(r"\bfrom\b.{0,70}\bto\b", text, re.I):
        if named and "transport" in codes:
            codes.remove("transport")
        elif not named and "transport" not in codes:
            codes.append("transport")
    return [code for code in codes if code != "availability" or "performance" not in codes]


def _capability_reply(codes, named, text, records):
    messages = {
        "booking": "I can’t make hotel bookings or confirm availability. Use the property’s official website or contact it directly.",
        "dining": "I can’t make restaurant reservations or confirm table availability. Contact the restaurant directly.",
        "tickets": "I can’t purchase tickets or passes. Use the venue’s official ticketing service or contact the venue.",
        "reservation": "I can’t make reservations or confirm availability. Contact the provider directly.",
        "performance": ("I can’t confirm live performance times, ticket availability, or whether a show is sold out. "
                        "Check the venue’s official schedule or ticket page."),
    }
    if isinstance(named, FoodPlace) or TABLE.search(text):
        messages["availability"] = "I can’t confirm live table availability. Contact the restaurant directly."
    details = " ".join(messages[code] if code in messages else CAPABILITIES[code][1] for code in codes)
    links = ()
    if "performance" in codes:
        times = []
        for match in CLOCK.finditer(text):
            try:
                minutes = _clock_minutes(match)
            except ValueError:
                continue
            times.append(f"{minutes // 60:02d}:{minutes % 60:02d}")
        if times:
            details += " Requested local time: " + ", ".join(dict.fromkeys(times)) + "."
    if named and any(code in messages or code == "availability" for code in codes):
        details = f"{named.name} is in {named.destination}.\n{details}"
        links = _links(named)
    elif "tickets" in codes:
        for record in records:
            if (isinstance(record, CataloguePlace) and record.source_url
                    and (ticket := shared_pass(record)) and f" {_words(ticket)} " in f" {_words(text)} "):
                links = (("Ticket information", record.source_url),)
                break
    return details, links


def _destination_edits(message, positive, catalogue, records, direct_matches, target=""):
    names = {name.casefold(): name for name in catalogue.destinations}
    for alias, canonical in (("sihanoukville", "Preah Sihanouk"), ("phnom", "Phnom Penh")):
        if canonical in catalogue.destinations:
            names[alias] = canonical
    supported = set(catalogue.destinations)
    mentions = province_mentions(positive, catalogue.destinations)
    found = {canonical for _, canonical in mentions if canonical in supported}
    known_outside = {canonical: typed for typed, canonical in mentions if canonical not in supported}
    for typed, canonical in mentions:
        if canonical in supported and typed.casefold() != canonical.casefold():
            message = re.sub(rf"\b{re.escape(typed)}\b", canonical, message, flags=re.I)
    if "phnom" in names and re.search(r"(?<!wat\s)\bphnom(?=\s*(?:[.!?,;]|$|\b(?:with|instead|for|under)\b))", positive, re.I):
        found.add(names["phnom"])
    local_names = {_words(value) for record in records
                   for value in (record.name, record.area, getattr(record, "district", "")) if value}
    options = [m[1] for m in LOCATION_SLOT.finditer(positive)]
    for places in LOCATION_LIST.findall(positive):
        options.extend(re.split(r",\s*(?:and\s+)?|\s+and\s+", places))
    if follow := LOCATION_FOLLOW_UP.fullmatch(positive.strip()):
        options.append(follow[1])
    if re.fullmatch(r"[A-Z][\w'-]*(?: [A-Z][\w'-]*){0,2}[.?!]?", positive.strip()):
        options.append(positive.strip())
    unknown = list(known_outside.values())
    recognized = {_words(typed) for typed, _ in mentions}
    for value in options:
        location = LOCATION_TAIL.sub("", value).strip(" .?!,")
        if not location or NON_LOCATION.search(location) or _search_section(location, "") or DURATION.search(location):
            continue
        if any(re.fullmatch(pattern, location, re.I) for pattern in CUISINE_TYPES.values()):
            continue
        phrase = _words(location).removeprefix("the ")
        if (
            location.casefold() in names or phrase in local_names or phrase in recognized or phrase == _words(target)
            or any(_words(record.name).removeprefix("the ").startswith(phrase + " ") for record in direct_matches)
            or any(re.match(rf"{re.escape(name)}\b", location, re.I) for name in names)
        ):
            continue
        # Correct a one-letter difference in a multiword workbook destination, with one word unchanged.
        words = phrase.split()
        alternatives = [name for name in catalogue.destinations if len(words) > 1
                        and len(words) == len(_words(name).split())
                        and any(a == b for a, b in zip(words, _words(name).split()))
                        and SequenceMatcher(None, phrase, _words(name)).ratio()
                        >= 1 - 1 / max(len(phrase), len(_words(name)))]
        if len(alternatives) == 1:
            found.add(alternatives[0])
            message = re.sub(rf"\b{re.escape(location)}\b", alternatives[0], message, flags=re.I)
        elif phrase in OUTSIDE_DESTINATIONS:
            unknown.append(OUTSIDE_DESTINATIONS[phrase])
        elif re.fullmatch(PROPER_PLACE, location):
            unknown.append(location)
    return message, found, tuple(dict.fromkeys(unknown))


def _catalogue_attractions(message, destination, catalogue):
    action = CATALOGUE_LIST.search(message)
    if not action:
        return ""
    records = [place for place in catalogue.attractions if place.destination == destination]
    if re.search(r"\bbeach\s*(?:&|and)\s*islands?\b", message, re.I):
        records = [place for place in records if place.category == "Beach & Island"]
        label = "Beach & Island attractions"
    elif re.search(r"\bbeach(?:es)?\b", message, re.I):
        records = [place for place in records if place.sub_category == "Beach & Coastline"]
        label = "beach and coastline attractions"
    elif kind := re.search(r"\b(temple|museum|pagoda|waterfall|park)s?\b", message, re.I):
        records = [place for place in records if matches_kind(place, kind[1].casefold())]
        label = f"{kind[1].casefold()} listings"
    elif re.search(r"\b(?:attractions?|sights?|landmarks?)\b", message, re.I):
        label = "attractions"
    else:
        return ""
    if not destination:
        return "Which destination should I use for the catalogue count or list?"
    answer = f"The tourism workbook lists {len(records)} {label} in {destination}. This count covers our dataset only."
    if action[1].casefold() in {"list all", "show all"} and records:
        answer += "\n" + "\n".join(f"• {place.name}" for place in records)
    return answer


def validate_scope(request, message, catalogue):
    """Resolve an answer or pass only the supported recommendation part to the parser."""
    if RESET_REQUEST.fullmatch(message.strip()):
        return TurnScope(message)
    destinations = ", ".join(catalogue.destinations)
    if COVERAGE.search(message):
        return TurnScope(message, f"The tourism workbook covers {destinations}.")
    if LIMITATIONS.search(message):
        return TurnScope(message, f"I can suggest workbook-listed attractions, stays and food, or plan one destination at a time. Covered destinations: {destinations}. I can’t check live weather, fares, exchange rates or availability, or make bookings.")
    if GREETING.fullmatch(message.strip()) or SOCIAL.fullmatch(message.strip()):
        return TurnScope(message, "Hello! I can help you choose a Cambodian destination, find places to visit, or plan an itinerary.")
    if THANKS.fullmatch(message.strip()):
        return TurnScope(message, "You’re welcome! Let me know if you’d like to refine the plan or explore somewhere else.")
    if OUTSIDE_TOPICS.search(message):
        return TurnScope(message, "I help with Cambodia tourism recommendations and workbook-listed place information. I can help you choose a destination or plan a visit.")
    if DESTINATION_UNCERTAINTY.search(message):
        request.destination_choice_pending = True
        return TurnScope(message, f"Which places interest you most: history and culture, nature, or food? I cover {destinations}.")
    positive = read_intent(message).positive
    if (query := discovery_query(positive)) and not province_mentions(positive, catalogue.destinations):
        return TurnScope(message, discovery=query)
    if (re.search(rf"\b(?:{QUIET})\b", positive, re.I)
            and not (_search_section(positive, "") or request.sections or province_mentions(positive, catalogue.destinations)
                     or LOCATION_SLOT.search(positive))):
        return TurnScope(message, "Which destination would you like to explore? Are you looking for an attraction, a place to stay, or somewhere to eat?")
    records = [*catalogue.attractions, *catalogue.accommodations, *catalogue.food]
    parts = REQUEST_CLAUSE_BOUNDARY.split(message)
    notices, links, supported_parts = [], [], []
    wants_recommendations = False
    for part in parts:
        part_positive = read_intent(part).positive
        matches = _named_records(part_positive, records, catalogue.destinations)
        if codes := _capabilities(part_positive, matches):
            if "performance" in codes and not matches:
                geography = {name for _, name in province_mentions(positive, catalogue.destinations)}
                if len(geography) == 1 and PERFORMANCE.search(positive):
                    matches = [r for r in catalogue.attractions
                               if r.destination in geography and PERFORMANCE.search(r.sub_category)]
            detail, sources = _capability_reply(codes, matches[0] if len(matches) == 1 else None, positive
                                                if "performance" in codes else part_positive, records)
            notices.append(detail)
            links.extend(sources)
        elif part_positive and not (GREETING.fullmatch(part.strip()) or THANKS.fullmatch(part.strip())):
            supported_parts.append(part)
            if (FIND.search(part_positive) or REQUEST_SIGHTS.search(part_positive)) and _search_section(part_positive, ""):
                wants_recommendations = True
    notice = "\n".join(dict.fromkeys(notices))
    links = tuple(dict.fromkeys(links))
    if notice:
        if not wants_recommendations:
            return TurnScope(message, notice, links=links)
        # Resolve geography from the supported clauses first. A location in an
        # unsupported clause can fill in a missing destination, but cannot replace one.
        message = " and ".join(supported_parts)
        supported_text = read_intent(message).positive
        _, found, unknown = _destination_edits(message, supported_text, catalogue, records, ())
        if not (found or unknown):
            _, elsewhere, outside = _destination_edits(message, positive, catalogue, records, ())
            if len(elsewhere) + len(outside) == 1:
                message = f"{message.rstrip('.?! ')} in {next(iter(elsewhere or outside))}."
        positive = read_intent(message).positive
    named = _named_records(positive, records, catalogue.destinations)
    target = _fact_target(positive)
    fact_cue = PLACE_FACTS.search(positive)
    generic_type = bool(target and re.fullmatch(
        r"(?:(?:an?|some|more)\s+)?(?:" + "|".join(EXCLUSION_TYPES.values())
        + r")(?:\s+(?:now|instead|after all))?", target, re.I,
    ))
    if target and not generic_type:
        named = _target_records(target, records, catalogue.destinations)
        generic_type = not named and _counted_attraction_target(target)
    direct = (
        (DIRECT.search(positive) and (fact_cue or (not FIND.search(positive) and not generic_type)))
        or (fact_cue and not FIND.search(positive))
        or bool(fact_cue and target and not generic_type)
        or any(_words(positive) == _words(r.name) for r in named)
        or bool(TICKET.search(positive) and target and (named or not generic_type))
        or bool(named and FREE_LIMIT.search(positive) and not FIND.search(positive))
        or bool(named and DESCRIPTION_QUESTION.search(positive) and not FIND.search(positive))
    )
    if request.uncovered_destination and WHY_THERE.search(message):
        return TurnScope(message, f"{request.uncovered_destination} is outside the workbook’s coverage. Recommendations come from its listed places. I can help with {destinations}.")
    if (
        _search_section(positive, "") or FIND.search(positive) or FOLLOW_UP.search(positive)
        or not request.destination or request.uncovered_destination or request.destination_choice_pending or direct
        or province_mentions(positive, catalogue.destinations)
        or re.fullmatch(r"[A-Z][\w'-]*(?: [A-Z][\w'-]*){0,2}[.?!]?", positive.strip())
    ):
        message, found, unknown = _destination_edits(message, positive, catalogue, records, named, target)
    else:
        found, unknown = set(), ()
    if len(found) + len(unknown) > 1:
        request.destination_choice_pending = True
        return TurnScope(message, "The itinerary planner supports one destination at a time. I can plan each destination separately. Which one should we start with?", notice, links)
    if unknown:
        request.uncovered_destination = unknown[0]
        return TurnScope(message, f"{unknown[0]} is not covered in my tourism workbook. I can help with {destinations}. Which destination would you like?", notice, links)
    if not (found or named) and (location := EXPLICIT_DESTINATION_SLOT.search(positive)):
        place = LOCATION_TAIL.sub("", location[1]).strip()
        names = {_words(value) for record in records
                 for value in (record.name, record.area, getattr(record, "district", "")) if value}
        if place and _words(place) not in names and not (NON_LOCATION.search(place) or _search_section(place, "")):
            return TurnScope(message, f"I couldn’t identify the destination “{place}”. Which covered destination should I use? "
                             f"I can help with {destinations}.", notice, links)
    count_destination = next(iter(found), None if request.uncovered_destination else request.destination)
    if count := _catalogue_attractions(positive, count_destination, catalogue):
        return TurnScope(message, count, notice, links)
    if direct and named and not notice and not re.search(r"\b(?:near|nearby|closest|close to)\b", positive, re.I):
        matching = [r for r in named if not found or r.destination in found]
        if not matching:
            return TurnScope(message, "I couldn’t find that place in the requested destination. Can you confirm its name or destination?")
        if len(matching) > 1:
            places = ", ".join(f"{r.name} in {r.destination}" for r in matching[:5])
            return TurnScope(message, f"Which place did you mean? I found {places}.")
        record = matching[0]
        return TurnScope(message, _place_answer(positive, record).replace("�", "–"), links=_links(record))
    if direct and not named and not notice and target and not generic_type:
        return TurnScope(message, f"I couldn’t find “{target}” in the tourism workbook. Check the name or give me a nearby listed place.")
    if (DIRECT.search(positive) or LIVE_OPEN.search(positive)) and fact_cue and not (named or FIND.search(positive) or notice):
        return TurnScope(message, "Which place do you mean? I can check the admission, hours, or prices listed for it in the workbook.")

    if request.uncovered_destination and not found:
        return TurnScope(message, f"Which covered destination should I use? {request.uncovered_destination} is outside the workbook. I can help with {destinations}.")
    if request.destination_choice_pending and not found:
        return TurnScope(message, f"Which destination should I use? I can help with {destinations}.")
    if not (found or request.destination or named) and re.search(rf"\b(?:{QUIET})\b", positive, re.I):
        section = _search_section(positive, "")
        destination = f"Which destination would you like to explore? I cover {destinations}."
        if not section or (section == "attractions" and not ATTRACTION.search(positive)):
            destination += " Are you looking for an attraction, a place to stay, or somewhere to eat?"
        return TurnScope(message, destination)
    if found:
        request.uncovered_destination = ""
        request.destination_choice_pending = False
    if notice and _search_section(positive, "") == "attractions":
        notice += " Admission prices are workbook listings and can change."
    return TurnScope(message, notice=notice, links=links)
