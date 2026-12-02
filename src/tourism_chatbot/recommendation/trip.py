"""Filter and rank the workbook records for a parsed trip request."""

from dataclasses import dataclass, field, replace
from collections import Counter
from itertools import combinations
import math
import re

from tourism_chatbot.catalogue import Accommodation, Catalogue, CataloguePlace, FoodPlace
from tourism_chatbot.chatbot.explanations import collection_lookup, collection_match
from tourism_chatbot.chatbot.intent import (
    ACTIVITY_HOURS, ACTIVITY_TYPES, CUISINE_TYPES, DORMITORY, EXCLUSION_TYPES, QUIET, STAY_ENVIRONMENTS,
)
from tourism_chatbot.chatbot.engine import MAX_ATTRACTION_STOPS, PlaceSearch, TripRequest, _distance, attraction_count, select_places
from tourism_chatbot.recommendation.activities import (
    ACTIVITY_QUERIES, FLEXIBLE_ACTIVITIES, ISLAND_LOCATION_REQUEST, PERFORMANCE_ACTIVITIES, activity_matches,
    broad_activity_group, island_location, separate_activity_hours, venue_group,
)
from tourism_chatbot.recommendation.itinerary import (
    ScheduledVisit, experience_window, fit_visit, food_is_open, lunch_break, schedule_visits, visit_window,
)
from tourism_chatbot.recommendation.semantic import SemanticRanker, matches_kind, rank_highlights, requested_attraction_kind


MIXED_STAY_PRICE = "per_bed_min_per_room_max"
ARCHITECTURE = re.compile(r"\b(?:architectur\w+|historic buildings?)\b", re.I)
BUILT_SITE = re.compile(r"\b(?:architectur\w+|temples?|pagodas?|ruins?|monuments?|shrines?|historic bridges?)\b", re.I)
HISTORICAL_HARDSHIP = re.compile(
    r"\b(?:difficult|painful|tragic|dark|troubled)\s+(?:past|history|era|chapter)\b", re.I,
)
HARDSHIP_SITE = re.compile(r"\b(?:genocid\w*|war memorials?|prisons?|atrocit\w*|repression)\b", re.I)
HISTORICAL_INTEREST = re.compile(r"\b(?:history|historic(?:al)?|heritage)\b", re.I)
FAMILY = re.compile(r"\b(?:famil(?:y|ies)|children|kids)\b", re.I)
PRIMARY_EXCLUSIONS = {"shopping", "nature", "history", "entertainment"}
# A named non-Khmer cuisine is evidence for the broader international preference.
CUISINE_EVIDENCE = {
    **CUISINE_TYPES,
    "international": "|".join(
        pattern for cuisine, pattern in CUISINE_TYPES.items() if cuisine not in {"khmer", "seafood", "asian"}
    ),
}


@dataclass
class TripResults:
    attractions: list[CataloguePlace] = field(default_factory=list)
    accommodations: list[Accommodation] = field(default_factory=list)
    food: list[FoodPlace] = field(default_factory=list)
    food_alternatives: list[FoodPlace] = field(default_factory=list)
    empty: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    candidates: dict[str, list] = field(default_factory=dict)
    plan: list[list[ScheduledVisit]] | None = None
    admission_totals: dict[str, float | None] = field(default_factory=dict)
    budget_statuses: dict[str, dict] = field(default_factory=dict)
    trip_budget_note: str = ""
    same_day_admission: dict[str, float | None] = field(default_factory=dict)
    stay_budget_units: dict[Accommodation, str] = field(default_factory=dict)
    stay_estimates: dict[Accommodation, str] = field(default_factory=dict)


def admission(place: CataloguePlace, visitor: str) -> float | None:
    if visitor == "local":
        return place.admission_price_local_usd
    return place.admission_price_foreign_usd


def _within_budget(amount, search):
    if search.budget is None:
        return True
    return amount is not None and (amount < search.budget if search.strict_budget else amount <= search.budget)


def budget_status(minimum, maximum, search):
    """Classify against the cap using prices for one comparable unit."""
    if minimum is not None and maximum is not None and minimum > maximum:
        return "unknown"
    if maximum is not None and _within_budget(maximum, search):
        return "confirmed"
    if minimum is None:
        return "unknown"
    return "possible" if _within_budget(minimum, search) else "above"


def _stay_price_unit(stay, search, guests):
    if search.price_unit in {"bed", "room"}:
        return search.price_unit
    if stay.price_unit == "per_bed" or (stay.price_unit == MIXED_STAY_PRICE and search.kind == "hostel" and (guests or 1) == 1):
        return "bed"
    return "room"


def _stay_price_range(stay, unit):
    if stay.price_unit == MIXED_STAY_PRICE:
        if unit == "room":
            return None, stay.max_price_usd
        return stay.min_price_usd, None
    if stay.price_unit == f"per_{unit}":
        return stay.min_price_usd, stay.max_price_usd
    return None, None


def _stay_cost_range(stay, unit, nights, guests):
    if not nights or (unit == "bed" and not guests):
        return None, None
    units = guests if unit == "bed" else 1
    return tuple(round(value * nights * units, 2) if value is not None else None
                 for value in _stay_price_range(stay, unit))


