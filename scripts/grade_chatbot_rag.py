"""Score the captured Phase 4E turns provisionally and export a compact review CSV."""

from collections import Counter
import csv
import json
from pathlib import Path
import re
from statistics import median, quantiles
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts import evaluate_chatbot_rag as experiment
from scripts import evaluate_final_attractions as phase4d
from scripts.evaluate_attraction_baselines import digest, read_json, require_equal
from tourism_chatbot.catalogue import CataloguePlace
from tourism_chatbot.recommendation.trip import admission, admission_total, listed_admissions, shared_pass

OUT = experiment.OUT


def clean(text):
    return " ".join(text.replace("**", "").replace("\\$", "$").split())


def contains(text, fragment):
    return bool(fragment) and clean(fragment).casefold() in clean(text).casefold()


def atomic_facts(text):
    """Use source-preserving units for clauses and separately listed offerings."""
    segments = re.split(
        r"(?<=[.!?])\s+|;\s*|,\s+(?=(?:featuring|offering|known for|providing|showcasing|housing|including)\b)",
        clean(text), flags=re.I,
    )
    facts = []
    for segment in segments:
        if re.match(r"^(?:use|confirm|check|ask|please|avoid|allow)\b", segment, re.I):
            continue
        if relative := re.fullmatch(r"(.*)\s+that support\s+(.+)\s+and\s+(.+)", segment, re.I):
            facts.extend(part.strip(" .,!") for part in relative.groups())
            continue
        offerings = re.search(r"\b(?:featuring|offering|providing|showcasing|housing|including|known for)\b", segment, re.I)
        if offerings:
            lead = segment[:offerings.start()].strip(" ,.")
            if lead:
                facts.append(lead)
            facts.extend(part.strip(" .,") for part in re.split(r",\s*(?:and\s+)?", segment[offerings.end():]) if part.strip(" .,"))
        elif segment.strip(" .,"):
            facts.append(segment.strip(" ,."))
    return facts


def claim(text, status, evidence, record=None):
    return {"claim": clean(text), "status": status, "evidence": evidence, "record_id": record}


def compare_text_claim(statement, fragment, sources, record, absent="unsupported"):
    for evidence in sources:
        if contains(evidence, fragment):
            return claim(statement, "supported", evidence, record)
    return claim(statement, absent, " | ".join(filter(None, sources)), record)


def cards(run):
    by_name = {row["name"]: row for rows in run["selected_records"].values() for row in rows}
    events = run["rendered_answer"]
    for i, event in enumerate(events):
        if event["kind"] != "subheader" or event["text"] not in by_name:
            continue
        scope = event["blocks"]
        contents = []
        for detail in events[i + 1:]:
            if detail["blocks"][:len(scope)] != scope or detail["kind"] == "subheader":
                break
            contents.append(detail)
        yield by_name[event["text"]], contents


def facet_checks(case, card_list):
    results = []
    for facet in case["facets"]:
        matches = []
        for row, events in card_list:
            if row["id"] not in facet["source_ids"]:
                continue
            matched = next((event["text"] for event in events if any(
                re.search(expr, clean(event["text"]), re.I) for expr in facet["text_patterns"]
            )), None)
            if matched:
                matches.append({"record_id": row["id"], "answer_evidence": matched,
                                "workbook_evidence": case["evidence"][row["id"]]["description"]})
        matched = len({row["record_id"] for row in matches}) >= facet["minimum_matches"]
        results.append({"id": facet["id"], "required": facet["required"],
                        "status": "supported_answer" if matched else "missing_requested_fact", "matches": matches,
                        "expected_ids": facet["source_ids"]})
    return results


