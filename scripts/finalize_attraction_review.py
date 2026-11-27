"""Validate and export Phase 4A review annotations without editing either workbook."""

import argparse
from collections import Counter
from hashlib import file_digest
import json
from pathlib import Path
import sys

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from tourism_chatbot.catalogue import load_catalogue

EVALUATION = ROOT / "data" / "evaluation"
SHEETS = ("Review guide", "Test queries", "Test judgments", "Validation queries",
          "Validation judgments", "Draft labels", "Training examples", "Edge cases")
EXPECTED_GRADES = {
    "validation": {2: 10, 1: 5, 0: 127, None: 4},
    "test": {2: 14, 1: 2, 0: 115, None: 4},
}
METHODOLOGY = (
    "Team-supplied completed review workbook. Judgment sheets contain a single recorded grade and note "
    "per query–attraction pair. Training and edge-case tabs record an approval and note per example. "
    "Reviewer identity, who or what drafted the entries, independent human review, blinding, "
    "and adjudication are unconfirmed."
)


def digest(path):
    with path.open("rb") as source:
        return file_digest(source, "sha256").hexdigest()


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def require_equal(actual, expected, description):
    if actual != expected:
        raise ValueError(f"{description} differs from the preparation record.")


def verify_digests(directory, hashes):
    for name, expected in hashes.items():
        require_equal(digest(directory / name), expected, f"SHA-256 for {name}")


def worksheet_rows(workbook, name, headers):
    values = workbook[name].values
    require_equal(next(values), headers, f"{name} header")
    return values


def grade_value(value):
    if value is None or (isinstance(value, str) and value.strip() == "Blank"):
        return None
    if type(value) is int and value in (0, 1, 2):
        return value
    raise ValueError(f"Unexpected relevance grade: {value!r}.")


def review_note(value, context):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Reviewer note is missing at {context}.")
    return value


def source_rows(path, stats):
    catalogue = load_catalogue(path)
    require_equal(list(catalogue.destinations), stats["destinations"], "Destination coverage")
    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        require_equal(set(workbook.sheetnames), set(stats["data_sheets"]) | set(stats["other_sheets"]),
                      "Source worksheet names")
        for name, inventory in stats["data_sheets"].items():
            values = workbook[name].values
            headers = next(values)
            require_equal(list(headers), inventory["columns"], f"{name} source schema")
            province_column = headers.index("province")
            counts = Counter(row[province_column] for row in values if any(cell is not None for cell in row))
            require_equal(dict(counts), inventory["by_destination"], f"{name} records by destination")
        anchors = {
            row[0].value: row[0].row
            for row in workbook["Attractions"].iter_rows(min_row=2, max_col=1) if row[0].value is not None
        }
    finally:
        workbook.close()
    return catalogue, anchors


def validate_query_sheet(workbook, title, queries):
    rows = worksheet_rows(workbook, f"{title} queries", (
        "Query ID", "Destination", "English request", "Interests", "Mandatory constraints", "Judgment focus",
        "Candidates", "Candidate attraction IDs",
    ))
    expected = [
        (query["query_id"], query["destination"], query["query_text"], " · ".join(query["requested_interests"]),
         " · ".join(query["mandatory_constraints"].values()), query["judgment_focus"],
         len(query["candidate_attraction_ids"]), ", ".join(query["candidate_attraction_ids"]))
        for query in queries
    ]
    require_equal(list(rows), expected, f"{title} query and eligible-ID cells")


