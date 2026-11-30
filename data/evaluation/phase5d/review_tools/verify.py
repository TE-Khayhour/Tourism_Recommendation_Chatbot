"""Check every exported draft row before handoff and verify protected file bytes."""

from collections import Counter
from hashlib import file_digest
import json
from pathlib import Path
import re
from zipfile import ZipFile

from openpyxl import load_workbook


OUT = Path(__file__).resolve().parents[1]
ROOT = OUT.parents[2]
EVALUATION = OUT.parent


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def jsonl(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def digest(path):
    with path.open("rb") as source:
        return file_digest(source, "sha256").hexdigest()


before = read(OUT / "protected_inputs_before.json")
changed = [name for name, expected in before.items() if not (ROOT / name).is_file() or digest(ROOT / name) != expected]
assert not changed, changed

training = jsonl(OUT / "training_triplets_draft.jsonl")
old = jsonl(EVALUATION / "approved_train_triplets.jsonl")
assert len(old) == 53 and len(training) == 345
for original, carried in zip(old, training[:53], strict=True):
    for key in ("example_id", "query_id", "query_family", "destination", "query",
                "positive_id", "positive", "negative_id", "negative"):
        assert original[key] == carried[key], (key, original["example_id"])
    assert original["review"]["status"] == carried["prior_approval"] == "approved"
assert all(row["prior_approval"] is None for row in training[53:])
assert all(row["phase5d_review"] == {"decision": None, "notes": None} for row in training)

def canonical(query):
    return " ".join(re.findall(r"\w+", query.casefold()))


unique_train_queries = {row["query_id"]: canonical(row["query"]) for row in training}
assert len(set(unique_train_queries.values())) == len(unique_train_queries) == 332
assert len({row["positive_id"] for row in training}) == 146
assert all(row["positive_id"] != row["negative_id"] and row["positive_id"][4:6] == row["negative_id"][4:6]
           for row in training)

workbook_path = OUT / "phase5d1_manual_review_draft.xlsx"
workbook = load_workbook(workbook_path, read_only=True, data_only=False)
assert len(workbook.sheetnames) == 8


def workbook_rows(name):
    return [tuple(row) for row in workbook[name].iter_rows(min_row=4, values_only=True)
            if any(value is not None for value in row)]


def listed(value):
    if value is None:
        return "unknown"
    return f"{value:g}"


def limits(source):
    return (f"Admission USD · local {listed(source['listed_local_usd'])} / international "
            f"{listed(source['listed_foreign_usd'])} · Estimate {listed(source['estimated_visit_minutes'])} min")


expected = [(row["example_id"], row["query_family"], row["destination"], row["query"],
             f"{row['positive_id']} · {row['positive_source']['name']}",
             f"Row {row['positive_source']['row']} · {row['positive_excerpt']}\n{row['positive_source']['description']}"
             f"\n{limits(row['positive_source'])}",
             f"{row['negative_id']} · {row['negative_source']['name']}",
             f"Row {row['negative_source']['row']} · {row['negative_source']['description']}"
             f"\n{limits(row['negative_source'])}",
             row["negative_reason"], "Phase 4A approved" if row["prior_approval"] else row["query_style"],
             None, None) for row in training]
assert workbook_rows("Training triplets") == expected
seen = set(unique_train_queries.values())
review_grades = {}
for split in ("validation", "test"):
    queries = read(OUT / f"{split}_queries_draft.json")
    labels = read(OUT / f"{split}_judgments_draft.json")
    by_id = {query["query_id"]: query for query in queries}
    assert len(by_id) == 20
    assert len(labels) == 292 and len({(row["query_id"], row["attraction_id"]) for row in labels}) == len(labels)
    for query in queries:
        text = canonical(query["query_text"])
        assert text not in seen
        seen.add(text)
        assert query["manual_review"] == {"decision": None, "notes": None}
        actual_pool = [row["attraction_id"] for row in labels if row["query_id"] == query["query_id"]]
        assert actual_pool == query["candidate_attraction_ids"]
        assert any(row["draft_grade"] == 2 for row in labels if row["query_id"] == query["query_id"])
    query_sheet = workbook_rows(f"{split.title()} queries")
    assert query_sheet == [(row["query_id"], row["destination"], row["query_text"], row["criterion"],
                            len(row["candidate_attraction_ids"]), None, None) for row in queries]
    grade_sheet = workbook_rows(f"{split.title()} judgments")
    assert len(grade_sheet) == len(labels)
    for row, label in zip(grade_sheet, labels, strict=True):
        source = label["source"]
        evidence = "\n".join(filter(None, (
            f"Row {source['row']} · {source['description']}",
            limits(source),
            f"Listed access · {source['listed_days'] or 'unknown'} · {source['listed_hours'] or 'unknown'}",
            source["ticket_conditions"],
        )))
        assert row == (label["query_id"], label["attraction_id"], source["name"], by_id[label["query_id"]]["query_text"],
                       evidence, label["draft_grade"], label["draft_reason"], None, None, None)
        assert label["manual_review"] == {"status": None, "grade": None, "notes": None}
    review_grades[split] = dict(Counter(str(row["draft_grade"]) for row in labels))
overlap = read(OUT / "overlap_screen.json")
assert len(workbook_rows("Overlap review")) == len(overlap["flagged_pairs"]) + len(overlap["editorial_watch_list"])
assert all(row[-2:] == (None, None) for row in workbook_rows("Overlap review"))
assert not any(row["exact"] for row in overlap["flagged_pairs"])
workbook.close()

with ZipFile(workbook_path) as archive:
    assert archive.testzip() is None
    for index in range(2, 8):
        sheet = archive.read(f"xl/worksheets/sheet{index}.xml").decode()
        assert "dataValidation" in sheet and 'ySplit="3"' in sheet

manifest = {
    "phase": "5D.1", "status": "draft_pending_manual_review", "new_rows_manually_approved": 0,
    "verified_on_asia_bangkok": "2026-11-26",
    "frozen_workbook_sha256": before["data/Cambodia_Tourism_Dataset_Updated_Final.xlsx"],
    "protected_files_verified": len(before), "protected_changes": changed,
    "inherited_approved_training_rows_verified": len(old),
    "workbook_sha256": digest(workbook_path),
    "evaluation_draft_grade_counts": review_grades,
    "phase5d_files_sha256": {
        path.relative_to(OUT).as_posix(): digest(path)
        for path in sorted(OUT.rglob("*"))
        if path.is_file() and path.suffix not in {".png", ".ndjson"}
        and path.name != "integrity_manifest.json"
    },
}
(OUT / "integrity_manifest.json").write_text(
    json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
)
print(f"Verified {len(before)} protected files and all training, query and judgment workbook rows.")