def attraction_claims(record, events, run):
    """Audit visible fields against workbook records, including each visitor category."""
    key = record["id"]
    place = CataloguePlace(**{name: value for name, value in record.items() if name != "id"})
    found = [claim(place.name, "supported", f"Workbook name and ID {key}.", key)]
    disclosures = []
    candidate_detail = run["selected_evidence"].get(key, "")
    if candidate_detail.casefold() in {place.category.casefold(), place.sub_category.casefold()}:
        candidate_detail = ""
    expected_detail = candidate_detail or place.description
    model_detail = any(row["record_id"] == key and row["status"] == "model_selected" for row in run["explanations"])
    visitor = None
    for event in events:
        text = clean(event["text"])
        if event["kind"] == "write" and text in ("Cambodian visitors", "International visitors"):
            visitor = "local" if text.startswith("Cambodian") else "foreign"
            continue
        if event["kind"] == "write" and text == clean(expected_detail):
            if not (model_detail and candidate_detail):
                found.extend(compare_text_claim(fact, fact, [place.description], key)
                             for fact in atomic_facts(text))
            continue
        location = place.area or place.destination
        if event["kind"] == "write" and text == " · ".join(filter(None, (place.category, place.sub_category, location))):
            for field in (place.category, place.sub_category, location):
                if field:
                    found.append(claim(field, "supported", field, key))
            continue
        if event["kind"] == "markdown" and text.startswith("Listed hours · "):
            shown = text.split(" · ")[1:]
            expected = list(filter(None, (place.open_days, place.opening_hours)))
            found.extend(claim(field, "supported" if field in expected else "contradicted",
                               " · ".join(expected), key) for field in shown)
        elif event["kind"] == "markdown" and text.startswith("Estimated visit · "):
            visits = [visit for day in run["plan"] or [] for visit in day if visit["id"] == key]
            value = visits[0]["end"] - visits[0]["start"] if visits else place.estimated_visit_minutes
            found.append(compare_text_claim(text, text.rsplit(" · ", 1)[-1], [f"{value} minutes"], key, "contradicted"))
        elif event["kind"] == "markdown" and text.startswith("Suggested visit · "):
            visits = [visit for day in run["plan"] or [] for visit in day if visit["id"] == key]
            expected = [f"{v['start']//60:02d}:{v['start']%60:02d}–{v['end']//60:02d}:{v['end']%60:02d}" for v in visits]
            found.append(compare_text_claim(text, text.split(" · ")[-1], expected, key))
        elif event["kind"] == "markdown" and text.startswith("Estimated transfer buffer · "):
            visits = [visit for day in run["plan"] or [] for visit in day if visit["id"] == key]
            found.append(compare_text_claim(text, text.split(" · ")[-1],
                         [f"{v['transfer_minutes']} minutes from the previous stop" for v in visits], key))
        elif event["kind"] == "markdown" and visitor:
            amount = admission(place, visitor)
            pass_name = shared_pass(place) if visitor == "foreign" else ""
            separate = pass_name and "standalone" in place.extra_fee_note.casefold() and amount is not None
            prefix = f"{visitor} admission"
            if text == "Admission price unknown":
                if amount is None:
                    disclosures.append({"record_id": key, "disclosure": text, "workbook_field": f"{visitor}_price_usd"})
                else:
                    found.append(claim(f"{prefix} · {text}", "contradicted", str(amount), key))
            else:
                expected = (f"${amount:g} standalone ticket" if separate else "Shared ticket" if pass_name else
                            "Free admission" if amount == 0 else f"${amount:g} admission" if amount is not None else "")
                found.append(claim(f"{prefix} · {text}", "supported" if expected == text else "contradicted",
                                   f"Workbook visitor price {amount}; pass {pass_name or 'none'}.", key))
            visitor = None
        elif event["kind"] == "write" and text.startswith("Also included in "):
            found.append(compare_text_claim(text, text.removeprefix("Also included in "), [shared_pass(place) or ""], key))
        elif event["kind"] == "markdown" and text != "Before you visit":
            found.extend(compare_text_claim(fact, fact, [place.ticket_conditions, place.extra_fee_note], key)
                         for fact in atomic_facts(text))
        elif event["kind"] == "link_button":
            expected = [place.map_url, place.source_url]
            if event["url"] not in expected:
                found.append(claim(f"{text} · {event['url']}", "unsupported", str(expected), key))
    return found, disclosures


def tally(claims):
    counts = Counter(item["status"] for item in claims)
    n = sum(counts.values())
    return {"supported": counts["supported"], "unsupported": counts["unsupported"],
            "contradicted": counts["contradicted"], "checkable_claims": n,
            "rate": counts["supported"] / n if n else None}


def grade_rag(case, run, displayed_ids):
    contexts, claims = [], []
    for call in run["qwen_calls"]:
        if call["purpose"] != "rag_detail_selection":
            continue
        key = call["record_id"]
        for index, snippet in call["retrieved_snippets"].items():
            relevant = any(key in facet["source_ids"] and any(re.search(pattern, snippet, re.I)
                           for pattern in facet["text_patterns"]) for facet in case["facets"])
            contexts.append({"record_id": key, "number": index, "snippet": snippet, "relevant": relevant,
                             "reason": "Matches a frozen requested facet." if relevant else
                             "Supplied detail does not address the specific frozen requested facets."})
        shown = run["selected_evidence"].get(key)
        status = next((item["status"] for item in run["explanations"] if item["record_id"] == key), "")
        if shown and key in displayed_ids and status == "model_selected":
            for fact in atomic_facts(shown):
                claims.append(compare_text_claim(fact, fact, list(call["retrieved_snippets"].values()), key))
    score = tally(claims)
    result = {"generated_claims": claims, "groundedness": score, "context_judgments": contexts,
              "context_relevance": {"relevant": sum(row["relevant"] for row in contexts), "supplied": len(contexts),
                                    "rate": sum(row["relevant"] for row in contexts) / len(contexts) if contexts else None}}
    if not contexts:
        result["context_unavailable_reason"] = "No numbered retrieval details supplied to Qwen."
    if not score["checkable_claims"]:
        result["groundedness_unavailable_reason"] = "No visible factual detail selected by Qwen."
    return result


