"""Build pending-review Phase 5D.1 data. Run from any directory; no training."""

from collections import Counter, defaultdict
from difflib import SequenceMatcher
from hashlib import file_digest
from importlib.util import module_from_spec, spec_from_file_location
from itertools import combinations
import json
import os
from pathlib import Path
import re
import sys

TOOLS = Path(__file__).resolve().parent
OUT = TOOLS.parent
EVALUATION = OUT.parent
ROOT = EVALUATION.parents[1]
sys.path.insert(0, str(ROOT / "src"))

from openpyxl import load_workbook
from tourism_chatbot.catalogue import WORKBOOK, load_catalogue
from tourism_chatbot.settings import EMBEDDING_MODEL, EMBEDDING_REVISION, MODEL_CACHE


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(name, value):
    (OUT / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def digest(path):
    with path.open("rb") as source:
        return file_digest(source, "sha256").hexdigest()


def rows(path):
    return [line.split("|") for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.startswith("#")]


def normalize(text, names=()):
    text = " ".join(re.findall(r"\w+", text.casefold()))
    for name in names:
        text = re.sub(rf"\b{re.escape(normalize(name))}\b", " ", text)
    for boilerplate in ("where can i", "could you suggest", "can you suggest", "find me",
                        "in specifically", "i m in", "we re in", "i am in", "planning a stop in"):
        text = text.replace(boilerplate, " ")
    return " ".join(text.split())


def source(place, number):
    return {"sheet": "Attractions", "row": number, "description": place.description,
            "name": place.name, "category": place.category, "subcategory": place.sub_category,
            "listed_foreign_usd": place.admission_price_foreign_usd,
            "listed_local_usd": place.admission_price_local_usd, "ticket_conditions": place.ticket_conditions,
            "estimated_visit_minutes": place.estimated_visit_minutes, "area": place.area,
            "listed_hours": place.opening_hours, "listed_days": place.open_days,
            "source_url": place.source_url, "date_checked": place.date_checked}


def historical_prompts():
    spec = spec_from_file_location("previous_phase4a", EVALUATION / "preparation/build_dataset.py")
    old = module_from_spec(spec)
    spec.loader.exec_module(old)
    result = [(tag, text) for text, tag in old.old_prompt_sources()[0]]
    for name in ("validation_queries.json", "test_queries.json", "edge_case_queries.json"):
        group = "previous_final_test" if name == "test_queries.json" else name
        result.extend((group + "/" + row["query_id"], row["query_text"]) for row in read(EVALUATION / name))
    for row in read(EVALUATION / "phase4f/supplementary_cases_frozen.json")["cases"]:
        result.extend(("phase4f/" + row["query_id"], text) for text in row["turns"])
    return result


def train_rows(places, source_by_id):
    inherited = [json.loads(line) for line in (EVALUATION / "approved_train_triplets.jsonl").read_text(
        encoding="utf-8").splitlines()]
    combined = [
        {"example_id": row["example_id"], "query_id": row["query_id"], "query_family": row["query_family"],
         "split": "train", "query": row["query"], "destination": row["destination"],
         "positive_id": row["positive_id"], "positive": row["positive"], "negative_id": row["negative_id"],
         "negative": row["negative"], "positive_excerpt": row["positive_evidence"]["excerpt"],
         "negative_reason": row["negative_rationale"], "query_style": "inherited",
         "prior_approval": row["review"]["status"], "prior_source": "approved_train_triplets.jsonl",
         "phase5d_review": {"decision": None, "notes": None}}
        for row in inherited
    ]
    if len(combined) != 53:
        raise ValueError("The inherited training set must have 53 approved rows.")
    for index, (suffix, excerpt, foil, explicit, conversational) in enumerate(rows(TOOLS / "training_intents.txt")):
        positive = places[f"ATT-{suffix}"]
        negative = places[f"ATT-{suffix[:2]}-{foil}"]
        if excerpt.casefold() not in f"{positive.description} {positive.ticket_conditions}".casefold():
            raise ValueError(f"Unverified excerpt for {suffix}: {excerpt}")
        if positive.destination != negative.destination or positive == negative:
            raise ValueError(f"Invalid same-destination candidate pair for {suffix}")
        if excerpt.casefold() in f"{negative.description} {negative.ticket_conditions}".casefold():
            raise ValueError(f"Negative shares the anchor excerpt for {suffix}")
        family = f"D1-F{suffix}"
        forms = (
            ("explicit", f"In {positive.destination}, {explicit[0].lower()}{explicit[1:]}"),
            ("conversational", (
                f"I'm in {positive.destination}. {conversational}",
                f"Planning a stop in {positive.destination}. {conversational}",
                f"{conversational} This is for a trip to {positive.destination}.",
                f"We're visiting {positive.destination}. {conversational}",
            )[index % 4]),
        )
        for variant, (style, query) in enumerate(forms, start=1):
            combined.append({
                "example_id": f"D1-{suffix}-{variant}", "query_id": f"{family}-{variant}",
                "query_family": family, "split": "train", "query": query, "query_style": style,
                "destination": positive.destination, "positive_id": positive.attraction_id,
                "positive": positive.search_text, "negative_id": negative.attraction_id,
                "negative": negative.search_text, "positive_excerpt": excerpt,
                "negative_reason": f"Same destination. The positive documents “{excerpt}”. This alternative "
                                   f"describes {negative.sub_category.lower()} and lacks the requested distinguishing evidence.",
                "prior_approval": None, "prior_source": None, "phase5d_review": {"decision": None, "notes": None},
            })
    for row in combined:
        row["positive_source"] = source_by_id[row["positive_id"]]
        row["negative_source"] = source_by_id[row["negative_id"]]
        assert row["positive"] == places[row["positive_id"]].search_text
        assert row["negative"] == places[row["negative_id"]].search_text
    return combined


def holdout_rows(places, source_by_id):
    queries, judgments = [], []
    for key, province, prompt, visitor, fee, time, strong, partial, unknown, criterion in rows(
        TOOLS / "holdout_intents.txt"
    ):
        split = "validation" if key.startswith("V") else "test"
        pool = [place for place in places.values() if place.attraction_id.startswith(f"ATT-{province}-")]
        fee = float(fee) if fee else None
        time = int(time) if time else None
        visitor = {"F": "international", "L": "Cambodian"}.get(visitor)
        graded = {f"ATT-{province}-{i}": grade for value, grade in ((strong, 2), (partial, 1), (unknown, None))
                  for i in value.split(",") if i}
        if set(graded) - {place.attraction_id for place in pool}:
            raise ValueError(f"Unknown candidate in {key}")
        query = {"query_id": f"D1-{key}", "query_family": f"D1-held-{key}", "split": split,
                 "query_text": prompt, "destination": pool[0].destination, "criterion": criterion,
                 "constraints": {"visitor": visitor, "max_listed_admission_usd": fee, "max_estimated_visit_minutes": time},
                 "candidate_attraction_ids": [place.attraction_id for place in pool],
                 "manual_review": {"decision": None, "notes": None}}
        queries.append(query)
        for place in pool:
            assigned_grade = graded.get(place.attraction_id, 0)
            price = (place.admission_price_foreign_usd if visitor == "international" else place.admission_price_local_usd)
            exceeds_fee = fee is not None and price is not None and price > fee
            exceeds_time = time is not None and place.estimated_visit_minutes is not None and place.estimated_visit_minutes > time
            unknown_limit = (fee is not None and price is None) or (time is not None and place.estimated_visit_minutes is None)
            if assigned_grade == 2 and (exceeds_fee or exceeds_time or unknown_limit):
                raise ValueError(f"Direct match conflicts with limits for {key} / {place.attraction_id}")
            if exceeds_fee or exceeds_time:
                assigned_grade = 0
                reason = "Listed admission or estimated visit duration exceeds an explicit limit."
            elif (assigned_grade in (1, 2) and unknown_limit) or assigned_grade is None:
                assigned_grade = None
                reason = "Available catalogue evidence leaves this judgment unresolved. Review the source fields."
            elif assigned_grade == 2:
                reason = f"Directly matches the criterion using the quoted description or metadata. {criterion}"
            elif assigned_grade == 1:
                reason = f"Related option that satisfies only part of the stated interest. {criterion}"
            else:
                reason = "Catalogue description and metadata do not document the requested distinguishing match."
            judgments.append({"query_id": query["query_id"], "split": split, "attraction_id": place.attraction_id,
                              "draft_grade": assigned_grade, "draft_reason": reason,
                              "source": source_by_id[place.attraction_id],
                              "manual_review": {"status": None, "grade": None, "notes": None}})
    return queries, judgments


def screen(training, heldout, destinations):
    import torch
    from sentence_transformers import SentenceTransformer

    os.environ["HF_HUB_OFFLINE"] = "1"
    torch.set_num_threads(4)
    model_cache = Path(os.environ.get("EXPLORE_CAMBODIA_MODEL_CACHE") or MODEL_CACHE).expanduser()
    snapshot = model_cache / f"{EMBEDDING_MODEL.split('/')[-1]}-{EMBEDDING_REVISION[:8]}"
    pinned = read(EVALUATION / "phase4d/integrity_freeze_manifest.json")["original_encoder"]["local_snapshot_sha256"]
    assert all(digest(snapshot / name) == expected for name, expected in pinned.items())
    model = SentenceTransformer(str(snapshot), device="cpu", local_files_only=True)
    aliases = (*destinations, "Sihanoukville", "Sihanouk Ville")
    train = list({row["query_id"]: (row["query_id"], row["query"], row["destination"], row["query_family"])
                  for row in training}.values())
    validation = [(row["query_id"], row["query_text"], row["destination"], row["query_family"])
                  for row in heldout if row["split"] == "validation"]
    test = [(row["query_id"], row["query_text"], row["destination"], row["query_family"])
            for row in heldout if row["split"] == "test"]
    historic = list(dict.fromkeys((source, text, "", "") for source, text in historical_prompts()))
    old_test = [entry for entry in historic if entry[0].startswith("previous_final_test/")]
    texts = list(dict.fromkeys(normalize(entry[1], aliases) for entry in train + validation + test + historic))
    matrix = model.encode(texts, normalize_embeddings=True, show_progress_bar=False, batch_size=32)
    vector = dict(zip(texts, matrix, strict=True))
    lexical = {text: set(text.split()) for text in texts}
    flags = []
    comparisons = {}
    for label, left, right in (
        ("validation_train", validation, train), ("test_train", test, train), ("test_validation", test, validation),
        ("validation_history", validation, historic), ("test_history", test, historic),
        ("train_previous_final_test", train, old_test), ("train_internal", train, train),
    ):
        pairs = 0
        same_family = 0
        closest = []
        for idx, a in enumerate(left):
            left_text = normalize(a[1], aliases)
            local_best = None
            for b in (right[idx + 1:] if left is right else right):
                pairs += 1
                if a[3] and a[3] == b[3]:
                    same_family += 1
                    continue
                right_text = normalize(b[1], aliases)
                exact = left_text == right_text
                cosine = float(vector[left_text] @ vector[right_text])
                jac = len(lexical[left_text] & lexical[right_text]) / max(1, len(lexical[left_text] | lexical[right_text]))
                ratio = SequenceMatcher(None, left_text, right_text, autojunk=False).ratio() if jac >= .32 else 0
                entry = {"scan": label, "left_id": a[0], "right_id": b[0], "left": a[1], "right": b[1],
                         "cosine": round(cosine, 4), "jaccard": round(jac, 4), "sequence": round(ratio, 4),
                         "exact": exact}
                if local_best is None or cosine > local_best["cosine"]:
                    local_best = entry
                if exact or cosine >= .76 or jac >= .55 or ratio >= .81:
                    flags.append(entry)
            if local_best:
                closest.append(local_best)
        comparisons[label] = {"pairs": pairs, "intentional_same_family_pairs_skipped": same_family,
                              "closest": sorted(closest, key=lambda row: row["cosine"], reverse=True)[:25]}
        print(label, pairs, flush=True)
    seen = {(row["scan"], row["left_id"], row["right_id"]) for row in flags}
    watch_list = [row for key, detail in comparisons.items() if key != "train_internal"
                  for row in detail["closest"][:5]
                  if (row["scan"], row["left_id"], row["right_id"]) not in seen]
    return {"model": f"{EMBEDDING_MODEL}@{EMBEDDING_REVISION}", "historical_prompt_rows": len(historic),
            "thresholds": {"cosine": .76, "token_jaccard": .55, "sequence": .81}, "comparisons": comparisons,
            "flagged_pairs": sorted(flags, key=lambda row: (row["scan"], -row["cosine"])),
            "editorial_watch_list": watch_list}


def main():
    manifest = read(EVALUATION / "dataset_manifest.json")
    if digest(WORKBOOK) != manifest["workbook"]["sha256"]:
        raise ValueError("The catalogue does not match the frozen workbook.")
    book = load_workbook(WORKBOOK, read_only=True)
    number = {row[0]: index for index, row in enumerate(book["Attractions"].values, 1)}
    book.close()
    catalogue = load_catalogue()
    places = {place.attraction_id: place for place in catalogue.attractions}
    source_by_id = {key: source(place, number[key]) for key, place in places.items()}
    training = train_rows(places, source_by_id)
    queries, judgments = holdout_rows(places, source_by_id)
    assert len({row["example_id"] for row in training}) == len(training)
    assert len({row["query_id"] for row in queries}) == 40
    assert {row["positive_id"] for row in training} == set(places)
    assert all({row["destination"] for row in queries if row["split"] == split} == set(catalogue.destinations)
               for split in ("validation", "test"))
    summary = {
        "training_triplets": len(training), "inherited": 53,
        "training_queries": len({row["query_id"] for row in training}),
        "training_families": len({row["query_family"] for row in training}),
        "positive_ids": len({row["positive_id"] for row in training}),
        "negative_ids": len({row["negative_id"] for row in training}),
        "positive_counts": Counter(row["positive_id"] for row in training),
        "negative_counts": Counter(row["negative_id"] for row in training),
        "by_query_style": Counter(row["query_style"] for row in training),
        "by_destination": Counter(row["destination"] for row in training),
        "by_positive_category": Counter(places[row["positive_id"]].category for row in training),
        "by_negative_category": Counter(places[row["negative_id"]].category for row in training),
    }
    out_data = {"workbook_sha256": manifest["workbook"]["sha256"], "status": "draft_pending_manual_review", **summary}
    for split in ("validation", "test"):
        split_queries = [row for row in queries if row["split"] == split]
        split_labels = [row for row in judgments if row["split"] == split]
        write(f"{split}_queries_draft.json", split_queries)
        write(f"{split}_judgments_draft.json", split_labels)
        out_data[split] = {"queries": len(split_queries), "candidate_judgments": len(split_labels),
                           "draft_grades": dict(Counter(str(row["draft_grade"]) for row in split_labels))}
    write("dataset_summary.json", out_data)
    with (OUT / "training_triplets_draft.jsonl").open("w", encoding="utf-8", newline="\n") as output:
        for row in training:
            output.write(json.dumps(row, ensure_ascii=False) + "\n")
    write("overlap_screen.json", screen(training, queries, catalogue.destinations))


if __name__ == "__main__":
    main()
