"""Rebuild Phase 4A JSON from editorial annotations and the frozen workbook."""

import ast
from collections import Counter
from difflib import SequenceMatcher
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
import re
import sys

from openpyxl import load_workbook

HERE = Path(__file__).resolve().parent
OUTPUT = HERE.parent
ROOT = OUTPUT.parents[1]
sys.path.insert(0, str(ROOT / "src"))

from tourism_chatbot.catalogue import WORKBOOK, load_catalogue
from tourism_chatbot.settings import EMBEDDING_MODEL, EMBEDDING_REVISION, GENERATION_MODEL, GENERATION_REVISION

WORKBOOK_HASH = "bff7949446f8b0d17fc9c36e0d080c7868302ea563b3c4f2423e73bd03382779"
HISTORICAL_HASH = "ba6ac8ca59608370cc907c077cb6e51e14c7db089312ca3a689fc06410d29641"
SEED = 20261125
BASELINE = "2a004ea"
SUPERVISION = "synthetic_workbook_derived"
GRADES = {"+": 2, "~": 1, "-": 0, "?": None}
# TE09 explicitly asks for island locations. The workbook descriptions/name
# place these records on offshore islands, regardless of primary category.
TE09_ISLAND_IDS = {f"ATT-03-{number:04d}" for number in range(12, 19)}


def checksum(path):
    return sha256(path.read_bytes()).hexdigest()


def write_json(name, contents):
    (OUTPUT / name).write_text(json.dumps(contents, ensure_ascii=False, indent=2) + "\n",
                               encoding="utf-8", newline="\n")


def read_cases(split, places, rows):
    cases = []
    for line in (HERE / f"{split}.txt").read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        first, *fields = (value.strip() for value in line.split("|"))
        if first not in GRADES:
            destination, family, interests, query, *focus = fields
            local = {key: place for key, place in places.items() if place.destination == destination}
            assert local, destination
            constraints = {"destination": destination}
            if first == "TE09":
                constraints["location"] = "Offshore island within the destination"
                assert TE09_ISLAND_IDS <= local.keys()
                local = {key: local[key] for key in TE09_ISLAND_IDS}
                for place in local.values():
                    assert re.search(r"Koh (?:Rong|Ta Kiev)|island", f"{place.name} {place.description}",
                                     re.IGNORECASE), place
            case = {
                "query_id": first, "split": split, "query_text": query,
                "destination": destination, "query_family": family,
                "requested_interests": [interest.strip() for interest in interests.split(",")],
                "mandatory_constraints": constraints, "candidate_attraction_ids": sorted(local),
                "judgment_focus": focus[0] if focus else None,
            }
            cases.append((case, {}))
            continue
        suffix, excerpt, rationale = fields
        matches = [place for key, place in places.items() if key.endswith(f"-{suffix}")
                   and place.destination == case["destination"]]
        place, = matches
        key = place.attraction_id
        draft = cases[-1][1]
        assert key in case["candidate_attraction_ids"] and key not in draft, (first, case["query_id"], key)
        match = re.search(re.escape(excerpt), place.description, re.IGNORECASE)
        assert match, (case["query_id"], key, excerpt, place.description)
        draft[key] = {
            "proposed_grade": GRADES[first],
            "evidence": {"sheet": "Attractions", "row": rows[key][0], "field": "description",
                         "excerpt": match[0]},
            "rationale": rationale,
        }
    return cases


def export_train(cases, places):
    examples = []
    for case, draft in cases:
        positive_ids = [key for key, item in draft.items() if item["proposed_grade"] == 2]
        negative_id, = [key for key, item in draft.items() if item["proposed_grade"] == 0]
        assert positive_ids and len(draft) == len(positive_ids) + 1, case["query_id"]
        for number, positive_id in enumerate(positive_ids, 1):
            examples.append({
                "example_id": f"{case['query_id']}-{number:02d}", "query_id": case["query_id"],
                "query_family": case["query_family"], "split": "train", "provenance": SUPERVISION,
                "destination": case["destination"], "interests": case["requested_interests"],
                "query": case["query_text"],
                "positive_id": positive_id, "positive": places[positive_id].search_text,
                "negative_id": negative_id, "negative": places[negative_id].search_text,
                "positive_evidence": draft[positive_id]["evidence"], "positive_rationale": draft[positive_id]["rationale"],
                "negative_evidence": draft[negative_id]["evidence"], "negative_rationale": draft[negative_id]["rationale"],
                "negative_scope": "same_destination",
            })
    (OUTPUT / "train_pairs.jsonl").write_text(
        "".join(json.dumps(item, ensure_ascii=False) + "\n" for item in examples),
        encoding="utf-8", newline="\n")
    return examples


