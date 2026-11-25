"""Run workbook integration scenarios or compare rankings against independent labels."""

import argparse
from collections import Counter
from dataclasses import asdict
from functools import partial
import hashlib
import json
import os
from pathlib import Path
import re
from statistics import mean, median
import sys
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tourism_chatbot.catalogue import WORKBOOK, load_catalogue
from tourism_chatbot.chatbot.destinations import suggest_destinations
from tourism_chatbot.chatbot.explanations import explain_with_status, explanation_interest
from tourism_chatbot.chatbot.llm_client import LocalGenerator
from tourism_chatbot.chatbot.engine import TripRequest, interpret_request
from tourism_chatbot.chatbot.scope import validate_scope
from tourism_chatbot.recommendation.itinerary import (
    itinerary_end, listed_intervals, lunch_break, planned_visit_minutes, scheduled_lunch, visit_window,
)
from tourism_chatbot.recommendation.semantic import SemanticRanker
from tourism_chatbot.recommendation.trip import attraction_allowed, recommend_trip
from tourism_chatbot.settings import EMBEDDING_MODEL, EMBEDDING_REVISION, GENERATION_MODEL, GENERATION_REVISION


SMOKE_CASES = {
    "phnom-penh-museums": ["Find museums about Cambodian history in Phnom Penh."],
    "six-attractions": [
        "Recommend 6 attractions in Phnom Penh for 1 day with a $100 budget.",
        "International visitors", "Only two hours instead.",
    ],
    "siem-reap-hotels": ["Find affordable hotels in Siem Reap under $30.", "Under $13 instead."],
    "kampot-nature": ["Recommend peaceful nature attractions in Kampot."],
    "vegetarian-restaurants": ["Find vegetarian-friendly restaurants in Phnom Penh."],
    "siem-reap-history": ["Recommend three historical attractions in Siem Reap."],
    "four-hours": ["I have only four hours in Phnom Penh. What should I visit?"],
    "no-feasible-itinerary": [
        "Recommend 6 museums in Phnom Penh on Monday from 09:00 to 09:05 with $0 for international visitors.",
    ],
    "weekday-and-clock": ["Recommend three attractions in Phnom Penh on Monday from 09:00 to 10:30."],
    "mixed-sections": ["Plan 2 days in Siem Reap with 4 temples, a budget hostel, and vegan food."],
    "implicit-stay": ["Could you suggest a quiet place to spend the night in Kampot?"],
}
SECTIONS = ("attractions", "accommodations", "food")
STOP_WORDS = set("and about the from into in on with to by of is for i a my can me what".split())


def words(text):
    return {word for word in re.findall(r"[a-z]+", text.casefold()) if word not in STOP_WORDS}


def record_id(record):
    return getattr(record, "attraction_id", None) or getattr(record, "accommodation_id", None) or record.place_id


class KeywordRanker:
    def rank(self, candidates, interest, *, highlights=False):
        query = words(interest)
        return sorted(candidates, key=lambda record: (-len(query & words(record.search_text)), record_id(record)))


def record_details(record):
    data = asdict(record)
    keys = (
        "name", "destination", "category", "sub_category", "kind", "price_unit", "min_price_usd",
        "max_price_usd", "admission_price_local_usd", "admission_price_foreign_usd", "ticket_conditions",
        "estimated_visit_minutes", "open_days", "opening_hours", "coordinates", "vegan_friendly",
        "date_checked", "verification_status",
        "is_main_attraction", "popularity_score", "rating", "review_count",
        "environment", "entry_room_type", "top_room_type", "has_dorm", "max_guests",
        "cuisine", "dining_style", "meals",
    )
    return {"id": record_id(record), **{key: data[key] for key in keys if key in data}}


