"""Schedule workbook visits within listed hours and the traveller's time window."""

from dataclasses import dataclass
from collections import Counter
from functools import lru_cache
import math
import re

from tourism_chatbot.catalogue import CataloguePlace
from tourism_chatbot.chatbot.intent import ACTIVITY_HOURS
from tourism_chatbot.chatbot.engine import MAX_ATTRACTION_STOPS, TripRequest, WEEKDAYS, _distance
from tourism_chatbot.recommendation.semantic import attraction_prominence


BUFFER_MINUTES = 20
LUNCH_BREAK = (12 * 60, 13 * 60)
DEFAULT_START = 9 * 60
DEFAULT_END = 18 * 60
FULL_DAY_SPARE = 30
FULL_DAY_VISIT_MINUTES = DEFAULT_END - DEFAULT_START - (LUNCH_BREAK[1] - LUNCH_BREAK[0]) - FULL_DAY_SPARE
RANGE_MARK = r"[-–—−\uFFFD]"
SEARCH_WIDTH = 24
KM_PER_DEGREE = 111.2
KM_PER_RANK_PENALTY = 3
PACE_TARGETS = {"relaxed": (3, 0.55), "balanced": (5, 0.77), "active": (7, 0.9)}
ESTIMATE_NOTE = (
    "Visit durations and schedules are approximate planning estimates. "
    "You can spend more or less time at each attraction depending on your interests and travel pace."
)
EXPERIENCE_CUE = re.compile(r"\bat (sunrise|dawn|sunset|dusk)\b|\b(dawn|dusk) spectacle\b", re.I)


@lru_cache(maxsize=256)
def experience_window(description):
    match = EXPERIENCE_CUE.search(description)
    if not match:
        return None
    cue = (match[1] or match[2]).casefold()
    return ACTIVITY_HOURS["sunrise" if cue in {"sunrise", "dawn"} else "sunset"]


@dataclass(frozen=True)
class ScheduledVisit:
    place: CataloguePlace
    start: int
    end: int
    transfer_minutes: int = 0


@lru_cache(maxsize=128)
def opening_days(text):
    short_days = {day[:3]: i for i, day in enumerate(WEEKDAYS)}
    days = set()
    for part in re.split(r"\s*,\s*", text.casefold().strip()):
        bounds = re.fullmatch(rf"([a-z]{{3}})(?:\s*{RANGE_MARK}\s*([a-z]{{3}}))?", part)
        if not bounds or any(day not in short_days for day in bounds.groups() if day):
            return frozenset()
        first = short_days[bounds[1]]
        last = short_days[bounds[2]] if bounds[2] else first
        days.update((first + offset) % 7 for offset in range((last - first) % 7 + 1))
    return frozenset(days)


@lru_cache(maxsize=128)
def opening_hours(text):
    intervals = []
    for part in re.split(r"\s*,\s*", text.strip()):
        bounds = re.fullmatch(rf"(\d{{2}}):(\d{{2}})\s*{RANGE_MARK}\s*(\d{{2}}):(\d{{2}})", part)
        if not bounds:
            return ()
        h1, m1, h2, m2 = map(int, bounds.groups())
        start, end = h1 * 60 + m1, h2 * 60 + m2
        if h1 >= 24 or h2 > 24 or m1 >= 60 or m2 >= 60 or end > 1440 or start == end:
            return ()
        intervals.append((start, end))
    return tuple(intervals)


def listed_intervals(record, weekday):
    days = opening_days(record.open_days)
    today = len(days) == 7 if weekday is None else weekday in days
    yesterday = len(days) == 7 if weekday is None else (weekday - 1) % 7 in days
    intervals = []
    for start, end in opening_hours(record.opening_hours):
        if today:
            intervals.append((start, end if end > start else 1440))
        if yesterday and end < start and end:
            intervals.append((0, end))
    return sorted(intervals)


def window_intervals(record, weekday, end):
    intervals = listed_intervals(record, weekday)
    if end <= 1440:
        return intervals
    next_day = None if weekday is None else (weekday + 1) % 7
    intervals += [(start + 1440, close + 1440) for start, close in listed_intervals(record, next_day)]
    merged = []
    for start, close in intervals:
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], close))
        else:
            merged.append((start, close))
    return merged


def visit_window(request: TripRequest):
    start = request.start_minute
    if start is None:
        if request.activity in ACTIVITY_HOURS:
            start = ACTIVITY_HOURS[request.activity][0]
        else:
            start = DEFAULT_START if request.end_minute is None or request.end_minute > DEFAULT_START else 0
    end = request.end_minute
    if end is None:
        end = DEFAULT_END if request.start_minute is None and request.available_minutes is None else 1440
    if request.available_minutes is not None:
        end = min(end, start + request.available_minutes)
    if request.activity in ACTIVITY_HOURS:
        opens, closes = ACTIVITY_HOURS[request.activity]
        start, end = max(start, opens), min(end, closes)
    return start, end