def export_judgments(cases, places, rows):
    queries = []
    for case, draft in cases:
        assert any(item["proposed_grade"] == 2 for item in draft.values()), case["query_id"]
        candidates = []
        for key in case["candidate_attraction_ids"]:
            place = places[key]
            item = draft.get(key, {})
            candidates.append({
                "attraction_id": key, "name": place.name, "category": place.category,
                "sub_category": place.sub_category, "workbook_row": rows[key][0],
                "description": place.description, "source_url": place.source_url,
                "workbook_verification_status": place.verification_status,
                "workbook_date_checked": place.date_checked,
                "proposed_grade": item.get("proposed_grade"),
                "proposal_status": ("uncertain" if item["proposed_grade"] is None else "proposed")
                if item else "unjudged",
                "evidence": item.get("evidence"), "rationale": item.get("rationale"),
            })
        queries.append({
            "query_id": case["query_id"], "split": case["split"],
            "provenance": SUPERVISION, "status": "awaiting_human_review",
            "proposed_relevant_attraction_ids": [item["attraction_id"] for item in candidates
                                                if item["proposed_grade"] in (1, 2)],
            "uncertain_attraction_ids": [item["attraction_id"] for item in candidates
                                         if item["proposal_status"] == "uncertain"],
            "candidates": candidates,
        })
    return queries


def workbook_inventory(catalogue):
    workbook = load_workbook(WORKBOOK, read_only=True, data_only=True)
    inventory = {}
    rows = {}
    try:
        for sheet, records in (("Attractions", catalogue.attractions),
                               ("Accommodations", catalogue.accommodations),
                               ("Food_Places", catalogue.food)):
            values = workbook[sheet].values
            headers = next(values)
            populated = [(number, dict(zip(headers, cells))) for number, cells in enumerate(values, 2)
                         if any(value is not None for value in cells)]
            ids = [row[headers[0]] for _, row in populated]
            assert len(ids) == len(set(ids)) == len(records), sheet
            inventory[sheet] = {
                "records": len(records), "id_column": headers[0], "first_id": min(ids), "last_id": max(ids),
                "distinct_ids": len(set(ids)), "columns": headers,
                "by_destination": dict(sorted(Counter(record.destination for record in records).items())),
            }
            if sheet == "Attractions":
                rows = {row["attraction_id"]: (number, row) for number, row in populated}
        notes = [name for name in workbook.sheetnames if name not in inventory]
        return inventory, notes, rows
    finally:
        workbook.close()


def old_prompt_sources():
    prompts = {}
    paths = sorted((ROOT / "scripts" / "cases").glob("*.json"))
    paths += sorted((ROOT / "tests").glob("test_*.py"))
    paths += [ROOT / "app" / "chat_view.py", ROOT / "archive" / "guided_demo" / "guided_demo_ui.py"]
    paths += [ROOT / "README.md", ROOT / "archive" / "development_notes.md"]
    paths += sorted(WORKBOOK.parent.glob("*.json"))
    for path in paths:
        body = path.read_text(encoding="utf-8-sig")
        if path.suffix == ".py":
            texts = [node.value for node in ast.walk(ast.parse(body))
                     if isinstance(node, ast.Constant) and isinstance(node.value, str)]
        elif path.suffix == ".md":
            texts = re.findall(r'`([^`\n]+)`|"([^"\n]+)"|“([^”\n]+)”', body)
            texts = [next(value for value in group if value) for group in texts]
        else:
            raw = json.loads(body)
            if path.parent.name == "cases":
                texts = [turn for turns in raw.values() if isinstance(turns, list) for turn in turns]
            else:
                turns = raw.get("turns", []) if isinstance(raw, dict) else raw
                texts = [turn.get("message") or turn.get("query") or turn.get("prompt")
                         or turn.get("user") or turn.get("user_message")
                         for turn in turns if isinstance(turn, dict)] if isinstance(turns, list) else []
        for value in texts:
            if isinstance(value, str) and len(normalize(value).split()) >= 4:
                prompts.setdefault(normalize(value), (value, path.relative_to(ROOT).as_posix()))
    return prompts.values(), {path.relative_to(ROOT).as_posix(): checksum(path) for path in paths}


def normalize(text, destinations=()):
    text = " ".join(re.findall(r"[a-z0-9]+", text.casefold()))
    for destination in destinations:
        text = re.sub(rf"\b{normalize(destination)}\b", " ", text)
    return " ".join(text.split())


