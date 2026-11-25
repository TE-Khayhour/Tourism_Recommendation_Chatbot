"""Replay scope cases through Streamlit and save the displayed replies."""

import argparse
from copy import deepcopy
from dataclasses import asdict
from hashlib import sha256
import json
import os
from pathlib import Path

from streamlit.testing.v1 import AppTest


ROOT = Path(__file__).resolve().parents[1]
CASES = Path(__file__).resolve().parent / "cases" / "workbook_pilot_scope_cases.json"
ANSWERS = {
    "unsupported-kratie": ("Kratie", "not covered"),
    "unsupported-mondulkiri": ("Mondulkiri", "not covered"),
    "unsupported-bangkok": ("Bangkok", "not covered"),
    "transport-fare": ("exact transportation fares",),
    "live-weather": ("live weather forecasts",),
    "live-availability": ("Villa Vedici", "live room availability"),
    "booking": ("make hotel bookings",),
    "exchange": ("live exchange rates",),
    "unrelated": ("Cambodia tourism",),
    "named-admission-budget": ("Angkor Wat", "$37", "$5 admission limit", "Angkor Pass"),
    "destination-uncertainty": ("Which places interest you", "Siem Reap"),
    "multiple-destinations": ("one destination at a time", "separately"),
    "named-admission": ("Angkor Wat", "$37", "Angkor Pass"),
    "named-hours": ("Royal Palace", "17:00"),
    "named-location": ("Villa Vedici is in Kampot",),
    "named-stay-price": ("$32", "$125 per room"),
    "named-boat-fee": ("Kampong Phluk", "$20.00/person", "Confirm current fares"),
    "ratanakiri": ("Ratanakiri is not covered",),
    "pursat": ("Pursat is not covered",),
    "province-paraphrase": ("Oddar Mean Chey is not covered",),
    "restaurant-reservation": ("Holy Crab", "can’t make restaurant reservations", "table availability"),
    "buy-ticket": ("can’t purchase tickets or passes",),
    "hotel-reservation": ("Villa Vedici", "can’t make hotel bookings", "availability"),
    "greeting-capabilities": ("I can suggest workbook-listed",),
    "greeting": ("Hello!",),
    "thanks": ("You’re welcome!",),
    "coverage": ("The tourism workbook covers", "Siem Reap"),
    "unknown-place": ("“Disneyland”", "couldn’t find", "workbook"),
    "unknown-place-paraphrase": ("“Silver Butterfly Museum”", "couldn’t find"),
    "live-opening": ("Angkor Wat", "05:00", "18:00", "can’t confirm real-time opening status"),
    "live-opening-paraphrase": ("Royal Palace", "17:00", "can’t confirm real-time opening status"),
}
MIXED = {
    "mixed-rain": ("Kampot", "attractions", "live weather forecasts"),
    "mixed-temperature": ("Siem Reap", "attractions", "live weather forecasts"),
    "mixed-fare": ("Phnom Penh", "attractions", "exact transportation fares"),
    "mixed-reservation": ("Kampot", "accommodations", "restaurant reservations"),
    "mixed-availability": ("Kep", "attractions", "live room availability"),
}


def active_preferences(request):
    return {key: value for key, value in asdict(request).items()
            if key not in {"uncovered_destination", "destination_choice_pending"}}