def lunch_break(request):
    start, end = visit_window(request)
    first, last = LUNCH_BREAK
    if (end - start >= 7 * 60 or request.reserve_break) and start <= first < last <= end:
        return LUNCH_BREAK
    return None


def scheduled_lunch(request, visits):
    return lunch_break(request) if visits else None


def transfer_buffer(distance_km):
    """Estimate a planning buffer from straight-line distance, with a 20-minute minimum."""
    if not math.isfinite(distance_km):
        return BUFFER_MINUTES
    return BUFFER_MINUTES + 5 * math.ceil(max(distance_km - 4, 0) / 3)


def planned_visit_minutes(place, request):
    if request.visit_minutes is not None:
        return request.visit_minutes
    duration = place.estimated_visit_minutes
    if duration is None:
        return None
    scale = {"shorter": 0.75, "longer": 1.25}.get(request.visit_length, 1)
    return max(1, round(duration * scale))


def itinerary_end(request):
    start, end = visit_window(request)
    length = end - start
    spare = FULL_DAY_SPARE if length >= 7 * 60 else 15 if length >= 4 * 60 else 0
    return end - spare


def fit_visit(place, request, day, earliest, transfer_minutes=0, *, experience=None):
    duration = planned_visit_minutes(place, request)
    if duration is None:
        return None
    first, _ = visit_window(request)
    last = itinerary_end(request)
    if experience:
        first, last = max(first, experience[0]), min(last, experience[1])
    weekday = None if request.weekday is None else (request.weekday + day) % 7
    period = lunch_break(request)
    for opens, closes in window_intervals(place, weekday, last):
        start = max(first, earliest, opens)
        if period and start < period[1] and start + duration > period[0]:
            start = period[1]
        if start + duration <= min(last, closes):
            return ScheduledVisit(place, start, start + duration, transfer_minutes)
    return None


def food_is_open(place, search):
    if search.weekday is None and search.start_minute is None and search.end_minute is None:
        return True
    intervals = matching_hours(place, search.weekday, search.end_minute or 1440)
    if search.start_minute is None and search.end_minute is None:
        return bool(intervals)
    if search.start_minute is not None and search.end_minute is None:
        return any(opens <= search.start_minute < closes for opens, closes in intervals)
    start = search.start_minute if search.start_minute is not None else 0
    end = search.end_minute
    return any(max(start, opens) < min(end, closes) for opens, closes in intervals)


def matching_hours(record, weekday, end=1440):
    """Use any listed operating day for an undated shortlist."""
    days = range(7) if weekday is None else (weekday,)
    return sorted({interval for day in days for interval in window_intervals(record, day, end)})


def overlaps_hours(record, weekday, start, end):
    return any(max(start, opens) < min(end, closes) for opens, closes in matching_hours(record, weekday, end))


def _visit_load(visits):
    return sum(visit.end - visit.start + visit.transfer_minutes for visit in visits)


def _prioritize_days(plan, rank, request, within_budget, landmark=None):
    """Move stronger daily routes earlier when the scheduled times and budget still work."""
    review_scale = math.log1p(max(place.review_count or 0 for place in rank)) or 1
    scores = {
        place: (1 - index / len(rank)) + 0.20 * place.is_main_attraction
        + 0.30 * attraction_prominence(place, review_scale)
        for place, index in rank.items()
    }

    def priority(visits):
        return any(visit.place == landmark for visit in visits), max(
            (scores[visit.place] for visit in visits), default=0,
        )

    for day in range(len(plan) - 1):
        for later in sorted(range(day + 1, len(plan)), key=lambda i: priority(plan[i]), reverse=True):
            if priority(plan[later]) <= priority(plan[day]):
                break
            if request.light_last_day and later == len(plan) - 1 and len(plan[day]) > 1:
                continue
            if any(
                fit_visit(visit.place, request, target, visit.start, visit.transfer_minutes) != visit
                for target, route in ((day, plan[later]), (later, plan[day]))
                for visit in route
            ):
                continue
            reordered = plan.copy()
            reordered[day], reordered[later] = reordered[later], reordered[day]
            if within_budget(reordered):
                plan = reordered
                break
    return plan