def result_checks(request, result):
    checks = {
        "destination": all(
            record.destination == request.destination
            for section in SECTIONS for record in getattr(result, section)
        ),
        "requested_sections": all(not getattr(result, section) for section in SECTIONS if section not in request.sections),
        "selected_from_eligible": all(
            record in result.candidates.get(section, ())
            for section in SECTIONS for record in getattr(result, section)
        ),
    }
    if "attractions" in request.sections and (
        request.excluded_categories or request.excluded_places or request.excluded_activities or request.limited_walking
    ):
        checks["attraction_exclusions"] = all(
            attraction_allowed(record, request)
            for record in result.candidates.get("attractions", ())
        )
    for section in request.sections:
        search = request.searches.get(section)
        count = request.stops if section == "attractions" else search.count
        if count:
            checks[f"{section}_count"] = len(getattr(result, section)) == count
        if section == "accommodations" and search.kind:
            checks["accommodation_type"] = all(
                item.kind.casefold().replace(" ", "") == search.kind for item in result.accommodations
            )
        if section == "food":
            if search.food_kind:
                checks["food_place_type"] = all(item.kind.casefold() == search.food_kind for item in result.food)
            if search.vegan:
                checks["vegan_evidence"] = all(item.vegan_friendly for item in result.food)
            if search.vegetarian:
                checks["vegetarian_evidence"] = all(
                    item.vegan_friendly or re.search(r"\bvegetarian\b", item.cuisine, re.I) for item in result.food
                )
        if search and search.budget is not None and getattr(result, section):
            if section != "attractions":
                checks[f"{section}_listed_price_match"] = all(
                    result.budget_statuses[section][record] in {"confirmed", "possible"}
                    for record in getattr(result, section)
                )
                continue
            if section == "attractions" and request.admission_total:
                prices = [result.admission_totals.get(request.visitor)]
            else:
                price_key = f"admission_price_{request.visitor}_usd"
                prices = [getattr(record, price_key) for record in result.attractions]
            checks[f"{section}_budget"] = all(
                price is not None and (price < search.budget if search.strict_budget else price <= search.budget)
                for price in prices
            )
    if result.plan is not None:
        start, _ = visit_window(request)
        period = lunch_break(request)
        visits = [visit.place for day in result.plan for visit in day]
        checks["schedule"] = (
            len(result.plan) == request.days and len(visits) == len(result.attractions)
            and set(visits) == set(result.attractions)
        )
        for index, day in enumerate(result.plan):
            weekday = None if request.weekday is None else (request.weekday + index) % 7
            earliest = start
            for visit in day:
                checks["schedule"] &= (
                    earliest + visit.transfer_minutes <= visit.start < visit.end <= itinerary_end(request)
                    and visit.end - visit.start == planned_visit_minutes(visit.place, request)
                    and any(a <= visit.start and visit.end <= b for a, b in listed_intervals(visit.place, weekday))
                    and (not period or visit.end <= period[0] or visit.start >= period[1])
                )
                earliest = visit.end
    return checks


def itinerary_metrics(request, result):
    if result.plan is None:
        return None
    start, end = visit_window(request)
    days = []
    for visits in result.plan:
        lunch = scheduled_lunch(request, visits)
        rest = lunch[1] - lunch[0] if lunch else 0
        visiting = sum(visit.end - visit.start for visit in visits)
        transfers = sum(visit.transfer_minutes for visit in visits)
        days.append({
            "stops": len(visits), "visit_minutes": visiting, "transfer_minutes": transfers,
            "lunch_and_rest_minutes": rest, "unused_minutes": end - start - visiting - transfers - rest,
        })
    return {
        "eligible_attractions": len(result.candidates.get("attractions", ())),
        "days": days,
        "totals": {field: sum(day[field] for day in days) for field in days[0]},
    }