def body_claims(run, card_list):
    claims, disclosures = [], []
    intro = re.search(r"I found (\d+) suggestion", run["answer_text"])
    if intro:
        claims.append(claim(intro[0], "supported" if int(intro[1]) == len(card_list) else "contradicted",
                            f"{len(card_list)} card renderings in the captured reply."))
    attractions = {item["id"]: CataloguePlace(**{k: v for k, v in item.items() if k != "id"})
                   for item in run["selected_records"].get("attractions", [])}
    for line in run["answer_text"].splitlines():
        price = re.fullmatch(r"(Estimated admission|Admission for one)\s+(?:for one )?"
                             r"(Cambodian|international) visitor(?: on an eligible same-day visit)?\s*·\s*(.*)\.", line)
        if not price:
            continue
        visitor = "local" if price[2] == "Cambodian" else "foreign"
        if run["plan"] is not None:
            amount = admission_total([[attractions[item["id"]] for item in day] for day in run["plan"]], visitor)
        elif price[1] == "Admission for one":
            amount = admission_total([list(attractions.values())], visitor)
        else:
            amount = listed_admissions(list(attractions.values()), visitor)
        if "unavailable" in price[3] and amount is None:
            disclosures.append({"record_id": None, "disclosure": line, "workbook_field": f"{visitor} admission total"})
        else:
            stated = re.fullmatch(r"\$(\d+(?:\.\d+)?)", price[3])
            supported = amount is not None and stated is not None and float(stated[1]) == amount
            claims.append(claim(line, "supported" if supported else "contradicted",
                                f"Workbook admission total for the displayed selections: {amount}."))
    return claims, disclosures


def grade_core(case, run):
    card_list = list(cards(run))
    facets = facet_checks(case, card_list)
    selected = {row["id"]: row for rows in run["selected_records"].values() for row in rows}
    checks = {
        "destination": bool(selected) and all(row["destination"] == case["destination"] for row in selected.values()),
        "approved_location_pool": bool(selected) and set(selected).issubset(case["hard_eligible_ids"]),
        **{f"production_{key}": value for key, value in run["constraint_checks"].items()},
    }
    fact_claims, disclosures = [], []
    for row, events in card_list:
        if "attraction_id" in row:
            found, cautions = attraction_claims(row, events, run)
            fact_claims.extend(found)
            disclosures.extend(cautions)
    body, cautions = body_claims(run, card_list)
    fact_claims.extend(body)
    disclosures.extend(cautions)
    rag = grade_rag(case, run, [row["id"] for row, events in card_list
                                if any(clean(event["text"]) == clean(run["selected_evidence"].get(row["id"], ""))
                                       for event in events if event["kind"] == "write")])
    combined = tally(fact_claims + rag["generated_claims"])
    count = sum(facet["status"] == "supported_answer" for facet in facets)
    relevant_cards = {key: case["relevance_labels"].get(key) for key in selected}
    visible_match = any(facet["matches"] for facet in facets)
    relevance = all(checks.values()) and visible_match
    completeness = count == len(facets)
    justification = (
        f"{count}/{len(facets)} requested facets covered; "
        f"{sum(value == 0 for value in relevant_cards.values())} displayed grade-0 cards; "
        f"{sum(value is None for value in relevant_cards.values())} displayed unjudged/out-of-pool cards."
        + (" Failed hard constraint(s): " + ", ".join(key for key, value in checks.items() if not value)
           if not all(checks.values()) else "")
    )
    return {"query_id": case["query_id"], "arm": run["arm"], "answer_relevance": relevance,
            "answer_relevance_justification": justification, "constraints": checks, "shown_relevance_labels": relevant_cards,
            "facets": facets, "completeness": {"covered": count, "required": len(facets), "rate": count / len(facets)},
            "complete_and_accurate": relevance and completeness and not (combined["unsupported"] or combined["contradicted"]),
            "deterministic_claims": fact_claims, "deterministic_factual_accuracy": tally(fact_claims),
            "appropriately_disclosed": disclosures, "combined_factual_accuracy": combined, "rag": rag,
            "generation_status": run["generation_status"], "explanation_statuses": run["explanations"]}