def prompt_overlap(cases, edges, destinations):
    prompts, sources = old_prompt_sources()
    new = [(case["query_id"], case["split"], case["query_text"]) for case, _ in cases]
    new += [(item["query_id"], "edge", item["query_text"]) for item in edges]
    family_owner = {}
    for case, _ in cases:
        assert family_owner.setdefault(case["query_family"], case["split"]) == case["split"], case
    assert len({item[0] for item in new}) == len(new)
    assert len({normalize(item[2]) for item in new}) == len(new), "Identical prepared queries"
    assert len({normalize(item[2], destinations) for item in new}) == len(new), (
        "Identical query wording after stripping destinations"
    )

    def compare(left, right):
        first, second = normalize(left, destinations), normalize(right, destinations)
        first_tokens, second_tokens = set(first.split()), set(second.split())
        word_overlap = len(first_tokens & second_tokens) / len(first_tokens | second_tokens)
        similarity = SequenceMatcher(None, first, second, autojunk=False).ratio()
        return word_overlap, similarity

    def candidate(left, right, **data):
        word, char = compare(left, right)
        return {"word_jaccard": round(word, 4), "character_ratio": round(char, 4),
                "flagged": word >= 0.52 or char >= 0.68, **data}

    def sort_scores(item):
        return max(item["word_jaccard"] / 0.52, item["character_ratio"] / 0.68)

    split_pairs = [candidate(left[2], right[2], first_query_id=left[0], second_query_id=right[0])
                   for left, right in combinations(new, 2) if left[1] != right[1]]
    old_normalized = {normalize(text) for text, _ in prompts}
    old_without_destination = {normalize(text, destinations) for text, _ in prompts}
    held_out = [item for item in new if item[1] in {"validation", "test", "edge"}]
    assert not any(normalize(item[2]) in old_normalized or normalize(item[2], destinations)
                   in old_without_destination for item in held_out), "Held-out exact prompt duplicate"
    historical = {}
    for key, _, query in held_out:
        scored = [candidate(query, text, source=source, historical_prompt=text) for text, source in prompts]
        historical[key] = sorted(scored, key=sort_scores, reverse=True)[:3]
    return {
        "normalization": "English letters/digits, lowercase, punctuation and canonical destination names stripped",
        "historical_prompt_count": len(prompts),
        "historical_source_count": len(sources),
        "cross_split_comparisons": len(split_pairs),
        "exact_prepared_duplicates": 0, "exact_held_out_historical_duplicates": 0, "query_families_shared": 0,
        "thresholds": {"word_jaccard": 0.52, "character_ratio": 0.68, "logic": "either"},
        "cross_split_flagged": [item for item in split_pairs if item["flagged"]],
        "cross_split_closest": sorted(split_pairs, key=sort_scores, reverse=True)[:12],
        "closest_historical_by_held_out_query": historical,
    }, sources