def validate_judgments(workbook, split, queries, proposals, places, anchors, catalogue_ids):
    sheet = f"{split.title()} judgments"
    rows = worksheet_rows(workbook, sheet, (
        "Query ID", "Attraction ID", "Attraction", "Workbook description", "Grade", "Reviewer notes", "Category",
        "Subcategory", "Source row", "Workbook verification", "Date checked", "Source URL",
    ))
    expected = {}
    for query in queries:
        query_id = query["query_id"]
        ids = query["candidate_attraction_ids"]
        frozen_pool = sorted(catalogue_ids[query["destination"]])
        if query_id == "TE09":
            frozen_pool = [f"ATT-03-{i:04d}" for i in range(12, 19)]
            if not set(frozen_pool) <= catalogue_ids[query["destination"]]:
                raise ValueError("TE09 island records are missing from the source destination.")
        require_equal(ids, frozen_pool, f"{query_id} source candidate pool")
        candidates = proposals[query_id]["candidates"]
        require_equal([candidate["attraction_id"] for candidate in candidates], ids, f"{query_id} draft candidate pool")
        for candidate in candidates:
            attraction_id = candidate["attraction_id"]
            place = places[attraction_id]
            require_equal(
                (candidate["name"], candidate["description"], candidate["category"], candidate["sub_category"],
                 candidate["workbook_row"], candidate["workbook_verification_status"],
                 candidate["workbook_date_checked"], candidate["source_url"]),
                (place.name, place.description, place.category, place.sub_category, anchors[attraction_id],
                 place.verification_status, place.date_checked, place.source_url),
                f"{query_id}/{attraction_id} draft evidence and workbook cells",
            )
            expected[query_id, attraction_id] = (
                place.name, place.description, place.category, place.sub_category, anchors[attraction_id],
                place.verification_status, place.date_checked, place.source_url,
            )

    notes = []
    for number, row in enumerate(rows, start=2):
        query_id, attraction_id, name, description, grade, note, *evidence = row
        key = query_id, attraction_id
        if key not in expected:
            raise ValueError(f"Unexpected or repeated candidate in {sheet} row {number}.")
        require_equal((name, description, *evidence), expected.pop(key), f"{sheet} {query_id}/{attraction_id} cells")
        notes.append({
            "query_id": query_id, "attraction_id": attraction_id, "grade": grade_value(grade),
            "reviewer_note": review_note(note, f"{sheet} F{number}"), "review_row": number,
        })
    if expected:
        raise ValueError(f"{sheet} omits {len(expected)} candidate rows.")
    grades = Counter(row["grade"] for row in notes)
    require_equal(grades, EXPECTED_GRADES[split], f"{split} grade counts")
    unjudged_queries = {row["query_id"] for row in notes if row["grade"] is None}
    stats = {
        "queries": len(queries), "candidate_rows": len(notes), "rows_with_notes": len(notes),
        "grades": {str(grade): grades[grade] for grade in (2, 1, 0)},
        "unjudged": grades[None], "judged": len(notes) - grades[None],
        "judgment_coverage": (len(notes) - grades[None]) / len(notes),
        "fully_judged_queries": len(queries) - len(unjudged_queries),
    }
    return notes, stats


def validate_drafts(workbook, proposals, places, anchors):
    rows = worksheet_rows(workbook, "Draft labels", (
        "Split", "Query ID", "Attraction ID", "Attraction", "Draft grade", "Status", "Workbook excerpt",
        "Draft rationale", "Source row",
    ))
    expected = []
    for query in proposals.values():
        for candidate in query["candidates"]:
            evidence = candidate["evidence"]
            if evidence:
                key = candidate["attraction_id"]
                if (evidence["field"] != "description" or evidence["row"] != anchors[key]
                        or evidence["excerpt"] not in places[key].description):
                    raise ValueError(f"Draft excerpt fails source validation for {query['query_id']}/{key}.")
                expected.append((
                    query["split"], query["query_id"], key, candidate["name"], candidate["proposed_grade"],
                    candidate["proposal_status"], evidence["excerpt"], candidate["rationale"], anchors[key],
                ))
    require_equal(list(rows), expected, "Draft label and evidence cells")


def approval_rows(rows, expected, id_column):
    if len(rows) != len(expected):
        raise ValueError(f"Review row count does not match the prepared {id_column} count.")
    approvals = []
    for number, (row, (item, original)) in enumerate(zip(rows, expected), start=2):
        require_equal(row[:-2], original, f"{item[id_column]} review source cells")
        status, note = row[-2:]
        require_equal(status, "Approved", f"{item[id_column]} review status")
        approvals.append({**item, "review": {
            "status": "approved", "reviewer_note": review_note(note, item[id_column]), "review_row": number,
        }})
    return approvals