def review_text(run):
    return "\n".join((event["text"] + (" · " + event["url"] if "url" in event else ""))
                     for event in run["rendered_answer"] if event["kind"] != "html")


def grade_edge(case, run):
    from scripts.phase4e_edge_review import EDGE_JUDGMENTS

    verdict = EDGE_JUDGMENTS[(case["query_id"], run["arm"])]
    require_equal(len(verdict["checks_passed"]), len(case["checks"]), "Edge requirement count")
    require_equal(all(verdict["checks_passed"]), verdict["pass"], "Edge overall decision")
    text = review_text(run)
    require_equal(all(fragment.casefold() in text.casefold() for fragment in verdict["observed_excerpts"]), True,
                  f"Recorded edge excerpts for {case['query_id']}/{run['arm']}")
    return {"query_id": case["query_id"], "arm": run["arm"], "expected": case["checks"],
            **verdict, "constraint_checks": run["constraint_checks"]}


def summarize_times(rows):
    counts = {}
    for arm in experiment.ARMS:
        turns = [row for row in rows if row["arm"] == arm and row["group"] == "core" and not row["warmup"]]
        require_equal(len(turns), 30, "Measured core run count")
        samples = [row["service_ms"] for row in turns]
        stages = {key: median(row["exclusive_service_ms"][key] for row in turns)
                  for key in turns[0]["exclusive_service_ms"]}
        counts[arm] = {
            "measured_runs": len(turns), "median_ms": median(samples),
            "p95_ms": quantiles(samples, n=100, method="inclusive")[94],
            "exclusive_stage_median_ms": stages, "timeouts": sum(row["timeout"] for row in turns),
            "runs_with_qwen": sum(bool(row["qwen_calls"]) for row in turns),
            "qwen_calls": sum(len(row["qwen_calls"]) for row in turns),
            "qwen_errors": sum(call["status"] == "failed" for row in turns for call in row["qwen_calls"]),
            "generated_tokens": sum(row["generated_tokens"] for row in turns),
            "token_counts_available_runs": sum(row["token_count_available"] for row in turns),
            "active_generation_median_ms": median([row["exclusive_service_ms"]["qwen"] for row in turns if row["qwen_calls"]] or [0])
            if any(row["qwen_calls"] for row in turns) else None,
            "samples": [{"query_id": row["query_id"], "repeat": row["repeat"], "service_ms": row["service_ms"],
                         "exclusive_stage_ms": row["exclusive_service_ms"], "generated_tokens": row["generated_tokens"],
                         "token_count_available": row["token_count_available"],
                         "qwen_call_count": len(row["qwen_calls"])} for row in turns],
        }
    return counts


def deterministic_relevance(core):
    """Separate answers without displayed Qwen-selected facts from RAG answers."""
    summary = {}
    for arm in experiment.ARMS:
        cases = [grade for grade in core if grade["arm"] == arm and not grade["rag"]["generated_claims"]]
        summary[arm] = {
            "queries": len(cases), "relevant": sum(grade["answer_relevance"] for grade in cases),
            "per_query": [{"query_id": grade["query_id"], "relevant": grade["answer_relevance"],
                           "justification": grade["answer_relevance_justification"]} for grade in cases],
        }
    return summary