def _budget_candidates(result, section, records, search, price_range):
    if search.budget is None:
        return records
    statuses = {record: budget_status(*price_range(record), search) for record in records}
    result.budget_statuses[section] = statuses
    counts = Counter(statuses.values())
    excluded = [
        f"{counts[status]} {label}" for status, label in (
            ("above", "above the limit"), ("unknown", "without a comparable price"),
        ) if counts[status]
    ]
    if excluded:
        result.notes.append(f"{section.capitalize()} excluded by the listed-price check · {', '.join(excluded)}.")
    return [record for record, status in statuses.items() if status in {"confirmed", "possible"}]


def _stay_matches(stay: Accommodation, search: PlaceSearch, guests: int | None) -> bool:
    if search.tier and search.budget is None and stay.price_tier.casefold() != search.tier:
        return False
    if search.stars:
        if stay.star_class is None or stay.star_class < search.stars:
            return False
        if not search.stars_or_higher and stay.star_class != search.stars:
            return False
    if guests and not search.dorm and (stay.max_guests is None or stay.max_guests < guests):
        return False
    if search.kind and stay.kind.casefold().replace(" ", "") != search.kind:
        return False
    if (search.dorm or search.price_unit == "bed") and not stay.has_dorm:
        return False
    if search.private_room:
        room_types = (stay.top_room_type,) if stay.price_unit == MIXED_STAY_PRICE else (stay.entry_room_type, stay.top_room_type)
        if not any(room and not re.search(rf"\b{DORMITORY}\b", room, re.I) for room in room_types):
            return False
    if any(not re.search(rf"\b(?:{STAY_ENVIRONMENTS[key]})\b", stay.environment, re.I) for key in search.environments):
        return False
    return search.price_unit != "room" or stay.price_unit != "per_bed"


def _food_matches(place: FoodPlace, search: PlaceSearch) -> bool:
    if search.vegan and not place.vegan_friendly:
        return False
    if search.vegetarian and not (place.vegan_friendly or re.search(r"\bvegetarian\b", place.cuisine, re.I)):
        return False
    if search.food_kind and place.kind.casefold() != search.food_kind:
        return False
    if any(not re.search(rf"\b(?:{CUISINE_EVIDENCE[key]})\b", place.cuisine, re.I) for key in search.cuisines):
        return False
    if any(re.search(rf"\b(?:{CUISINE_EVIDENCE[key]})\b", place.cuisine, re.I) for key in search.excluded_cuisines):
        return False
    if search.dining_style and place.dining_style.casefold() != search.dining_style:
        return False
    if search.meal and place.meals.casefold() != "all day":
        if search.meal not in {meal.strip().casefold() for meal in place.meals.split(",")}:
            return False
    return True


def _attraction_category_matches(place, query, kind):
    if kind:
        return matches_kind(place, kind)
    nature = re.search(r"\b(?:nature|ecotourism)\b", query, re.I)
    history = re.search(
        r"\b(?:historic|historical|heritage)(?:\s+and\s+cultural)?\s+(?:attractions?|sites?|places?)\b",
        query, re.I,
    )
    if nature and not history:
        return place.category in {"Nature & Ecotourism", "Beach & Island"}
    if history and not nature:
        return place.category in {"Historical & Cultural", "Museum & Memorial"} or bool(
            re.search(r"\b(?:historic|history|heritage|memorial)\b", place.sub_category, re.I)
        )
    return True


def _history_evidence(place):
    return place.category in {"Historical & Cultural", "Museum & Memorial"} or bool(HISTORICAL_INTEREST.search(place.search_text))


def _diverse_order(ranked, group_for):
    """Keep the semantic order of the strongest representative of each venue type."""
    prior_groups = set()
    varied, remaining = [], []
    for place in ranked:
        group = group_for(place)
        (remaining if group in prior_groups else varied).append(place)
        prior_groups.add(group)
    return varied + remaining


def _named_exclusion(record, terms):
    name = record.name.casefold()
    return any(re.search(rf"(?<!\w){re.escape(term)}(?!\w)", name) for term in terms)


def attraction_allowed(place, request):
    """Match exclusions to the catalogue's labels and names, before ranking."""
    labels = f"{place.name} {place.sub_category}"
    if _named_exclusion(place, request.excluded_places):
        return False
    if any(re.search(rf"\b(?:{ACTIVITY_TYPES[key]})\b", f"{labels} {place.description}", re.I)
           for key in request.excluded_activities):
        return False
    if request.limited_walking and re.search(r"\b(?:walking street|hiking|trekking|trails?)\b", labels, re.I):
        return False
    for category in request.excluded_categories:
        text = f"{labels} {place.category}" if category in PRIMARY_EXCLUSIONS else labels
        if category in {"bar", "casino"}:
            text = f"{text} {place.description}"
        if re.search(rf"\b(?:{EXCLUSION_TYPES[category]})\b", text, re.I):
            return False
    return True