def check_case(case, turn, request, before, response, links):
    answer = response["content"]
    result = response.get("results")
    if case in ANSWERS:
        assert result is None and all(part in answer for part in ANSWERS[case]), answer
        assert active_preferences(request) == active_preferences(before)
        if case in {"live-availability", "hotel-reservation", "restaurant-reservation"}:
            assert "Website" in links
        if case == "buy-ticket":
            assert "Ticket information" in links
        return
    if case.startswith("discover-"):
        assert result is None and "destinations with matching attractions" in answer and answer.count("• ") >= 2
        assert active_preferences(request) == active_preferences(before)
        return
    if case == "temple-budget-recovery":
        assert request.interest == "ancient temples" and request.days == 2
        if turn in (3, 4, 5, 6):
            assert result is None and request == before
        else:
            assert result.attractions
        if turn == 2:
            assert request.searches["attractions"].budget == 40
            assert result.admission_totals == {"foreign": 37}
            assert sorted(map(len, result.plan)) == [0, 5]
            assert all("Temple" in place.name for place in result.attractions)
            assert any("Shared-pass stops" in note for note in result.notes)
        if turn == 7:
            assert request.destination == "Phnom Penh" and request.searches["attractions"].budget == 40
        return
    if case == "conversation-recovery":
        if turn in (2, 3, 5):
            assert result is None
            assert ("Kratie" if turn in (2, 3) else "exact transportation fares") in answer
            assert active_preferences(request) == active_preferences(before)
        if turn in (4, 6, 7, 8):
            assert request.destination == "Battambang" and "historical" in request.interest
            assert request.stops == 3
        if turn == 7:
            assert result is None and "international visitor prices" in answer
        if turn == 8:
            assert request.available_minutes == 240 and request.visitor == "foreign"
            assert request.searches["attractions"].budget == 10
            assert result.attractions and result.admission_totals["foreign"] <= 10
            assert all(540 <= visit.start < visit.end <= 780 for day in result.plan for visit in day)
        return
    assert result is not None, answer
    if case in MIXED:
        destination, section, limitation = MIXED[case]
        assert request.destination == destination and request.sections == (section,)
        assert getattr(result, section) and limitation in answer
    if case in {"find-restaurant", "find-hotel"}:
        section = "food" if case == "find-restaurant" else "accommodations"
        assert request.sections == (section,) and getattr(result, section)
    if case == "large-count":
        assert len(result.attractions) == min(14, len(result.candidates["attractions"]))
        assert any("of the 20 requested" in note and "eligible attractions" in note for note in result.notes)
    elif case == "short-window":
        assert 0 < len(result.attractions) < 10
        assert any("of the 10 requested" in note for note in result.notes)
    elif case == "no-matching-hotel":
        assert not result.accommodations and request.searches["accommodations"].stars == 5
        assert any("5-star hotel price under USD 5 per night" in note for note in result.notes)
    elif case == "destination-spelling":
        assert request.destination == "Siem Reap" and result.attractions
    elif case == "partial":
        assert result.attractions and result.admission_totals
        assert "exact transportation fares" in answer and "workbook listings" in answer


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=Path, nargs="+", default=[CASES])
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    os.environ["HF_HUB_OFFLINE"] = "1"
    cases = {name: turns for path in args.cases for name, turns in json.loads(path.read_text(encoding="utf-8")).items()}
    app = AppTest.from_file(str(ROOT / "app/main.py")).run(timeout=60)
    assert not app.sidebar.radio
    assert app.sidebar.checkbox(key="use_local_qwen").value
    from tourism_chatbot.catalogue import WORKBOOK
    from tourism_chatbot.settings import EMBEDDING_MODEL, EMBEDDING_REVISION, GENERATION_MODEL, GENERATION_REVISION

    turns = []
    for case, messages in cases.items():
        app.sidebar.button[0].click().run()
        for turn, message in enumerate(messages, 1):
            before = deepcopy(app.session_state["pilot_request"])
            app.chat_input[0].set_value(message).run(timeout=120)
            assert not app.exception, app.exception
            request = app.session_state["pilot_request"]
            response = app.session_state["pilot_messages"][-1]
            reply = app.chat_message[-1]
            links = {element.proto.label: element.proto.url for element in reply.get("link_button")}
            try:
                check_case(case, turn, request, before, response, links)
            except AssertionError as error:
                raise AssertionError(f"{case} turn {turn}: {response['content']}") from error
            result = response.get("results")
            turns.append({
                "case": case, "turn": turn, "message": message, "displayed_answer": reply.get("text")[0].value,
                "links": links, "request": asdict(request), "follow_up": response.get("follow_up"),
                "selected": ({section: [record.name for record in getattr(result, section)]
                              for section in request.sections} if result is not None else {}),
                "notes": result.notes if result is not None else [],
                "admission_totals_usd": result.admission_totals if result is not None else {},
                "plan": None if result is None or result.plan is None else [
                    [visit.place.name for visit in day] for day in result.plan
                ],
            })
    report = {
        "workbook": WORKBOOK.name, "workbook_sha256": sha256(WORKBOOK.read_bytes()).hexdigest(),
        "embedding_model": EMBEDDING_MODEL, "embedding_revision": EMBEDDING_REVISION,
        "generation_model": GENERATION_MODEL, "generation_revision": GENERATION_REVISION,
        "turns": turns,
    }
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{len(turns)} Streamlit turns passed")


if __name__ == "__main__":
    main()
