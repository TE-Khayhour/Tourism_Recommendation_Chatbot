"""Verify and freeze the Phase 5D.2 exports without training or test scoring."""

from collections import Counter
from hashlib import file_digest
from importlib.util import module_from_spec, spec_from_file_location
from math import ceil
from pathlib import Path
import json
import re

from openpyxl import load_workbook


PHASE = Path(__file__).resolve().parents[1]
EVAL = PHASE.parent
ROOT = EVAL.parents[1]
DEST = PHASE / "finalized"
DRAFT = PHASE / "phase5d1_manual_review_draft.xlsx"
REVIEW = PHASE / "phase5d1_manual_review_draft_completed.xlsx"
SHEETS = {
    "Training triplets": (345, 10, {"Approve"}),
    "Validation queries": (20, 5, {"Approve"}),
    "Test queries": (20, 5, {"Approve"}),
    "Validation judgments": (292, 7, {"Approve", "Unjudged"}),
    "Test judgments": (292, 7, {"Approve", "Unjudged"}),
    "Overlap review": (39, 7, {"Distinct"}),
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def read_lines(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def write(path, obj):
    with path.open("x", encoding="utf-8", newline="\n") as destination:
        json.dump(obj, destination, ensure_ascii=False, indent=2)
        destination.write("\n")


def write_lines(path, rows):
    with path.open("x", encoding="utf-8", newline="\n") as destination:
        for row in rows:
            destination.write(json.dumps(row, ensure_ascii=False) + "\n")


def digest(path):
    with path.open("rb") as source:
        return file_digest(source, "sha256").hexdigest()


def verify_files(directory, digests):
    for name, expected in digests.items():
        require(digest(directory / name) == expected, f"Checksum mismatch for {name}")


def normalized(text):
    return " ".join(re.findall(r"\w+", text.casefold()))


def verified_review():
    original = load_workbook(DRAFT, read_only=True, data_only=False)
    reviewed = load_workbook(REVIEW, read_only=True, data_only=False)
    require(original.sheetnames == reviewed.sheetnames, "Workbook sheet names or order changed.")
    result = {}
    compared = 0
    for name in original.sheetnames:
        before, after = list(original[name].values), list(reviewed[name].values)
        require(len(before) == len(after), f"Row count changed in {name}")
        if name not in SHEETS:
            require(before == after, f"Read-only contents changed in {name}")
            compared += sum(len(row) for row in before)
            continue
        count, boundary, admissible = SHEETS[name]
        require(len(before) == count + 3 and before[:3] == after[:3], f"Header or counts changed in {name}")
        compared += sum(len(row) for row in before[:3])
        for number, (a, b) in enumerate(zip(before[3:], after[3:], strict=True), 4):
            require(len(a) == len(b) and a[:boundary] == b[:boundary],
                    f"Non-review field changed in {name} row {number}")
            require(all(item is None for item in a[boundary:]), f"Draft reviewer fields populated in {name} row {number}")
            require(b[boundary] in admissible, f"Unresolved or invalid decision in {name} row {number}: {b[boundary]}")
            require(isinstance(b[-1], str) and b[-1].strip() and not b[-1].startswith("="),
                    f"Missing or invalid note in {name} row {number}")
            compared += boundary
        result[name] = after[3:]
    original.close()
    reviewed.close()
    return result, compared


def metadata(sheet, number, row):
    fields = {"status": row[-2].lower(), "reviewer_note": row[-1], "review_row": number}
    fields["provenance"] = {"source": REVIEW.name, "sha256": REVIEW_HASH, "sheet": sheet,
                            "methodology": "Project-supplied completed manual-review workbook."}
    return fields


def training_exports(review, places):
    draft = read_lines(PHASE / "training_triplets_draft.jsonl")
    inherited = read_lines(EVAL / "approved_train_triplets.jsonl")
    shipped = dict((row["example_id"], row) for row in inherited)
    exports = []
    for index, (row, workbook_row) in enumerate(zip(draft, review["Training triplets"], strict=True), 4):
        key = row["example_id"]
        require(workbook_row[0] == key and workbook_row[3] == row["query"], f"Training alignment error for {key}")
        note = normalized(workbook_row[-1])
        require(all(normalized(row[f"{role}_source"]["name"]) in note for role in ("positive", "negative")),
                f"Both candidate names must align with the review note for {key}")
        pos, neg = places[row["positive_id"]], places[row["negative_id"]]
        require(pos != neg and pos.destination == neg.destination == row["destination"], f"Wrong destination for {key}")
        require(pos.search_text == row["positive"] and neg.search_text == row["negative"], f"Catalogue text drift for {key}")
        review_info = metadata("Training triplets", index, workbook_row)
        review_info["status"] = "approved"
        if key in shipped:
            prior = shipped[key]
            require(all(row[field] == prior[field] for field in (
                "example_id", "query_id", "query_family", "split", "query", "destination",
                "positive_id", "positive", "negative_id", "negative",
            )), f"Inherited row changed for {key}")
            body = {field: val for field, val in prior.items() if field != "review"}
            review_info["prior_approval"] = prior["review"]
        else:
            body = {field: row[field] for field in (
                "example_id", "query_id", "query_family", "split", "query", "destination",
                "positive_id", "positive", "negative_id", "negative",
            )}
            excerpt = row["positive_excerpt"]
            field = "description" if excerpt.casefold() in pos.description.casefold() else "ticket_conditions"
            require(excerpt.casefold() in getattr(pos, field).casefold(), f"Positive excerpt drift for {key}")
            body.update(
                provenance="synthetic_workbook_derived",
                interests=[pos.category, pos.sub_category],
                positive_evidence={"sheet": "Attractions", "row": row["positive_source"]["row"],
                                   "field": field, "excerpt": excerpt},
                positive_rationale=f"The source documents “{excerpt}”.",
                negative_evidence={"sheet": "Attractions", "row": row["negative_source"]["row"],
                                   "field": "description", "excerpt": neg.description},
                negative_rationale=row["negative_reason"],
                negative_scope="same_destination", query_style=row["query_style"],
            )
        exports.append({**body, "review": review_info})
    require([row["example_id"] for row in exports[:53]] == [row["example_id"] for row in inherited],
            "The inherited set or order changed.")
    return exports


def judgment_metadata(split, review, places):
    title = split.title()
    paths = (f"{split}_queries_draft.json", f"{split}_judgments_draft.json")
    queries, labels = (read(PHASE / name) for name in paths)
    exported_queries = []
    exported_labels = []
    for index, (draft, row) in enumerate(zip(queries, review[title + " queries"], strict=True), 4):
        key = draft["query_id"]
        require((row[0], row[1], row[2]) == (key, draft["destination"], draft["query_text"]),
                f"Query alignment error for {key}")
        note = normalized(row[-1])
        # Two notes identify the query by its documented location and distinguishing request.
        location_notes = {"D1-V02": ("sunday", "riverfront", "chaktomuk"), "D1-T06": ("koh rong", "quiet", "3 hours")}
        place_anchors = location_notes.get(key)
        require(normalized(draft["destination"]) in note
                or (place_anchors is not None and all(anchor in note for anchor in place_anchors)),
                f"Query note does not match the destination or location cues for {key}")
        pool = [place.attraction_id for place in places.values() if place.destination == draft["destination"]]
        require(pool == draft["candidate_attraction_ids"], f"Candidate pool drift for {key}")
        body = {name: value for name, value in draft.items() if name != "manual_review"}
        body["review"] = metadata(title + " queries", index, row)
        body["review"]["status"] = "approved"
        exported_queries.append(body)
    for index, (draft, row) in enumerate(zip(labels, review[title + " judgments"], strict=True), 4):
        key = (draft["query_id"], draft["attraction_id"])
        grade = row[8]
        note = row[9]
        require(tuple(row[:2]) == key and places[key[1]].name == row[2], f"Judgment alignment error for {key}")
        if row[7] == "Unjudged":
            require(grade is None and "unjudged" in note.casefold(), f"Invalid unjudged grade or note for {key}")
        else:
            require(type(grade) is int and grade in (0, 1, 2), f"Invalid reviewed grade for {key}")
            require(re.findall(r"(?i)\bgrade\s*([012])\b", note) == [str(grade)], f"Note grade mismatch for {key}")
        require(grade == draft["draft_grade"], f"Reviewed grade differs from this frozen-draft expectation for {key}")
        source = draft["source"]
        fees = re.findall(r"(?i)international admission\s*\(?\$([\d.]+)", note)
        minute_values = re.findall(r"(?i)(?:estimate|estimated visit duration)\s*\(?\s*(\d+)\s*min", note)
        require(all(float(value) == source["listed_foreign_usd"] for value in fees)
                and all(int(value) == source["estimated_visit_minutes"] for value in minute_values),
                f"Note quotes a different candidate's cost or visit estimate for {key}")
        exported_labels.append({
            "query_id": key[0], "attraction_id": key[1], "grade": grade, "review_status": row[7].lower(),
            "reviewer_note": note, "review_row": index, "source": source,
        })
    pairs = [(row["query_id"], row["attraction_id"]) for row in exported_labels]
    expected = [(query["query_id"], attr) for query in exported_queries for attr in query["candidate_attraction_ids"]]
    require(pairs == expected, f"Candidate rows missing, duplicated or reordered for {split}")
    return exported_queries, exported_labels


def statistics(training, validation, heldout, places):
    train_summary = {
        "triplets": len(training), "distinct_queries": len({normalized(row["query"]) for row in training}),
        "inherited": sum("prior_approval" in row["review"] for row in training),
        "additional": sum("prior_approval" not in row["review"] for row in training),
        "positive_attractions": len({row["positive_id"] for row in training}),
        "negative_attractions": len({row["negative_id"] for row in training}),
        "destinations": len({row["destination"] for row in training}),
        "categories": len({places[row["positive_id"]].category for row in training}),
        "by_destination": Counter(row["destination"] for row in training),
        "by_positive_category": Counter(places[row["positive_id"]].category for row in training),
        "by_negative_category": Counter(places[row["negative_id"]].category for row in training),
    }
    for key, expected in {"triplets": 345, "distinct_queries": 332, "inherited": 53, "additional": 292,
                          "positive_attractions": 146, "negative_attractions": 102, "destinations": 10,
                          "categories": 8}.items():
        require(train_summary[key] == expected, f"Unexpected training {key}")
    result = {"catalogue_attractions": len(places), "training": train_summary}
    for split, (queries, labels) in (("validation", validation), ("test", heldout)):
        counts = Counter("unjudged" if row["grade"] is None else str(row["grade"]) for row in labels)
        incomplete = sorted({row["query_id"] for row in labels if row["grade"] is None})
        result[split] = {"queries": len(queries), "candidate_judgments": len(labels), "grades": dict(counts),
                         "fully_judged_queries": len(queries) - len(incomplete), "partially_judged_queries": incomplete,
                         "judgment_coverage": 1 - counts["unjudged"] / len(labels)}
    return result


def proposal(total, validation):
    phase4c = read(EVAL / "phase4c/training_config.json")
    keys = ("base_model", "base_revision", "device", "mixed_precision", "loss", "distance_metric",
            "margin", "optimizer", "learning_rate", "weight_decay", "betas", "eps", "fused",
            "foreach", "scheduler", "microbatch_size", "gradient_accumulation_steps", "max_epochs",
            "max_sequence_length", "seed", "deterministic_algorithms", "cublas_workspace_config", "input_order")
    output = {key: phase4c[key] for key in keys}
    batch, accumulation, epochs = (output[k] for k in ("microbatch_size", "gradient_accumulation_steps", "max_epochs"))
    microbatches, updates = ceil(total / batch), ceil(total / (batch * accumulation))
    return {
        "phase": "5D.3", "status": "proposed_not_run",
        **output,
        "initialization": "Fresh original pretrained MiniLM, with a new AdamW state after any smoke test.",
        "original_snapshot_sha256": read(EVAL / "phase4d/integrity_freeze_manifest.json")["original_encoder"]["local_snapshot_sha256"],
        "training_examples_per_epoch": total, "effective_triplets_per_full_update": batch * accumulation,
        "microbatches_per_epoch": microbatches, "optimizer_updates_per_epoch": updates,
        "microbatches_across_run": epochs * microbatches, "optimizer_updates_across_run": epochs * updates,
        "triplet_exposures_across_run": epochs * total,
        "last_update_microbatches": [1],
        "renormalize_microbatch_mean_by_example_count": True,
        "differences_from_phase4c": ["345 rather than 53 examples", "87 rather than 14 microbatches per epoch",
                                     "44 rather than 7 optimizer updates per epoch", "Hybrid-primary selection"],
        "paths_relative_to_phase5d2": {
            "approved_training": "train/approved_train_triplets.jsonl", "prepared_training": "train/train_pairs.jsonl",
            "validation_queries": "validation/validation_queries.json",
            "validation_labels": "validation/reviewed_validation_labels.json",
        },
        "implementation": {
            "source": "scripts/train_attraction_encoder.py", "source_sha256": digest(ROOT / "scripts/train_attraction_encoder.py"),
            "required_next_action": "Create a separate Phase 5D.3 data and validation adapter. Reuse the Phase 4C optimizer, "
                                    "weighted accumulation, loss diagnostics and save logic. The legacy entry point fixes "
                                    "Phase 4C manifests and the 53/40 count, so point the new entry point at these frozen inputs.",
            "checkpoint_output": "New Phase 5D.3 model directory. Refuse a nonempty or existing results/checkpoint directory.",
        },
        "validation": {
            "queries": validation["queries"], "fully_judged_pool_queries": validation["fully_judged_queries"],
            "pool": "Identical query-specific destination candidate IDs for all encoders and both ranking methods.",
            "rankings": ["Original raw", "Original adapted hybrid", "Raw for every new epoch",
                         "Adapted hybrid for every new epoch"],
            "hybrid": "Pin one production-derived offline adapter before training. Use the same query shaping, catalogue "
                      "eligibility and evidence reranking for original and tuned encoders. Preserve all eligible IDs.",
            "metrics": ["Precision@3", "Recall@3", "NDCG@3", "Hit Rate@3", "Judgment coverage", "Warm retrieval latency"],
            "missing_grades": "Null stays unjudged. Exclude a query from Precision and Hit Rate when a retrieved top-three "
                              "candidate is unjudged. Recall and NDCG require complete pool judgments and defined denominators.",
            "aggregation": "Use a common query intersection per metric across arms and epochs. Report the IDs and denominator.",
            "checkpoint_selection": ["Highest adapted-hybrid validation NDCG@3 among epochs 1–3",
                                     "Highest adapted-hybrid validation Recall@3", "Earlier epoch"],
            "raw_results_role": "Report raw metrics and the original-arm baselines. They are diagnostic for this selection.",
            "test_access": "Phase 5D.3 uses train and validation paths only. Keep test queries, labels, the completed review "
                           "workbook and cross-split review notes outside the training and optimization workflow. Freeze "
                           "the checkpoint, hybrid configuration and rankings before test scoring.",
        },
        "logging": ["Per-batch and per-epoch training loss", "Mean positive and negative cosine and their gap",
                    "Online and fixed-checkpoint FP32 margin satisfaction", "Wall-clock training and evaluation time",
                    "Peak GPU memory allocated and reserved", "Gradient finiteness and parameter fingerprints",
                    "Validation rankings, raw and hybrid metrics and candidate coverage", "Software and hardware versions"],
        "qwen_loaded": False,
    }


def main():
    require(not DEST.exists(), f"Freeze already exists: {DEST.name}")
    protected = read(PHASE / "protected_inputs_before.json")
    draft_manifest = read(PHASE / "integrity_manifest.json")
    verify_files(ROOT, protected)
    verify_files(PHASE, draft_manifest["phase5d_files_sha256"])
    review, compared = verified_review()

    spec = spec_from_file_location("prepare_phase5d1", PHASE / "review_tools/prepare.py")
    preparer = module_from_spec(spec)
    spec.loader.exec_module(preparer)
    catalogue = preparer.load_catalogue()
    places = {row.attraction_id: row for row in catalogue.attractions}
    require(len(places) == 146, "Frozen catalogue count changed.")
    train = training_exports(review, places)
    validation = judgment_metadata("validation", review, places)
    heldout = judgment_metadata("test", review, places)
    coverage = statistics(train, validation, heldout, places)
    sets = [{normalized(row["query"]) for row in train}]
    sets.extend({normalized(row["query_text"]) for row in queries} for queries, _ in (validation, heldout))
    require([len(group) for group in sets] == [332, 20, 20]
            and not (sets[0] & (sets[1] | sets[2]) or sets[1] & sets[2]), "Exact overlap across final query splits")
    rerun = preparer.screen(train, [*validation[0], *heldout[0]], catalogue.destinations)
    old_screen = read(PHASE / "overlap_screen.json")
    require(rerun == old_screen, "Repeat overlap screen differs from reviewed Phase 5D.1 pairs.")
    flagged = rerun["flagged_pairs"]
    require(all(pair["scan"] == "train_internal" and not pair["exact"] for pair in flagged),
            "Unresolved above-threshold cross-split or exact overlap.")
    overlap_review = []
    for index, (pair, row) in enumerate(zip(flagged + rerun["editorial_watch_list"], review["Overlap review"], strict=True), 4):
        require(tuple(pair[key] for key in ("scan", "left_id", "right_id", "left", "right")) == tuple(row[:5]),
                f"Overlap note alignment error at row {index}")
        require(row[-1].startswith("Distinct:") and "Left" in row[-1] and "Right" in row[-1],
                f"Overlap note does not explain the two records at row {index}")
        overlap_review.append({**pair, "reviewer_note": row[-1], "decision": "distinct", "review_row": index})

    verify_files(ROOT, protected)
    verify_files(PHASE, draft_manifest["phase5d_files_sha256"])
    require(digest(REVIEW) == REVIEW_HASH, "Completed workbook changed during finalization.")
    for subdir in ("train", "validation", "heldout"):
        (DEST / subdir).mkdir(parents=True, exist_ok=False)
    write_lines(DEST / "train/approved_train_triplets.jsonl", train)
    write_lines(DEST / "train/train_pairs.jsonl", [{k: v for k, v in row.items() if k != "review"} for row in train])
    for split, folder, (queries, labels) in (
        ("validation", "validation", validation), ("test", "heldout", heldout),
    ):
        write(DEST / folder / f"{split}_queries.json", queries)
        write(DEST / folder / f"reviewed_{split}_labels.json", {
            "split": split, "provenance": {"source": REVIEW.name, "sha256": REVIEW_HASH,
                                           "sheet": split.title() + " judgments",
                                           "methodology": "Project-supplied completed manual-review workbook."},
            "judgments": labels,
        })
    write(DEST / "dataset_statistics.json", coverage)
    write(DEST / "overlap_screen_finalized.json", {**rerun, "review": overlap_review})
    write(DEST / "training_configuration_proposed.json", proposal(len(train), coverage["validation"]))
    report = (Path(__file__).with_name("finalization_report.md")).read_text(encoding="utf-8")
    (DEST / "finalization_report.md").write_text(report.replace("{{cells}}", f"{compared:,}"), encoding="utf-8")
    print(f"Froze {len(train)} triplets after comparing {compared} immutable workbook cells.")
    print(f"Verified {len(protected)} protected files before and after review validation.")
    return compared


if __name__ == "__main__":
    REVIEW_HASH = digest(REVIEW)
    checked_cells = main()
    files = {path.relative_to(DEST).as_posix(): digest(path) for path in sorted(DEST.rglob("*")) if path.is_file()}
    audit = {
        "phase": "5D.2", "status": "frozen_ready_for_training_adapter", "as_of_asia_bangkok": "2026-11-26",
        "frozen_workbook_sha256": digest(ROOT / "data/Cambodia_Tourism_Dataset_Updated_Final.xlsx"),
        "draft_review_workbook_sha256": digest(DRAFT), "completed_review_workbook_sha256": REVIEW_HASH,
        "phase5d1_integrity_manifest_sha256": digest(PHASE / "integrity_manifest.json"),
        "protected_files_verified": len(read(PHASE / "protected_inputs_before.json")),
        "non_review_cells_compared": checked_cells,
        "review_counts": {"training_approved": 345, "validation_queries_approved": 20, "test_queries_approved": 20,
                          "candidate_judgments_approved": 579, "candidate_judgments_unjudged": 5,
                          "overlap_distinct": 39},
        "reviewer_count": "unestablished", "reviewer_independence": "unestablished",
        "inter_reviewer_agreement": "unestablished", "heldout_scored": False, "training_run": False,
        "finalized_files_sha256": files, "freeze_tool_sha256": digest(Path(__file__)),
    }
    write(DEST / "integrity_manifest.json", audit)