def _named_anchors(anchors, query):
    if not re.search(r"\b(?:near|nearby|closest to|close to)\b", query, re.I):
        return []
    return [place for place in anchors if place.name.casefold() in query.casefold()]


def _nearby(records, anchors, query):
    named = [place for place in _named_anchors(anchors, query) if place.coordinates]
    if named:
        records.sort(key=lambda record: min(_distance(record, place) for place in named))
    return records


def _affordable_indices(prices, count, search, fixed_cost=0):
    """Find the largest affordable count, then prefer higher-ranked places."""
    count = min(len(prices), count)
    cheapest = sorted(prices)
    while count and not _within_budget(round(fixed_cost + sum(cheapest[:count]), 2), search):
        count -= 1
    selected, subtotal = [], fixed_cost
    for index, price in enumerate(prices):
        if len(selected) == count:
            break
        remaining = count - len(selected) - 1
        if len(prices) - index - 1 >= remaining:
            lowest_total = subtotal + price + sum(sorted(prices[index + 1:])[:remaining])
            if _within_budget(round(lowest_total, 2), search):
                selected.append(index)
                subtotal += price
    return selected


def _select_with_total_limit(ranked, request, search, *, same_day):
    prices = [admission(place, request.visitor) for place in ranked]
    count = min(len(ranked), attraction_count(request))
    shared = [index for index, place in enumerate(ranked) if same_day and shared_pass(place)]
    if not shared:
        return [ranked[index] for index in _affordable_indices(prices, count, search)]
    if _within_budget(admission_total([ranked[:count]], request.visitor), search):
        return ranked[:count]

    # Only shared-ticket stops need to be considered together. Fill the remaining
    # slots with the best affordable independent admissions for each ticket choice.
    ordinary = [index for index in range(len(ranked)) if index not in shared]
    ordinary_prices = [prices[index] for index in ordinary]
    best = [ordinary[index] for index in _affordable_indices(ordinary_prices, count, search)]
    for size in range(1, min(count, len(shared)) + 1):
        for selected in combinations(shared, size):
            ticket_cost = admission_total([[ranked[index] for index in selected]], request.visitor)
            if not _within_budget(ticket_cost, search):
                continue
            extra = _affordable_indices(ordinary_prices, count - size, search, ticket_cost)
            indices = sorted((*selected, *(ordinary[index] for index in extra)))
            if (-len(indices), indices) < (-len(best), best):
                best = indices
    return [ranked[index] for index in best]


def _affordable_order(records, price_range, price_unit, price_level):
    """Use recorded ranges within the same unit and retain the semantic order as a signal."""
    by_unit = {}
    for record in records:
        minimum, maximum = price_range(record)
        if minimum is not None and minimum >= 0 and (maximum is None or maximum >= minimum):
            by_unit.setdefault(price_unit(record), []).append((minimum, maximum, record))
        elif minimum is None and maximum is not None:
            by_unit.setdefault(price_unit(record), []).append((maximum, maximum, record))
    price_order = {}
    for comparables in by_unit.values():
        comparables.sort(key=lambda item: (item[0], item[1] if item[1] is not None else math.inf))
        price_order.update((record, index) for index, (_, _, record) in enumerate(comparables))
    semantic_order = {record: index for index, record in enumerate(records)}
    return sorted(records, key=lambda record: (
        {"budget": 0, "varies": 1, "mid-range": 1, "premium": 3}.get(price_level(record).casefold(), 2),
        semantic_order[record] + price_order.get(record, len(records)),
    ))