def collect(cases, catalogue, rankers, generate):
    output = []
    for case, messages in cases.items():
        request = TripRequest()
        previous = {}
        for turn, message in enumerate(messages, 1):
            started = perf_counter()
            scope = validate_scope(request, message, catalogue)
            answer = scope.answer
            if scope.discovery:
                answer = suggest_destinations(scope.discovery, catalogue, rankers["semantic"])
            clarification = None if answer else interpret_request(request, scope.message, catalogue.destinations, generate)
            entry = {
                "case": case, "turn": turn, "query": message, "request": asdict(request),
                "clarification": clarification, "interpretation_seconds": perf_counter() - started,
            }
            if answer:
                entry["scope_answer"] = answer
            if scope.links:
                entry["links"] = dict(scope.links)
            if scope.notice:
                entry["scope_notice"] = scope.notice
            output.append(entry)
            if clarification or answer:
                continue
            for method, ranker in rankers.items():
                started = perf_counter()
                result = recommend_trip(catalogue, ranker, request)
                elapsed = perf_counter() - started
                ids = {record_id(item) for section in SECTIONS for item in getattr(result, section)}
                earlier = previous.get(method, set())
                union = ids | earlier
                changes = (1 - len(ids & earlier) / len(union) if union else 0) if method in previous else None
                previous[method] = ids
                entry[method] = {
                    "retrieve_and_select_seconds": elapsed,
                    "candidates": {section: [record_details(item) for item in records]
                                   for section, records in result.candidates.items()},
                    "selected": {section: [record_details(item) for item in getattr(result, section)]
                                 for section in request.sections},
                    "checks": result_checks(request, result), "admission_totals_usd": result.admission_totals,
                    "conditional_same_day_admission_usd": result.same_day_admission,
                    "stay_budget_comparison_units": {
                        record_id(stay): unit for stay, unit in result.stay_budget_units.items()
                    },
                    "budget_statuses": {
                        section: {record_id(record): status for record, status in statuses.items()}
                        for section, statuses in result.budget_statuses.items()
                    },
                    "trip_budget_note": result.trip_budget_note,
                    "itinerary_metrics": itinerary_metrics(request, result),
                    "lunch_breaks": [scheduled_lunch(request, day) for day in result.plan or ()],
                    "plan": None if result.plan is None else [
                        [{"id": record_id(visit.place), "name": visit.place.name,
                          "start_minute": visit.start, "end_minute": visit.end,
                          "transfer_buffer_minutes": visit.transfer_minutes} for visit in day]
                        for day in result.plan
                    ],
                    "empty_sections": result.empty, "notes": result.notes, "followup_jaccard_distance": changes,
                }
                if method == "semantic":
                    explanations = {}
                    explanation_start = perf_counter()
                    for section in request.sections:
                        for position, item in enumerate(getattr(result, section)):
                            explanations[record_id(item)] = asdict(explain_with_status(
                                generate if position == 0 else None, explanation_interest(request, section), item,
                            ))
                    entry[method]["explanations"] = explanations
                    entry[method]["explanation_seconds"] = perf_counter() - explanation_start
                    entry[method]["turn_seconds"] = (
                        entry["interpretation_seconds"] + entry[method]["retrieve_and_select_seconds"]
                        + entry[method]["explanation_seconds"]
                    )
    return output