def schedule_visits(ranked, request, within_budget, *, highlights=False, preferred=()):
    """Extend relevant, feasible routes until the requested count or a practical day load."""
    days = request.days or 1
    if not ranked:
        return [[] for _ in range(days)]
    rank = {place: i for i, place in enumerate(ranked)}
    preferred = set(preferred) & rank.keys()
    period = lunch_break(request)
    start, _ = visit_window(request)
    usable = itinerary_end(request) - start - (period[1] - period[0] if period else 0)
    full_day_stops, load_fraction = PACE_TARGETS[request.pace]
    daily_goal = max(1, math.ceil(full_day_stops * min(usable / FULL_DAY_VISIT_MINUTES, 1)))
    light_day = request.light_last_day and days > 1
    count = min(request.stops, MAX_ATTRACTION_STOPS) if request.stops else daily_goal * days
    if not request.stops and light_day:
        count = daily_goal * (days - 1) + 1
    feasible = [
        [place for place in ranked if fit_visit(place, request, day, 0)]
        for day in range(days)
    ]
    landmark = None
    if request.stops is None and (highlights or (days > 1 and not request.admission_total)):
        scale = math.log1p(max(place.review_count or 0 for place in ranked)) or 1
        relevant_main = [
            place for place in ranked[:math.ceil(len(ranked) / 2)] if place.is_main_attraction
            and any(
                within_budget([[] if other != day else [visit] for other in range(days)])
                for day in range(days) if (visit := fit_visit(place, request, day, 0)) is not None
            )
        ]
        landmark = max(
            relevant_main,
            key=lambda place: 1 - rank[place] / len(ranked) + attraction_prominence(place, scale),
            default=None,
        )
    empty = tuple(() for _ in range(days))
    plans = [(empty, frozenset(), 0, 0.0)]
    def priority(item):
        plan, used, rank_sum, distance = item
        busy = [_visit_load(day) for day in (plan[:-1] if light_day else plan)]
        spread = (max(busy) - min(busy)) / 30
        over_target = 0 if request.stops else sum(max(0, len(day) - daily_goal) for day in plan)
        repetition = 0
        off_experience = 0
        if highlights:
            groups = Counter((place.category, place.sub_category or place.category) for place in used)
            categories = Counter(place.category for place in used)
            repetition = (7 * sum(count - 1 for count in groups.values())
                          + 2 * sum(count - 1 for count in categories.values())
                          + 4 * sum(len(day) - len({visit.place.sub_category or visit.place.category for visit in day})
                                    for day in plan))
            off_experience = 2 * sum(
                bool(window and (visit.start < window[0] or visit.end > window[1]))
                for day in plan for visit in day if (window := experience_window(visit.place.description))
            )
        return (
            -len(used & preferred),
            -sum(map(bool, plan)),
            landmark is not None and landmark not in used,
            rank_sum + distance / KM_PER_RANK_PENALTY + (12 if highlights else 1) * spread
            + repetition + off_experience + 3 * over_target,
            max((day[-1].end for day in plan if day), default=0),
        )

    for _ in range(min(count, len(ranked))):
        expanded = {}
        for plan, used, rank_sum, distance in plans:
            for day, visits in enumerate(plan):
                if light_day and day == days - 1 and visits:
                    continue
                if request.stops is None and _visit_load(visits) >= usable * load_fraction:
                    continue
                for place in feasible[day]:
                    if place in used:
                        continue
                    leg = _distance(visits[-1].place, place) * KM_PER_DEGREE if visits else 0
                    transfer = transfer_buffer(leg) if visits else 0
                    earliest = visits[-1].end + transfer if visits else 0
                    if period and visits and visits[-1].end < period[1] and earliest > period[0]:
                        earliest = period[1] + transfer
                    if not (visit := fit_visit(place, request, day, earliest, transfer)):
                        continue
                    window = experience_window(place.description) if highlights else None
                    timed_visit = fit_visit(place, request, day, earliest, transfer, experience=window) if window else None
                    for option in (visit, timed_visit) if timed_visit and timed_visit != visit else (visit,):
                        trial = (*plan[:day], (*visits, option), *plan[day + 1:])
                        if within_budget(trial):
                            extra_distance = leg if math.isfinite(leg) else KM_PER_RANK_PENALTY
                            expanded[trial] = (trial, used | {place}, rank_sum + rank[place], distance + extra_distance)
        if not expanded:
            break
        next_plans = sorted(expanded.values(), key=priority)[:SEARCH_WIDTH]
        if (landmark is not None and landmark in plans[0][1] and landmark not in next_plans[0][1]
                and sum(map(bool, plans[0][0])) >= sum(map(bool, next_plans[0][0]))):
            break
        plans = next_plans
    plan = [list(day) for day in plans[0][0]]
    return _prioritize_days(plan, rank, request, within_budget, landmark) if days > 1 else plan