def validate_training(workbook, training, places, anchors):
    rows = worksheet_rows(workbook, "Training examples", (
        "Example ID", "Destination", "English request", "Positive ID", "Positive evidence", "Why it fits",
        "Negative ID", "Negative evidence", "Why it does not fit", "Review_Status", "Reviewer_notes",
    ))
    expected = []
    for item in training:
        for role in ("positive", "negative"):
            key = item[f"{role}_id"]
            place, evidence = places[key], item[f"{role}_evidence"]
            require_equal(place.search_text, item[role], f"{item['example_id']} {role} search text")
            if (place.destination != item["destination"] or evidence["field"] != "description"
                    or evidence["row"] != anchors[key] or evidence["excerpt"] not in place.description):
                raise ValueError(f"Training excerpt fails source validation for {item['example_id']} {role}.")
        expected.append((item, (
            item["example_id"], item["destination"], item["query"], item["positive_id"],
            item["positive_evidence"]["excerpt"], item["positive_rationale"], item["negative_id"],
            item["negative_evidence"]["excerpt"], item["negative_rationale"],
        )))
    require_equal(len(expected), 53, "Prepared training triplet count")
    return approval_rows(list(rows), expected, "example_id")


def validate_edges(workbook, edges):
    rows = worksheet_rows(workbook, "Edge cases", (
        "Query ID", "Scenario", "English request", "Expected behavior", "Reference", "Review_Status", "Reviewer_Notes",
    ))
    expected = [(item, tuple(item[k] for k in ("query_id", "scenario", "query_text", "expected_behavior", "reference")))
                for item in edges]
    require_equal(len(expected), 6, "Prepared edge case count")
    return approval_rows(list(rows), expected, "query_id")


def compare_original_workbook(completed, original_path):
    if not original_path.is_file():
        return {"available": False, "cell_comparison_completed": False}
    original = load_workbook(original_path, read_only=True)
    try:
        require_equal(tuple(original.sheetnames), SHEETS, "Original workbook worksheet order")
        for name in SHEETS:
            original_rows = list(original[name].values)
            completed_rows = list(completed[name].values)
            if name.endswith("judgments"):
                for rows in (original_rows, completed_rows):
                    rows[1:] = [row[:4] + row[6:] for row in rows[1:]]
            if name in {"Training examples", "Edge cases"}:
                completed_rows = [row[:-2] for row in completed_rows]
            require_equal(completed_rows, original_rows, f"Immutable {name} cells in original review workbook")
        return {"available": True, "cell_comparison_completed": True,
                "filename": original_path.name, "sha256": digest(original_path)}
    finally:
        original.close()


def validate_review(directory, source_path, original_path=None):
    manifest = read_json(directory / "dataset_manifest.json")
    verify_digests(directory, manifest["generated_json_sha256"])
    current_hash = digest(source_path)
    completed_path = directory / "dataset_review_completed.xlsx"
    completed_hash = digest(completed_path)
    catalogue, anchors = source_rows(source_path, read_json(directory / "dataset_statistics.json")["workbook"])
    places = {place.attraction_id: place for place in catalogue.attractions}
    by_destination = {name: {p.attraction_id for p in places.values() if p.destination == name}
                      for name in catalogue.destinations}
    training = [json.loads(line) for line in (directory / "train_pairs.jsonl").read_text(encoding="utf-8").splitlines()]
    proposals = {q["query_id"]: q for q in read_json(directory / "proposed_relevance_labels.json")["queries"]}
    completed = load_workbook(completed_path, read_only=True)
    try:
        require_equal(tuple(completed.sheetnames), SHEETS, "Completed workbook worksheet order")
        info = {"approved_workbook_sha256": manifest["workbook"]["sha256"], "checked_workbook_sha256": current_hash,
                "checked_workbook_path": source_path.resolve().relative_to(ROOT).as_posix()
                if source_path.resolve().is_relative_to(ROOT) else source_path.resolve().as_posix(),
                "matches_approved_workbook": current_hash == manifest["workbook"]["sha256"],
                "review_workbook_sha256": completed_hash,
                "original_review_workbook": compare_original_workbook(
                    completed, original_path or directory / "dataset_review.xlsx"),
                "immutable_preparation_cells_match": True, "judgments": {}}
        training = validate_training(completed, training, places, anchors)
        edges = validate_edges(completed, read_json(directory / "edge_case_queries.json"))
        validate_drafts(completed, proposals, places, anchors)
        labels = {}
        for split in ("validation", "test"):
            queries = read_json(directory / f"{split}_queries.json")
            validate_query_sheet(completed, split.title(), queries)
            labels[split], info["judgments"][split] = validate_judgments(
                completed, split, queries, proposals, places, anchors, by_destination)
        info["approved_training_triplets"] = len(training)
        info["approved_edge_cases"] = len(edges)
    finally:
        completed.close()
    require_equal(digest(source_path), current_hash, "Source workbook SHA-256 after review validation")
    require_equal(digest(completed_path), completed_hash, "Completed review workbook SHA-256 after validation")
    return info, training, labels, edges