def write_review(samples, core, edges):
    judgments = {(item["query_id"], item["arm"]): item for item in core + edges}
    fields = ("query_id", "configuration", "request", "full_answer_text", "supplied_rag_context",
              "expected_or_required", "provisional_judgment", "evidence_or_reason", "reviewer_decision", "reviewer_notes")
    with (OUT / "manual_review.csv").open("x", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        for run in samples:
            item = judgments[(run["query_id"], run["arm"])]
            contexts = "\n".join(f"{c['record_id']} · {c['snippet']}"
                                  for c in item.get("rag", {}).get("context_judgments", []))
            requirements = item.get("expected") or [facet["required"] for facet in item["facets"]]
            if "pass" in item:
                verdict = f"Edge pass: {item['pass']}"
                basis = item["reason"]
            else:
                verdict = (f"Relevant: {item['answer_relevance']}; "
                           f"complete and accurate: {item['complete_and_accurate']}; "
                           f"groundedness: {item['rag']['groundedness']['rate']}; "
                           f"context relevance: {item['rag']['context_relevance']['rate']}")
                basis = item["answer_relevance_justification"] + "\n" + "\n".join(
                    f"{facet['id']} · {facet['status']} · " + " | ".join(
                        (f"{part['record_id']}: {part['answer_evidence']}" for part in facet["matches"]))
                    for facet in item["facets"])
            rendered = review_text(run)
            if run.get("follow_up"):
                rendered += "\nPersonalize your trip\n" + run["follow_up"] + "\nReply if you’d like to refine these suggestions."
            writer.writerow({"query_id": run["query_id"], "configuration": run["arm"], "request": run["request_text"],
                             "full_answer_text": rendered, "supplied_rag_context": contexts,
                             "expected_or_required": "\n".join(requirements), "provisional_judgment": verdict,
                             "evidence_or_reason": basis, "reviewer_decision": "", "reviewer_notes": ""})


def run_assessment():
    capture = read_json(OUT / "capture_integrity.json")
    runs_path = OUT / "chatbot_runs.jsonl"
    rubric_path = OUT / "rubric_frozen.json"
    require_equal(digest(runs_path), capture["runs_sha256"], "Captured-turn checksum")
    require_equal(digest(rubric_path), capture["rubric_sha256"], "Frozen rubric checksum")
    if (OUT / "comparative_summary.json").exists():
        raise FileExistsError("Preserving existing Phase 4E assessment.")
    rows = [json.loads(line) for line in runs_path.read_text(encoding="utf-8").splitlines()]
    require_equal(len(rows), 92, "Phase 4E turn count")
    rubric = read_json(rubric_path)
    maps = {group: {case["query_id"]: case for case in rubric[group]} for group in ("core", "edge")}
    samples = [row for row in rows if row["repeat"] == 1]
    core = [grade_core(maps["core"][row["query_id"]], row) for row in samples if row["group"] == "core"]
    edge = [grade_edge(maps["edge"][row["query_id"]], row) for row in samples if row["group"] == "edge"]
    times = summarize_times(rows)
    summary = {}
    for arm in experiment.ARMS:
        grades = [grade for grade in core if grade["arm"] == arm]
        edge_grades = [grade for grade in edge if grade["arm"] == arm]
        arm_runs = [row for row in samples if row["group"] == "core" and row["arm"] == arm]
        supplied = [item for grade in grades for item in grade["rag"]["context_judgments"]]
        grounded = [item for grade in grades for item in grade["rag"]["generated_claims"]]
        det_claims = [item for grade in grades for item in grade["deterministic_claims"]]
        n_facets = sum(grade["completeness"]["required"] for grade in grades)
        supported_facets = sum(grade["completeness"]["covered"] for grade in grades)
        summary[arm] = {
            "core_queries": len(grades), "answer_relevant": sum(grade["answer_relevance"] for grade in grades),
            "complete_and_accurate": sum(grade["complete_and_accurate"] for grade in grades),
            "facets_covered": supported_facets, "facets_required": n_facets,
            "deterministic_factual_accuracy": tally(det_claims), "overall_factual_accuracy": tally(grounded + det_claims),
            "rag_groundedness": tally(grounded),
            "context_relevance": {"relevant": sum(item["relevant"] for item in supplied), "supplied": len(supplied),
                                  "rate": sum(item["relevant"] for item in supplied) / len(supplied) if supplied else None},
            "rag_groundedness_eligible_queries": sum(grade["rag"]["groundedness"]["rate"] is not None for grade in grades),
            "context_eligible_queries": sum(grade["rag"]["context_relevance"]["rate"] is not None for grade in grades),
            "generation_statuses": dict(Counter(grade["generation_status"] for grade in grades)),
            "qwen_purposes": dict(Counter(call["purpose"] for row in arm_runs for call in row["qwen_calls"])),
            "explanation_statuses": dict(Counter(x["status"] for grade in grades for x in grade["explanation_statuses"])),
            "edge_pass": sum(grade["pass"] for grade in edge_grades), "edge_queries": len(edge_grades),
        }
    phase4d.write_json(OUT / "core_provisional_assessments.json", core)
    phase4d.write_json(OUT / "edge_provisional_assessments.json", edge)
    phase4d.write_json(OUT / "latency_summary.json", {"service_only": times, "cold_load": read_json(OUT / "runtime_environment.json")["cold_load"]})
    phase4d.write_json(OUT / "deterministic_answer_relevance.json", deterministic_relevance(core))
    write_review(samples, core, edge)
    phase4d.write_json(OUT / "comparative_summary.json", {"method": rubric["assessment"], "configurations": summary})
    print("Wrote provisional assessments, service latency, and the manual review CSV.")


if __name__ == "__main__":
    run_assessment()