def recommend_trip(catalogue: Catalogue, ranker: SemanticRanker, request: TripRequest, *, previous_attractions=()) -> TripResults:
    result = TripResults()
    combined_budget = request.trip_budget is not None and len(request.sections) > 1
    if request.children:
        result.notes.append(
            "Listed prices apply to the ticket categories shown. Child fares and age restrictions vary by venue; "
            "check the ticket conditions for each stop."
        )
    if "attractions" in request.sections and request.excluded_categories:
        result.notes.append(f"Excluded attraction types · {', '.join(request.excluded_categories)}.")
    if "attractions" in request.sections and request.excluded_places:
        result.notes.append(f"Excluded place names · {', '.join(request.excluded_places)}.")
    if "attractions" in request.sections and request.excluded_activities:
        result.notes.append(f"Excluded activities based on workbook descriptions · {', '.join(request.excluded_activities)}.")
    if "attractions" in request.sections and request.limited_walking:
        result.notes.append(
            "Walking distances, stairs, seating, and step-free access are unverified in the workbook. "
            "I omitted listings labelled as walking streets, hikes, treks, or trails. "
            "Confirm access and walking requirements with each venue."
        )
    local_attractions = [place for place in catalogue.attractions if place.destination == request.destination]
    if "attractions" in request.sections:
        search = request.searches.get("attractions", PlaceSearch())
        same_day = request.same_day_visits and request.days is None
        shared_budget = same_day and request.admission_total and request.visitor == "foreign"
        kind = request.kind or requested_attraction_kind(search.query)
        activity = request.activity or ("quiet setting" if re.search(rf"\b(?:{QUIET})\b", search.query, re.I) else "")
        start, end = request.start_minute, request.end_minute
        island_only = bool(ISLAND_LOCATION_REQUEST.search(search.query))
        late_window = (start is not None and (start >= 17 * 60 or (start < 6 * 60 and end is not None and end <= 6 * 60)))
        history_interest = bool(HISTORICAL_INTEREST.search(search.query))
        if not (activity or kind or history_interest) and late_window:
            activity = "evening activities"
        conditional_performance = bool(request.days and activity in PERFORMANCE_ACTIVITIES)
        shortlist_window = (start, end) if request.days is None else (None, None)

        def matches_time(place, key, window=shortlist_window):
            return any(
                activity_matches(
                    place, key, None if request.weekday is None else (request.weekday + day) % 7,
                    *window,
                )
                for day in range(request.days or 1)
            )

        def evening_type(place):
            group = venue_group(place)
            window = visit_window(request) if request.days else shortlist_window
            if group == "Performances":
                return ""
            if matches_time(place, "nightlife", window):
                return group if group == "Walking streets and markets" else "Nightlife"
            if matches_time(place, "shopping", window):
                return group if group == "Shopping and indoor leisure" else "Shopping during listed hours"
            if matches_time(place, "evening sightseeing", window) or (
                re.search(r"\briverside promenade\b", place.sub_category, re.I) and matches_time(place, "", window)
            ):
                return "Evening sightseeing"
            if matches_time(place, "recreation", window):
                return "Recreation and entertainment"
            return ""

        allowed = [
            place for place in local_attractions
            if attraction_allowed(place, request)
            and (not island_only or island_location(place))
            and (search.budget != 0 or request.visitor
                 or (place.admission_price_local_usd == place.admission_price_foreign_usd == 0))
        ]
        performances = [
            place for place in allowed
            if matches_time(place, activity, (start, end))
            and _within_budget(admission(place, request.visitor), search)
        ] if conditional_performance else []
        eligible = [
            place for place in allowed
            if _attraction_category_matches(place, search.query, kind)
            and (not history_interest or kind or activity or _history_evidence(place))
            and (request.days is None or any(fit_visit(place, request, day, 0) for day in range(request.days)))
            and (
                not matches_time(place, "performance") if conditional_performance
                else evening_type(place) if activity == "evening activities"
                else matches_time(place, activity)
            )
            and not (request.days and (late_window or activity in ACTIVITY_HOURS) and separate_activity_hours(place))
        ]
        if not request.wants_plan and collection_lookup(search.query):
            eligible = [place for place in eligible if collection_match(search.query, place.description)]
        def price_range(place):
            price = (admission_total([[place]], request.visitor)
                     if shared_budget and shared_pass(place) else admission(place, request.visitor))
            return price, price

        candidates = _budget_candidates(result, "attractions", eligible, search, price_range)
        result.candidates["attractions"] = candidates
        topic = re.search(r"\babout\s+(.+)", search.query, re.I) if kind else None
        rank_query = re.sub(r"(?:\s+(?:in|please|instead))+$", "", topic[1], flags=re.I) if topic else search.query
        built_interest = bool(
            ARCHITECTURE.search(search.query)
            and not re.search(r"\b(?:museums?|exhibits?|exhibitions?|collections?)\b", search.query, re.I)
            and kind != "museum"
        )
        if request.semantic_focus and rank_query:
            rank_query = f"{request.semantic_focus}. {rank_query}"
        hardship_interest = bool(HISTORICAL_HARDSHIP.search(search.query))
        if hardship_interest:
            rank_query = f"History of atrocity, conflict, repression and memorials. {rank_query}"
        if built_interest:
            rank_query = f"{rank_query}. Historic buildings, monuments and architectural features."
        if conditional_performance:
            rank_query = re.split(r"\b(?:including|with)\b", rank_query, maxsplit=1, flags=re.I)[0].strip()
        if context := ACTIVITY_QUERIES.get(activity):
            rank_query = f"{context} {rank_query}".strip()
        places = ranker.rank(
            candidates, rank_query or "must-see sightseeing landmarks and cultural attractions",
            highlights=request.highlights,
        )
        broad_sightseeing = not (search.query or kind or activity)
        if broad_sightseeing:
            places = rank_highlights(places)
        elif hardship_interest:
            # Keep cosine order within each group. Explicit workbook evidence takes priority.
            places.sort(key=lambda place: not HARDSHIP_SITE.search(f"{place.name} {place.sub_category}"))
        elif built_interest:
            places.sort(key=lambda place: not BUILT_SITE.search(place.sub_category))
        elif history_interest:
            places.sort(key=lambda place: not _history_evidence(place))
        _nearby(places, local_attractions, search.query)
        family_interest = FAMILY.search(search.query) or request.children
        if activity in {"evening activities", "recreation", "indoor activities"} and family_interest:
            places.sort(key=lambda place: not FAMILY.search(place.search_text))
        if not request.days and len(places) > attraction_count(request) and activity in {
            "evening activities", "recreation", "indoor activities", "shopping", "photography", "landscape photography",
        }:
            group = broad_activity_group if activity in {"evening activities", "recreation"} else venue_group
            if activity.endswith("photography"):
                group = lambda place: place.sub_category
            places = _diverse_order(places, group)

        def within_total(days):
            return not request.admission_total or _within_budget(
                admission_total([[visit.place for visit in day] for day in days], request.visitor), search,
            )

        if request.days:
            if combined_budget and request.visitor and broad_sightseeing:
                places.sort(key=lambda place: admission(place, request.visitor) is None)
            named = _named_anchors(local_attractions, search.query)
            preferred = tuple(dict.fromkeys((*previous_attractions, *named)))
            planning_request = (replace(request, stops=min(request.stops or len(previous_attractions), len(previous_attractions)))
                                if previous_attractions else request)
            result.plan = schedule_visits(
                places, planning_request, within_total, highlights=broad_sightseeing, preferred=preferred,
            )
            selected = {visit.place for day in result.plan for visit in day}
            result.attractions = [place for place in places if place in selected]
            groups = [[visit.place for visit in day] for day in result.plan]
            if any(experience_window(place.description) for place in selected):
                result.notes.append(
                    "Some listings mention dawn or dusk experiences. Times in the plan are estimates. "
                    "Confirm the exact experience time and venue access for your date."
                )
            if omitted := [place.name for place in preferred if place not in selected]:
                result.notes.append(
                    f"I couldn’t schedule {', '.join(omitted)} under this request. "
                    "Eligibility, listed hours, visit duration, transfers or the admission cap limit the plan."
                )
                if previous_attractions and any(place not in previous_attractions for place in selected):
                    result.notes.append("The itinerary shows feasible alternatives for omitted stops.")
        elif request.admission_total and search.budget is not None:
            result.attractions = _select_with_total_limit(places, request, search, same_day=shared_budget)
        else:
            result.attractions = select_places(request, places)
        if result.attractions:
            for visitor in (request.visitor,) if request.visitor else ("local", "foreign"):
                if result.plan is not None:
                    result.admission_totals[visitor] = admission_total(groups, visitor)
                elif same_day:
                    result.admission_totals[visitor] = admission_total([result.attractions], visitor)
                else:
                    result.admission_totals[visitor] = listed_admissions(result.attractions, visitor)
                    if visitor == "foreign" and any(shared_pass(place) for place in result.attractions):
                        result.same_day_admission[visitor] = admission_total([result.attractions], visitor)
        if request.stops and len(result.attractions) < request.stops:
            limit = f" I show up to {MAX_ATTRACTION_STOPS} requested attractions per reply." if request.stops > MAX_ATTRACTION_STOPS else ""
            adjustment = (
                " You can ask for fewer stops or give a longer visit window." if request.days
                else " You can ask for a different destination or change a filter."
            )
            result.notes.append(
                f"I could fit {len(result.attractions)} of the {request.stops} requested attractions. "
                f"The workbook has {len(candidates)} eligible attractions for this search."
                + (" Opening hours, visit lengths, transfers, breaks, and any admission limit affect "
                   "which stops can fit together." if request.days else "")
                + limit + adjustment
            )
        if result.plan and any(result.plan) and not all(result.plan):
            result.notes.append("Some days have no scheduled stops within your current preferences and listed hours.")
            if request.admission_total and request.visitor == "foreign":
                pass_days = {
                    index for index, day in enumerate(groups) if any(shared_pass(place) for place in day)
                }
                if len(pass_days) == 1:
                    extra_day_costs = (
                        admission_total([*groups[:day], [place], *groups[day + 1:]], request.visitor)
                        for day, visits in enumerate(result.plan) if not visits
                        for place in candidates if place not in selected and shared_pass(place)
                        and fit_visit(place, request, day, 0)
                    )
                    if any(amount is not None and not _within_budget(amount, search) for amount in extra_day_costs):
                        result.notes.append(
                            "Shared-pass stops are grouped on one day. Adding another listed pass stop "
                            "to a free day can increase admission beyond your budget."
                        )
        if result.plan is not None and request.reserve_break and lunch_break(request) is None:
            result.notes.append("The noon lunch and rest break falls outside your available visit window.")
        if not result.attractions:
            result.empty.append("attractions")
        if request.approximate_duration and request.available_minutes:
            result.notes.append(f"I used about {request.available_minutes // 60} hours for your visit. You can give an exact duration.")
        if request.time_label in {"morning", "afternoon", "evening", "night", "late night"} and start is not None and end is not None:
            result.notes.append(f"I used {start // 60:02d}:{start % 60:02d}–{end // 60:02d}:{end % 60:02d} for your {request.time_label} search.")
        if activity == "quiet setting":
            result.notes.append("These matches use descriptions of the setting. Crowd levels vary and are unverified.")
        if activity:
            if activity.endswith("photography") and result.attractions:
                result.notes.append(
                    "Suggested photo opportunities are based on the listed scenery or features. "
                    "Photography facilities and any access restrictions need separate confirmation."
                )
            if activity in ACTIVITY_HOURS and result.attractions:
                result.notes.append(
                    f"I checked listed access during an approximate {activity} window. "
                    f"The exact {activity} time varies by date."
                )
            if not conditional_performance and len(result.attractions) < (request.stops or (1 if request.days else 3)):
                evidence = "relevant listing context" if activity in FLEXIBLE_ACTIVITIES else "matching listing evidence"
                result.notes.append(
                    f"The workbook has limited coverage for {activity} within your filters. "
                    f"I included places with {evidence}."
                )
            if activity == "nightlife" and not request.days:
                related = [
                    place for place in local_attractions
                    if place not in eligible and attraction_allowed(place, request)
                    and matches_time(place, "evening sightseeing") and search.budget is None
                ][:2]
                if related:
                    result.notes.append("Optional evening sightseeing · " + ", ".join(place.name for place in related) + ".")
            if activity == "evening activities":
                groups_by_activity = {}
                for place in result.attractions:
                    groups_by_activity.setdefault(evening_type(place), []).append(place.name)
                result.notes.extend(f"{label} · {', '.join(names)}." for label, names in groups_by_activity.items())
                if search.budget is None and request.days is None:
                    show_venues = [
                        place.name for place in allowed
                        if venue_group(place) == "Performances" and matches_time(place, "performance")
                    ]
                    if show_venues:
                        result.notes.append(
                            "Performance venues to check · " + ", ".join(show_venues[:2]) + ". "
                            "Confirm whether a performance is scheduled in your time window."
                        )
            if (activity in {"evening activities", "shopping"} and late_window and request.days is None
                    and search.budget is None and not ({"market", "night market", "shopping"} & set(request.excluded_categories))):
                markets = [
                    place.name for place in catalogue.food
                    if place.destination == request.destination and place.kind.casefold() == "night market"
                    and not _named_exclusion(place, request.excluded_places)
                    and matches_time(place, "") and place.name not in {p.name for p in result.attractions}
                ]
                if markets:
                    result.notes.append(
                        "Optional night market visits · " + ", ".join(markets[:2]) + ". Stall times may vary."
                    )
            if conditional_performance:
                if performances:
                    result.notes.append(
                        "Requested performance option · " + ", ".join(p.name for p in performances[:3]) + ". "
                        "Confirm a specific show time before fitting it around the itinerary. "
                        "Performance tickets are separate from the scheduled admission estimate."
                    )
                else:
                    result.notes.append("I couldn’t find a listed performance venue that matches these filters.")
            if late_window and request.weekday is None:
                result.notes.append("Check each listing’s operating days. Some evening options run only on certain days.")
        if (activity in PERFORMANCE_ACTIVITIES and (result.attractions or performances)
                or any(separate_activity_hours(place) for place in result.attractions)):
            result.notes.append(
                "The listed hours apply to the venue or complex. "
                "Check the specific show, tour, cinema, kitchen, or facility schedule separately."
            )

    if "accommodations" in request.sections:
        search = request.searches["accommodations"]
        guests = search.guests or request.travellers
        eligible = [
            stay for stay in catalogue.accommodations
            if stay.destination == request.destination and not _named_exclusion(stay, search.excluded_places)
            and _stay_matches(stay, search, guests)
        ]
        units = {stay: _stay_price_unit(stay, search, guests) for stay in eligible}
        def stay_price(stay):
            unit = units[stay]
            if search.stay_budget_basis == "stay":
                return _stay_cost_range(stay, unit, request.nights, 1 if search.stay_budget_per_unit else guests)
            return _stay_price_range(stay, unit)

        stays = _budget_candidates(result, "accommodations", eligible, search, stay_price)
        if search.budget is not None and (guests or 0) > 1:
            statuses = result.budget_statuses["accommodations"]
            for stay in stays:
                statuses[stay] = "possible"
            if stays:
                result.notes.append(
                    f"The workbook lists property-wide rates and maximum room capacity separately. "
                    f"Confirm an available room or beds for {guests} and the exact rate."
                )
        if search.budget is not None:
            result.stay_budget_units = {stay: units[stay] for stay in stays}
        result.candidates["accommodations"] = stays
        ranked = ranker.rank(stays, search.query or "places to stay")
        if (search.affordable or combined_budget) and search.budget is None:
            ranked = _affordable_order(
                ranked, lambda stay: _stay_price_range(stay, units[stay]), units.__getitem__, lambda stay: stay.price_tier,
            )
        _nearby(ranked, local_attractions, search.query)
        if search.backpacker and not search.kind and not search.private_room:
            ranked.sort(key=lambda stay: (
                stay.kind.casefold().replace(" ", "") not in {"hostel", "guesthouse"},
                stay.price_tier.casefold() != "budget",
            ))
        if search.budget is not None:
            ranked.sort(key=lambda stay: result.budget_statuses["accommodations"][stay] != "confirmed")
        result.accommodations = ranked[:search.count or 3]
        if request.nights:
            for stay in result.accommodations:
                unit = units[stay]
                low, high = _stay_cost_range(stay, unit, request.nights, guests)
                if low is not None and high is not None:
                    amount = f"${low:g}" if low == high else f"${low:g}–${high:g}"
                    occupancy = f"{guests} beds" if unit == "bed" else "one shared room" if (guests or 0) > 1 else "one room"
                    result.stay_estimates[stay] = (
                        f"{amount} for {request.nights} {'night' if request.nights == 1 else 'nights'} "
                        f"using {occupancy}. Confirm the rate for your party."
                    )
        if not result.accommodations:
            result.empty.append("accommodations")
            if guests:
                result.notes.append(f"Capacity for {guests} needs a listed room or confirmed dorm availability.")
            if search.budget is not None:
                bound = "under" if search.strict_budget else "up to"
                kind = search.kind or "accommodation"
                if search.stars:
                    kind = f"{search.stars}-star {'or higher ' if search.stars_or_higher else ''}{kind}"
                unit = f" per {search.price_unit}" if search.price_unit else " per night" if search.nightly_budget else ""
                result.notes.append(
                    f"I couldn’t confirm a listed {kind} price {bound} USD {search.budget:g}{unit} with your filters. "
                    "If you’re flexible, try a higher budget or a different property type or star class."
                )

    if "food" in request.sections:
        search = request.searches["food"]
        eligible = [
            place for place in catalogue.food
            if place.destination == request.destination and not _named_exclusion(place, search.excluded_places)
            and _food_matches(place, search) and food_is_open(place, search)
        ]
        unit = search.price_unit or ("person" if search.budget is not None else "")
        comparable = [place for place in eligible if not unit or place.price_unit == f"per_{unit}"]
        food = _budget_candidates(result, "food", comparable, search, lambda p: (p.min_price_usd, p.max_price_usd))
        if search.budget is not None:
            if search.price_unit_assumed or not search.price_unit:
                result.notes.append("I treated the amount as a meal budget per person. Say “per dish” to compare individual dish prices.")
            unmatched_units = sum(place.price_unit not in {"per_person", "per_dish"} for place in eligible)
            if unmatched_units:
                result.notes.append(f"{unmatched_units} food listings have an unknown or unsupported price unit.")
            if unit == "person":
                dish_prices = {
                    place: place.min_price_usd if place.min_price_usd is not None else place.max_price_usd
                    for place in eligible if place.price_unit == "per_dish"
                    and (place.min_price_usd is None or place.max_price_usd is None
                         or place.min_price_usd <= place.max_price_usd)
                }
                ranked_dishes = ranker.rank(
                    [place for place, price in dish_prices.items() if _within_budget(price, search)],
                    search.query or "places to eat",
                )
                ranked_dishes.sort(key=lambda place: (
                    dish_prices[place], place.max_price_usd if place.max_price_usd is not None else math.inf,
                ))
                result.food_alternatives = ranked_dishes[:search.count or 3]
                if result.food_alternatives:
                    result.notes.append(
                        "The conditional alternatives have individual dishes with listed prices below or within the limit. "
                        "Individual dish prices cannot establish the total cost of a meal."
                    )
                unavailable = sum(price is None for price in dish_prices.values())
                if unavailable:
                    result.notes.append(f"{unavailable} per-dish listings have no usable listed price.")
                above = sum(price is not None and not _within_budget(price, search) for price in dish_prices.values())
                if above:
                    result.notes.append(f"{above} per-dish listings have no listed dish price within the stated limit.")
        result.candidates["food"] = food
        ranked = ranker.rank(food, search.query or "places to eat")
        known_districts = {place.district for place in catalogue.food if place.destination == request.destination}
        districts = {
            district.casefold() for district in known_districts
            if district and re.search(rf"\b{re.escape(district)}\b", search.query, re.I)
        }
        if not districts:
            anchors = _named_anchors(local_attractions, search.query) or result.attractions
            districts = {place.district.casefold() for place in anchors if place.district}
        _nearby(ranked, local_attractions, search.query)
        if districts:
            ranked.sort(key=lambda place: place.district.casefold() not in districts)
        if search.budget is not None:
            ranked.sort(key=lambda place: result.budget_statuses["food"][place] != "confirmed")
        elif search.affordable or combined_budget:
            ranked = _affordable_order(
                ranked, lambda place: (place.min_price_usd, place.max_price_usd),
                lambda place: place.price_unit, lambda place: place.price_level,
            )
        if search.late_dining:
            ranked.sort(key=lambda place: "late night" not in place.meals.casefold())
            start = search.start_minute
            result.notes.append(
                f"Late-night dining uses listed hours from {start // 60:02d}:{start % 60:02d} onward. "
                "Confirm individual stall or kitchen hours, especially at markets and malls."
            )
        result.food = ranked[:search.count or 3]
        if districts and any(place.district.casefold() not in districts for place in result.food):
            result.notes.append("Some food suggestions are elsewhere in the province.")
        elif not districts and result.food and re.search(r"\b(?:near(?:by)?|closest)\b", search.query, re.I):
            result.notes.append("These food suggestions are for the destination. Use the map links to check distance.")
        if not (result.food or result.food_alternatives):
            result.empty.append("food places")
            if search.vegan or search.vegetarian:
                result.notes.append("No entries with the requested dietary evidence met these filters.")
        if search.budget is not None and unit == "person" and not result.food_alternatives:
            result.notes.append("The meal budget uses per-person prices. Individual dish prices cannot establish the total cost of a meal.")
    for section, records in (("accommodations", result.accommodations), ("food", result.food)):
        if section in request.sections and (count := request.searches[section].count) and len(records) < count:
            result.notes.append(f"I found {len(records)} of the {count} requested {section} matches in the workbook.")
    if combined_budget:
        bound = "under" if request.strict_trip_budget else "up to"
        price = result.admission_totals.get(request.visitor)
        known = ""
        incomplete = price is None
        if incomplete and request.visitor and result.attractions:
            priced_days = [[visit.place for visit in day if admission(visit.place, request.visitor) is not None]
                           for day in result.plan] if result.plan is not None else [
                               [place for place in result.attractions if admission(place, request.visitor) is not None]
                           ]
            if any(priced_days):
                price = admission_total(priced_days, request.visitor)
        if price is not None and request.travellers and not request.children:
            group = round(price * request.travellers, 2)
            balance = round(request.trip_budget - group, 2)
            if incomplete:
                known = f" Known admission subtotal for {request.travellers} · ${group:g}. Some selected stops lack a price."
                if balance >= 0:
                    known += f" At most ${balance:g} remains after the known subtotal and before unpriced costs."
            else:
                known = f" Estimated admission for {request.travellers} · ${group:g}."
            if not incomplete and balance >= 0:
                known += f" ${balance:g} remains before lodging, food, transport and other expenses."
            elif balance < 0:
                known += f" Admission alone is ${-balance:g} over the overall budget."
        result.trip_budget_note = (
            f"Trip budget · {bound} ${request.trip_budget:g}.{known} "
            "A combined estimate is unavailable. No category caps were assumed for the overall amount. "
            "Lodging estimates need a suitable room or available beds at the listed rate. "
            "Food needs a meal count and, for per-dish listings, the number of dishes. "
            "Allow for transport, taxes and optional fees. You can set separate caps for admission, lodging and meals."
        )
    return result