def export_review(directory, info, training, labels, edges, methodology):
    provenance = {
        "source": "dataset_review_completed.xlsx", "sha256": info["review_workbook_sha256"],
        "methodology": methodology,
    }
    exports = {
        "approved_train_triplets.jsonl": "".join(json.dumps({
            **item, "review": {**item["review"], "provenance": {**provenance, "sheet": "Training examples"}},
        }, ensure_ascii=False) + "\n" for item in training),
    }
    for split, items in labels.items():
        filename = "reviewed_validation_labels.json" if split == "validation" else "sealed/reviewed_test_labels.json"
        exports[filename] = json.dumps({
            "split": split, "provenance": {**provenance, "sheet": f"{split.title()} judgments"},
            "source_workbook_check": {
                "approved_sha256": info["approved_workbook_sha256"], "checked_sha256": info["checked_workbook_sha256"],
                "matches_approved_workbook": info["matches_approved_workbook"],
            },
            "judgments": items,
        }, ensure_ascii=False, indent=2) + "\n"
    exports["approved_edge_cases.json"] = json.dumps({
        "provenance": {**provenance, "sheet": "Edge cases"}, "cases": edges,
    }, ensure_ascii=False, indent=2) + "\n"
    paths = {name: directory / name for name in exports}
    for name, path in paths.items():
        if path.exists() and path.read_bytes() != exports[name].encode("utf-8"):
            raise ValueError(f"Preserving existing annotation export {path}. Use a separate output directory for updates.")
    for name, path in paths.items():
        if not path.exists():
            path.parent.mkdir(exist_ok=True)
            with path.open("xb") as output:
                output.write(exports[name].encode("utf-8"))
    return {name: digest(path) for name, path in paths.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workbook", type=Path, help="Override the frozen source path recorded in the manifest.")
    parser.add_argument("--evaluation-dir", type=Path, default=EVALUATION)
    parser.add_argument("--original-review-workbook", type=Path)
    parser.add_argument("--methodology-file", type=Path, help="Team-confirmed review methodology, if available.")
    parser.add_argument("--export", action="store_true", help="Write separate annotation exports without replacing files.")
    args = parser.parse_args()
    try:
        source = args.workbook or ROOT / read_json(args.evaluation_dir / "dataset_manifest.json")["workbook"]["path"]
        info, training, labels, edges = validate_review(args.evaluation_dir, source, args.original_review_workbook)
        if args.export:
            if not info["matches_approved_workbook"]:
                raise ValueError("Annotation export requires the approved frozen tourism workbook.")
            methodology = args.methodology_file.read_text(encoding="utf-8").strip() if args.methodology_file else METHODOLOGY
            if not methodology:
                raise ValueError("The review methodology file is empty.")
            info["annotation_exports_sha256"] = export_review(args.evaluation_dir, info, training, labels, edges, methodology)
            info["review_methodology"] = methodology
        print(json.dumps(info, ensure_ascii=False, indent=2))
    except (OSError, ValueError, KeyError) as error:
        parser.exit(1, f"Review validation failed: {error}\n")


if __name__ == "__main__":
    main()
