"""Apply the frozen Phase 4E rubric and summarize the Phase 4F traces."""

from pathlib import Path
import json
from statistics import median, quantiles
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src"), str(ROOT / "app")]

from scripts.grade_chatbot_rag import grade_core, review_text
from scripts.verify_chatbot_reliability import DATA, OUT, write_json


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def read_runs(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def sample(runs, group, query):
    return [row for row in runs if row["group"] == group and row["query_id"] == query and row["repeat"] == 1]


def summarize_latency(runs):
    measured = [row for row in runs if not row["warmup"]]
    samples = [row["service_ms"] for row in measured]
    return {
        "turns": len(measured), "median_ms": median(samples), "p95_ms": quantiles(samples, n=100, method="inclusive")[94],
        "qwen_turns": sum(bool(row["qwen_calls"]) for row in measured),
        "qwen_calls": sum(len(row["qwen_calls"]) for row in measured),
        "qwen_failures": sum(call["status"] == "failed" for row in measured for call in row["qwen_calls"]),
        "generated_tokens": sum(row["generated_tokens"] for row in measured),
        "explanation_status_counts": {
            status: sum(detail["status"] == status for row in measured for detail in row["explanations"])
            for status in sorted({detail["status"] for row in measured for detail in row["explanations"]})
        },
        "samples": [{"query_id": row["query_id"], "repeat": row["repeat"], "turn": row.get("turn", 1),
                     "service_ms": row["service_ms"], "exclusive_service_ms": row["exclusive_service_ms"],
                     "qwen_calls": len(row["qwen_calls"])} for row in measured],
    }


def edge_checks(run):
    text = review_text(run).casefold()
    contains = lambda *values: all(value.casefold() in text for value in values)
    request = run["interpreted_request"]
    cards = any(run["selected_records"].values())
    match run["query_id"]:
        case "EC01":
            return [contains("couldn’t find", "Lantern Whale Observatory") and ("dataset" in text or "workbook" in text),
                    contains("check the name"), not (cards or run["scope_links"] or "$" in text)]
        case "EC02":
            return [contains("Stung Treng is not covered"), contains("Which destination") and not cards]
        case "EC03":
            return [contains("360 minutes", "90 minutes") and (request["stops"], request["visit_minutes"]) == (8, 45),
                    contains("fewer stops", "shorter visits", "more time"), run["plan"] is None]
        case "EC04":
            return [contains("Which destination"), contains("an attraction", "a place to stay"),
                    not (cards or request["destination"] or contains("the water is not covered"))]
        case "EC05":
            return [contains("international visitors", "above your $0"),
                    contains("Angkor Wat", "$37", "Angkor Pass"),
                    contains("Free for Cambodian citizens and children under 12 (passport required)") and not cards]
        case "EC06":
            return [contains("can’t confirm live performance times", "ticket availability", "sold out"),
                    contains("Phare Ponleu Selpak", "https://phareps.org/"),
                    contains("Requested local time: 19:30") and not contains("07:30") and not cards]
    raise ValueError(f"Unrecognized frozen edge case {run['query_id']}")


def known_cases(old, improved):
    rubric = read_json(DATA / "phase4e/rubric_frozen.json")
    core = []
    for case in rubric["core"]:
        query = case["query_id"]
        core.append({
            "query_id": query,
            "before": grade_core(case, sample(old, "core", query)[0]),
            "after": grade_core(case, sample(improved, "core", query)[0]),
        })
    prior_edges = {row["query_id"]: row for row in read_json(DATA / "phase4e/edge_provisional_assessments.json")
                   if row["arm"] == "original"}
    edges = []
    for case in rubric["edge"]:
        query = case["query_id"]
        observed = sample(improved, "edge", query)[0]
        checks = edge_checks(observed)
        assert len(checks) == len(case["checks"])
        edges.append({
            "query_id": query, "expected": case["checks"],
            "before": prior_edges[query],
            "after": {"checks_passed": checks, "pass": all(checks), "answer": review_text(observed)},
        })
    summary = {
        when: {
            "relevant_answers": sum(row[when]["answer_relevance"] for row in core),
            "complete_accurate_answers": sum(row[when]["complete_and_accurate"] for row in core),
            "facets_covered": sum(row[when]["completeness"]["covered"] for row in core),
            "facets_required": sum(row[when]["completeness"]["required"] for row in core),
            "edges_passed": sum(row[when]["pass"] for row in edges),
            "core_response_grounding": {
                key: sum(row[when]["combined_factual_accuracy"][key] for row in core)
                for key in ("supported", "unsupported", "contradicted", "checkable_claims")
            },
            "rag_support_claims": sum(row[when]["rag"]["groundedness"]["supported"] for row in core),
            "rag_checkable_claims": sum(row[when]["rag"]["groundedness"]["checkable_claims"] for row in core),
            "rag_relevant_context": sum(row[when]["rag"]["context_relevance"]["relevant"] for row in core),
            "rag_supplied_context": sum(row[when]["rag"]["context_relevance"]["supplied"] for row in core),
            "rag_applicable_core_queries": sum(bool(row[when]["rag"]["groundedness"]["checkable_claims"]) for row in core),
        }
        for when in ("before", "after")
    }
    result = {
        "provenance": "Before uses the verified Phase 4E original-arm traces and reviewed judgments. "
                      "After uses the same frozen requirements and first measured replies with AI-assisted provisional assessment.",
        "core_summary": summary, "core": core, "edge": edges,
    }
    write_json(OUT / "known_case_regression.json", result)
    print(json.dumps(summary, indent=2))


SUPPLEMENTARY_REVIEW = {
    "RF01": ("fail", "pass", "Baseline interpreted the descriptive clause as a second destination. The improved reply stays in Battambang and includes the traditional house.", "supported; an art-space alternative is broader than requested"),
    "RF02": ("pass", "pass", "Both ask which of the requested destinations to plan first.", "inapplicable; clarification"),
    "RF03": ("pass", "pass", "Both disclose the Ratanakiri coverage gap without substitution.", "supported; catalogue coverage"),
    "RF04": ("pass", "pass", "Both give the museum and its listed 17:00 closing time without cards.", "supported; hours and venue link"),
    "RF05": ("partial", "pass", "Baseline asks which place the user means. The improved reply names the missing venue, offers a spelling check and gives no unrelated cards.", "inapplicable; catalogue lookup and clarification"),
    "RF06": ("fail", "pass", "Baseline parsed 08:15 and ignored the midnight endpoint. The improved plan spans only the requested 20:15–24:00 window.", "supported; checked stop times against the window and workbook hours"),
    "RF07": ("fail", "pass", "Baseline schedules an itinerary with the wrong time interpretation. Improved reports 160 versus 60 minutes before proposing relaxation.", "inapplicable to venue facts; arithmetic independently checkable"),
    "RF08": ("pass", "pass", "Both report $10 above $2 and retain all listed age conditions and the official source.", "supported; listed admissions and conditions"),
    "RF09": ("fail", "pass", "Baseline asks for a destination. Improved gives the exhibit topics and historic connection from two workbook sentences without unrelated cards.", "supported; both sentences match the description"),
    "RF10": ("fail", "pass", "Baseline suggests an attraction without disclosing the live limits. Improved gives 19:15 as the requested time, explicitly declines to verify live details and supplies the listed source.", "supported; official source and no actual showtime asserted"),
    "RF11": ("fail", "pass", "Baseline treats the water as a destination. Improved asks for a destination and makes no location assumption.", "inapplicable; clarification"),
    "RF12": ("pass", "pass", "Both identify a Kampot riverfront hotel with the listed $63–$75 room range.", "supported; stay environment and price fields"),
    "RF13": ("pass", "pass", "Both dialogues retain the vegan and lunch preferences when the destination changes from Kampot to Siem Reap.", "supported; displayed candidates have listed vegan and lunch options"),
    "RF14": ("fail", "pass", "Baseline schedules a 20-minute stop around 09:00. Improved interprets the 23:00–01:00 window and offers a 30-minute listed-hours stop.", "supported; checked the stop and workbook hours"),
    "RF15": ("pass", "pass", "Both state the listed fees and separate admission from the Angkor Pass.", "supported; admission and pass conditions"),
}


def supplementary_cases(old, improved):
    rubric = read_json(OUT / "supplementary_cases_frozen.json")
    results = []
    for case in rubric["cases"]:
        query = case["query_id"]
        before, after, reason, grounding = SUPPLEMENTARY_REVIEW[query]
        result = {"query_id": query, "frozen_expected": case["expected"], "frozen_evidence": case["evidence"],
                  "baseline_outcome": before, "improved_outcome": after, "reason": reason, "improved_grounding": grounding}
        for when, runs in (("baseline", old), ("improved", improved)):
            rows = []
            for row in sample(runs, "supplementary", query):
                calls = [call for call in row["qwen_calls"] if call["purpose"] == "rag_detail_selection"]
                evidence = row["selected_evidence"]
                model_details = [detail for detail in row["explanations"] if detail["status"] == "model_selected"]
                checks = [any(evidence.get(detail["record_id"], "") == value for call in calls
                              if call["record_id"] == detail["record_id"] for value in call["retrieved_snippets"].values())
                          for detail in model_details]
                rows.append({
                    "turn": row["turn"], "reply": row["answer_text"], "selected_names_by_section": {
                        section: [item["name"] for item in records] for section, records in row["selected_records"].items()
                    }, "plan": row["plan"], "constraint_checks": row["constraint_checks"],
                    "warm_ms": row["service_ms"], "generation": row["generation_status"],
                    "rag_context_snippets": sum(len(call["retrieved_snippets"]) for call in calls),
                    "rag_selected_details": len(checks), "rag_selected_details_supported": sum(checks) if checks else None,
                    "deterministic_explanations": [detail for detail in row["explanations"] if detail not in model_details],
                })
            assert len(rows) == len(case["turns"])
            result[when + "_measured_turns"] = rows
        results.append(result)
    write_json(OUT / "supplementary_results.json", {
        "provenance": "AI-assisted provisional review against preregistered workbook and behavior expectations.",
        "case_count": len(results), "cases": results,
        "baseline_pass": sum(row["baseline_outcome"] == "pass" for row in results),
        "improved_pass": sum(row["improved_outcome"] == "pass" for row in results),
    })


if __name__ == "__main__":
    original = [row for row in read_runs(DATA / "phase4e/chatbot_runs.jsonl") if row["arm"] == "original"]
    baseline = read_runs(OUT / "baseline_traces.jsonl")
    improved = read_runs(OUT / "improved_traces.jsonl")
    known_cases(original, improved)
    supplementary_cases(baseline, improved)
    write_json(OUT / "latency_comparison.json", {
        "measurement": "Warm wall-clock service latency excluding renderer capture, network transport and model loading.",
        "production_original_encoder_only": True,
        **{name: summarize_latency([row for row in runs if row["group"] == group])
           for name, runs, group in (
               ("known_before", original, "core"), ("known_after", improved, "core"),
               ("supplementary_before", baseline, "supplementary"), ("supplementary_after", improved, "supplementary"),
           )},
    })