def shared_pass(place: CataloguePlace) -> str:
    note = place.extra_fee_note.casefold()
    if "angkor pass" in note:
        return "Angkor Pass"
    if "same-day pass covers both nokor bachey" in note:
        return "Nokor Bachey and Phnom Pros/Srei"
    return ""


def listed_admissions(places, visitor):
    prices = [admission(place, visitor) for place in places]
    return None if any(price is None for price in prices) else round(sum(prices), 2)


def admission_total(days, visitor):
    """Price scheduled admission using workbook ticket amounts and shared groups."""
    total = 0.0
    angkor = {}
    for day, places in enumerate(days):
        same_day_ticket = False
        for place in places:
            amount = admission(place, visitor)
            if amount is None:
                return None
            group = shared_pass(place) if visitor == "foreign" else ""
            if group == "Angkor Pass":
                angkor.setdefault(day, []).append(place)
            elif group:
                if not same_day_ticket:
                    total += amount
                    same_day_ticket = True
            else:
                total += amount
    if angkor:
        pass_cost = _angkor_cost(angkor)
        if not math.isfinite(pass_cost):
            return None
        total += pass_cost
    return round(total, 2)


def _angkor_cost(days):
    # Choose between standalone tickets and a listed pass valid for each span of scheduled days.
    dates = sorted(days)
    passes = {
        (int(span), float(cost))
        for places in days.values() for place in places
        for cost, span in re.findall(r"\$(\d+(?:\.\d+)?)\s+(\d+)-day", place.ticket_conditions, re.I)
    }
    costs = [0.0] + [float("inf")] * len(dates)
    for index, day in enumerate(dates):
        places = days[day]
        if all("standalone" in p.extra_fee_note.casefold() for p in places):
            costs[index + 1] = min(costs[index + 1], costs[index] + sum(admission(p, "foreign") for p in places))
        for span, price in passes:
            covered = sum(day <= date < day + span for date in dates)
            costs[index + covered] = min(costs[index + covered], costs[index] + price)
    return costs[-1]


def shared_ticket_notes(places: list[CataloguePlace], visitor: str) -> list[str]:
    if visitor == "local":
        return []
    groups: dict[str, list[CataloguePlace]] = {}
    for place in places:
        if name := shared_pass(place):
            groups.setdefault(name, []).append(place)
    notes = []
    for name, covered in groups.items():
        names = ", ".join(place.name for place in covered)
        if name == "Angkor Pass":
            terms = re.search(r"Angkor Pass \(([^)]+)\)", covered[0].ticket_conditions, re.I)
            price = f" ({terms[1]} per international visitor)" if terms else ""
            action = "is covered by" if len(covered) == 1 else "share"
            notes.append(f"{names} {action} the Angkor Pass{price}. Check eligibility and visit days when choosing a pass.")
        else:
            amount = covered[0].admission_price_foreign_usd
            price = f" (${amount:g} per international visitor)" if amount is not None else ""
            notes.append(f"The same-day ticket covers Nokor Bachey Temple and Phnom Pros and Phnom Srei{price}.")
    return notes