def summarize(turns, methods, labels):
    summary = {}
    for method in methods:
        results = [turn[method] for turn in turns if method in turn and "attractions" in turn[method]["selected"]]
        precision, coverage, eligibility, constraint_rate = [], [], [], []
        for turn in turns:
            result = turn.get(method)
            if result is None or "attractions" not in result["selected"]:
                continue
            key = f"{turn['case']}/{turn['turn']}"
            checks = result["checks"]
            if result["selected"]["attractions"]:
                constraint_rate.append(all(checks.values()))
            if key not in labels.get("relevance", {}) or len(result["candidates"]["attractions"]) < 3:
                continue
            eligible_labels = labels["relevance"][key]
            top = [eligible_labels.get(record["id"]) for record in result["selected"]["attractions"][:3]]
            coverage.append(sum(type(label) is bool for label in top) / 3)
            eligibility.append(sum(type(eligible_labels.get(record["id"])) is bool
                                   for record in result["candidates"]["attractions"])
                               / len(result["candidates"]["attractions"]))
            if len(top) == 3 and all(type(label) is bool for label in top):
                precision.append(sum(top) / 3)
        summary[method] = {
            "attraction_result_turns": len(results),
            "attraction_turns_with_results": len(constraint_rate),
            "constraint_satisfaction_rate_for_nonempty_turns": mean(constraint_rate) if constraint_rate else None,
            "precision_at_3": mean(precision) if precision else None,
            "precision_at_3_judged_turns": len(precision),
            "labelled_eligible_turns": len(coverage),
            "top3_judgment_coverage": mean(coverage) if coverage else None,
            "eligible_pool_judgment_coverage": mean(eligibility) if eligibility else None,
            "median_retrieve_and_select_seconds": median(
                record["retrieve_and_select_seconds"] for record in results
            ) if results else None,
        }
    records = [turn["semantic"] for turn in turns if "semantic" in turn]
    grounded = []
    statuses = Counter()
    for turn in turns:
        for record, explanation in turn.get("semantic", {}).get("explanations", {}).items():
            statuses[explanation["status"]] += 1
            label = labels.get("grounding", {}).get(f"{turn['case']}/{turn['turn']}", {}).get(record)
            if explanation["text"] and type(label) is bool:
                grounded.append(label)
    summary["explanation_statuses"] = dict(statuses)
    summary["groundedness"] = mean(grounded) if grounded else None
    summary["groundedness_judged_explanations"] = len(grounded)
    summary["semantic_median_turn_seconds"] = median(record["turn_seconds"] for record in records) if records else None
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workbook", type=Path, default=WORKBOOK)
    parser.add_argument("--cases", type=Path, help="JSON object mapping case IDs to ordered chat turns")
    parser.add_argument("--labels", type=Path, help="Independent relevance and grounding judgments in JSON")
    parser.add_argument("--output", type=Path, help="Write report JSON to this file instead of stdout")
    parser.add_argument("--qwen", choices=("off", "auto", "cpu", "cuda"), default="off")
    args = parser.parse_args()
    os.environ["HF_HUB_OFFLINE"] = "1"
    cases = json.loads(args.cases.read_text(encoding="utf-8")) if args.cases else SMOKE_CASES
    labels = json.loads(args.labels.read_text(encoding="utf-8")) if args.labels else {}
    if not isinstance(cases, dict) or not cases or any(
        not isinstance(turns, list) or not turns or not all(isinstance(turn, str) for turn in turns)
        for turns in cases.values()
    ):
        parser.error("--cases must map each case ID to a nonempty list of chat messages")
    started = perf_counter()
    catalogue = load_catalogue(args.workbook)
    workbook_seconds = perf_counter() - started
    started = perf_counter()
    rankers = {"semantic": SemanticRanker(catalogue), "keyword": KeywordRanker()}
    index_seconds = perf_counter() - started
    measurements = []
    model_info = None
    generate = None
    if args.qwen != "off":
        started = perf_counter()
        generator = LocalGenerator(args.qwen)
        model_info = {
            "id": GENERATION_MODEL, "revision": GENERATION_REVISION, "path": str(generator.model_path),
            "torch": generator.torch.__version__, "cuda": generator.torch.version.cuda,
            "device": str(generator.device), "dtype": str(generator.model.dtype),
            "parameter_devices": sorted({str(parameter.device) for parameter in generator.model.parameters()}),
            "gpu": generator.torch.cuda.get_device_name(generator.device) if generator.device.type == "cuda" else None,
            "load_seconds": perf_counter() - started, "generation_calls": measurements,
        }
        generate = partial(generator.generate, measurements=measurements)
    turns = collect(cases, catalogue, rankers, generate)
    report = {
        "workbook_name": args.workbook.name,
        "workbook_sha256": hashlib.sha256(args.workbook.read_bytes()).hexdigest(),
        "workbook_load_seconds": workbook_seconds, "embedding_index_seconds": index_seconds,
        "embedding_model": EMBEDDING_MODEL, "embedding_revision": EMBEDDING_REVISION, "qwen": model_info,
        "summary": summarize(turns, rankers, labels), "turns": turns,
    }
    content = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False)
    if args.output:
        args.output.write_text(content + "\n", encoding="utf-8")
    else:
        print(content)


if __name__ == "__main__":
    main()