def main():
    assert checksum(WORKBOOK) == WORKBOOK_HASH, "Workbook bytes differ from the Phase 4A source."
    catalogue = load_catalogue()
    inventory, notes, rows = workbook_inventory(catalogue)
    places = {place.attraction_id: place for place in catalogue.attractions}
    assert not any("lantern whale observatory" in place.name.casefold() for place in places.values())
    assert "Stung Treng" not in catalogue.destinations
    angkor = places["ATT-02-0001"]
    assert angkor.admission_price_foreign_usd > 0 and "pass" in angkor.ticket_conditions.casefold()
    splits = {key: read_cases(key, places, rows) for key in ("train", "validation", "test")}
    for cases in splits.values():
        assert {case["destination"] for case, _ in cases} == set(catalogue.destinations)
    edges = json.loads((HERE / "edge_cases.json").read_text(encoding="utf-8"))
    leakage, historical_sources = prompt_overlap(sum(splits.values(), []), edges, catalogue.destinations)
    training = export_train(splits["train"], places)
    judgments = export_judgments(splits["validation"] + splits["test"], places, rows)
    for split in ("validation", "test"):
        write_json(f"{split}_queries.json", [case for case, _ in splits[split]])
    write_json("proposed_relevance_labels.json", {
        "status": "draft_pending_independent_review", "verified_label_count": 0,
        "scale": {"2": "Direct", "1": "Partial", "0": "Irrelevant", "null": "Unjudged"},
        "queries": judgments,
    })
    write_json("edge_case_queries.json", edges)
    attraction_fields = ("description", "category", "sub_category", "popularity_score", "rating", "review_count",
                         "source_url", "date_checked", "estimated_visit_minutes", "admission_price_local_usd",
                         "admission_price_foreign_usd")
    positive_ids = {item["positive_id"] for item in training}
    negative_ids = {item["negative_id"] for item in training}
    stats = {
        "workbook": {"data_sheets": inventory, "other_sheets": notes,
                     "destinations": list(catalogue.destinations),
                     "primary_categories": dict(sorted(Counter(place.category for place in places.values()).items())),
                     "sub_categories": dict(sorted(Counter(place.sub_category for place in places.values()).items())),
                     "present_attraction_fields": {field: sum(getattr(place, field) not in (None, "")
                                                              for place in places.values())
                                                   for field in attraction_fields},
                     "main_attraction_count": sum(place.is_main_attraction for place in places.values()),
                     "attraction_verification_statuses": dict(sorted(Counter(
                         place.verification_status for place in places.values()).items())),
                     "attraction_date_checked_values": sorted({place.date_checked for place in places.values()
                                                               if place.date_checked})},
        "train": {"queries": len(splits["train"]), "triplets": len(training), "positive_pairs": len(training),
                  "negative_pair_rows": len(training),
                  "distinct_query_negative_pairs": len({(item["query_id"], item["negative_id"]) for item in training}),
                  "same_destination_negative_rows": len(training),
                  "unique_positive_ids": len(positive_ids), "unique_negative_ids": len(negative_ids),
                  "unique_ids_any_role": len(positive_ids | negative_ids),
                  "by_destination": dict(sorted(Counter(item["destination"] for item in training).items())),
                  "query_counts_by_interest": dict(sorted(Counter(case["requested_interests"][0]
                                                                 for case, _ in splits["train"]).items())),
                  "positive_pairs_by_workbook_category": dict(sorted(Counter(
                      places[item["positive_id"]].category for item in training).items()))},
        "holdout": {}, "edge_cases": len(edges), "leakage_screen": leakage,
    }
    holdout_relevant_ids = {}
    for split in ("validation", "test"):
        group = [item for item in judgments if item["split"] == split]
        relevant = {key for item in group for key in item["proposed_relevant_attraction_ids"]}
        holdout_relevant_ids[split] = relevant
        candidates = [candidate for item in group for candidate in item["candidates"]]
        stats["holdout"][split] = {
            "queries": len(group), "candidate_pairs": len(candidates),
            "grades": {str(grade): sum(item["proposed_grade"] == grade for item in candidates)
                       for grade in (2, 1, 0)},
            "flagged_uncertain": sum(item["proposal_status"] == "uncertain" for item in candidates),
            "all_unjudged": sum(item["proposed_grade"] is None for item in candidates),
            "human_verified": 0,
            "relevant_ids_seen_as_training_positive": sorted(relevant & positive_ids),
            "relevant_ids_seen_as_training_negative": sorted(relevant & negative_ids),
        }
    stats["holdout"]["proposal_relevant_id_overlap"] = sorted(
        holdout_relevant_ids["validation"] & holdout_relevant_ids["test"])
    write_json("dataset_statistics.json", stats)

    generated_json = ("train_pairs.jsonl", "validation_queries.json", "test_queries.json",
                      "proposed_relevance_labels.json", "edge_case_queries.json", "dataset_statistics.json")
    write_json("dataset_manifest.json", {
        "version": "phase4a-review-v1", "date": "2026-11-25", "status": "pending_team_review",
        "baseline_commit": BASELINE, "language": "en",
        "provenance": "Agent-authored editorial cases from the team workbook. No participant data or ratings.",
        "workbook": {"path": WORKBOOK.relative_to(ROOT).as_posix(), "sha256": WORKBOOK_HASH,
                     "phases_1_to_3_recorded_sha256": HISTORICAL_HASH,
                     "historical_hash_match": False, "version_confirmation_required": True},
        "models": {"embedding": {"id": EMBEDDING_MODEL, "revision": EMBEDDING_REVISION},
                   "generation": {"id": GENERATION_MODEL, "revision": GENERATION_REVISION}},
        "split_policy": {"allocation": "Manually assigned by specific information need and destination coverage",
                         "query_families_exclusive": True, "catalogue_attraction_ids_may_overlap": True,
                         "retrieval_candidate_pool": "All attraction IDs in the requested destination, except TE09 restricts to seven workbook-evidenced island locations.",
                         "final_test_usage": "Review and lock labels separately. Exclude from training, setting choice and checkpoint selection."},
        "random_seed": SEED, "seed_usage": "Reserved for the later training run. This build uses no random sampling.",
        "generator_inputs_sha256": {path.relative_to(ROOT).as_posix(): checksum(path)
                                    for path in sorted(HERE.iterdir()) if path.suffix in {".txt", ".json", ".py", ".mjs"}},
        "historical_screen_inputs_sha256": historical_sources,
        "generated_json_sha256": {name: checksum(OUTPUT / name) for name in generated_json},
        "review_workbook": "dataset_review.xlsx",
    })


if __name__ == "__main__":
    main()
