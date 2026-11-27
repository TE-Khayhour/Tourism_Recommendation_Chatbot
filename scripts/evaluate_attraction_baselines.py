"""Run Phase 4B validation baselines or freeze unscored final-test rankings."""

import argparse
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from importlib import metadata
import json
import math
import os
from pathlib import Path
import platform
import re
from statistics import mean, median, quantiles
import sys
from time import perf_counter_ns

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from scripts.evaluate_workbook import words
from scripts.finalize_attraction_review import EVALUATION, digest, read_json, require_equal, verify_digests
from tourism_chatbot.catalogue import Catalogue, load_catalogue
from tourism_chatbot.chatbot.engine import TripRequest, interpret_request
from tourism_chatbot.chatbot.intent import QUIET, read_intent
from tourism_chatbot.recommendation.activities import ACTIVITY_QUERIES, activity_evidence, broad_activity_group, venue_group
from tourism_chatbot.recommendation.semantic import SemanticRanker, rank_highlights, requested_attraction_kind
from tourism_chatbot.recommendation.trip import (
    ARCHITECTURE, BUILT_SITE, FAMILY, HARDSHIP_SITE, HISTORICAL_HARDSHIP, HISTORICAL_INTEREST,
    _attraction_category_matches, _diverse_order, _history_evidence, _nearby,
)
from tourism_chatbot.settings import EMBEDDING_FILES, EMBEDDING_MODEL, EMBEDDING_REVISION, MODEL_CACHE

VERSION = "phase4b-baseline-v1"
ARMS = ("A", "B", "D")
K = 3
METRICS = ("precision_at_3", "recall_at_3", "ndcg_at_3", "hit_rate_at_3")
WARMUP = 1
REPEATS = 10
CPU_THREADS = 4
VALIDATION_LABELS = "reviewed_validation_labels.json"
TEST_LABELS = "sealed/reviewed_test_labels.json"
OUTPUTS = {
    "validation": "baseline_validation_results.json",
    "freeze-test": "sealed/final_test_baseline_rankings.json",
}
DIVERSIFIED_ACTIVITIES = {
    "evening activities", "recreation", "indoor activities", "shopping", "photography", "landscape photography",
}


def coverage(judged, total):
    return {"judged": judged, "total": total, "fraction": judged / total if total else None}


def dcg(grades):
    return sum((2 ** grade - 1) / math.log2(rank + 1) for rank, grade in enumerate(grades, start=1))


def score_query(candidate_ids, ranked_ids, judgments):
    """Score returned IDs under the approved partial-judgment policy."""
    candidates = set(candidate_ids)
    if len(candidates) != len(candidate_ids) or len(set(ranked_ids)) != len(ranked_ids):
        raise ValueError("Candidate and ranked IDs must each be unique.")
    if not set(ranked_ids) <= candidates or not judgments.keys() <= candidates:
        raise ValueError("Unexpected ranked ID or judgment outside the eligible pool.")
    if any(value is not None and (type(value) is not int or value not in (0, 1, 2))
           for value in judgments.values()):
        raise ValueError("Grades must be 0, 1, 2 or null.")

    verified = [value for value in judgments.values() if value is not None]
    relevant = sum(value >= 1 for value in verified)
    unjudged = len(candidates) - len(verified)
    top = [judgments.get(key) for key in ranked_ids[:K]]
    judged_top = [value for value in top if value is not None]
    hits = sum(value >= 1 for value in judged_top)
    metrics = dict.fromkeys(METRICS)
    reasons = {}
    if len(top) == len(judged_top):
        metrics["precision_at_3"] = hits / K
        metrics["hit_rate_at_3"] = int(hits > 0)
    else:
        reasons.update(dict.fromkeys(("precision_at_3", "hit_rate_at_3"), "unjudged_top_three"))
    if unjudged:
        reasons.update(dict.fromkeys(("recall_at_3", "ndcg_at_3"), "incomplete_candidate_judgments"))
    elif not relevant:
        reasons.update(dict.fromkeys(("recall_at_3", "ndcg_at_3"), "zero_relevant_candidates"))
    else:
        metrics["recall_at_3"] = hits / relevant
        metrics["ndcg_at_3"] = dcg(top) / dcg(sorted(verified, reverse=True)[:K])

    bounds = [min(K, count) / K for count in (relevant, relevant + unjudged)]
    return {
        "metrics": metrics, "unavailable_reasons": reasons,
        "candidate_judgment_coverage": coverage(len(verified), len(candidates)),
        "top3_judgment_coverage": coverage(len(judged_top), len(top)),
        "top3_verified_relevant_hits": hits,
        "relevant_candidate_count": {
            "exact": None if unjudged else relevant, "lower": relevant, "upper": relevant + unjudged,
        },
        "maximum_precision_at_3": {
            "exact": bounds[0] if bounds[0] == bounds[1] else None, "lower": bounds[0], "upper": bounds[1],
        },
    }


def paired_metrics(rows):
    summary = {}
    for metric in METRICS:
        comparable = [row for row in rows if all(row["arms"][arm]["metrics"][metric] is not None for arm in ARMS)]
        summary[metric] = {
            "evaluable_query_count": len(comparable), "query_ids": [row["query_id"] for row in comparable],
            "mean_by_arm": {arm: mean(row["arms"][arm]["metrics"][metric] for row in comparable)
                            if comparable else None for arm in ARMS},
        }
    return summary


def check_ranking(candidates, ranked):
    ids = [row["attraction_id"] for row in ranked]
    if len(ids) != len(candidates) or set(ids) != set(candidates):
        raise ValueError("An arm must rank every eligible attraction ID exactly once.")


def candidate_places(query, places, expected_ids):
    ids = query["candidate_attraction_ids"]
    require_equal(ids, expected_ids, f"{query['query_id']} frozen eligible attraction IDs")
    require_equal(query["mandatory_constraints"]["destination"], query["destination"],
                  f"{query['query_id']} hard destination constraint")
    return [places[key] for key in ids]


@dataclass(frozen=True)
class HybridQuery:
    search: str
    shaped: str
    kind: str
    activity: str
    history: bool
    architecture: bool
    hardship: bool
    family: bool
    mode: str


def prepare_hybrid(query, destinations):
    """Freeze the production parser's Qwen-free attraction interest and query shaping."""
    message = query["query_text"]
    request = TripRequest(destination=query["destination"], sections=("attractions",))
    warning = interpret_request(request, message, destinations, generate=None)
    attraction_search = request.searches.get("attractions")
    if warning or attraction_search is None:
        search = read_intent(message).positive.strip()
        mode = "positive_text_fallback"
    else:
        search = attraction_search.query
        mode = "production_attraction_search"

    kind = request.kind or requested_attraction_kind(search)
    activity = request.activity or ("quiet setting" if re.search(rf"\b(?:{QUIET})\b", search, re.I) else "")
    topic = re.search(r"\babout\s+(.+)", search, re.I) if kind else None
    shaped = re.sub(r"(?:\s+(?:in|please|instead))+$", "", topic[1], flags=re.I) if topic else search
    history = bool(HISTORICAL_INTEREST.search(search))
    hardship = bool(HISTORICAL_HARDSHIP.search(search))
    architecture = bool(ARCHITECTURE.search(search)
                        and not re.search(r"\b(?:museums?|exhibits?|exhibitions?|collections?)\b", search, re.I)
                        and kind != "museum")
    if hardship:
        shaped = f"History of atrocity, conflict, repression and memorials. {shaped}"
    if architecture:
        shaped = f"{shaped}. Historic buildings, monuments and architectural features."
    if context := ACTIVITY_QUERIES.get(activity):
        shaped = f"{context} {shaped}".strip()
    return HybridQuery(
        search, shaped or "must-see sightseeing landmarks and cultural attractions", kind, activity,
        history, architecture, hardship, bool(FAMILY.search(search) or request.children), mode,
    )


def adapted_hybrid(ordered, policy, local_places):
    """Prioritize the production evidence partition while keeping the shared pool intact."""
    supported, other = [], []
    for place in ordered:
        matches = (_attraction_category_matches(place, policy.search, policy.kind)
                   and (not policy.history or policy.kind or policy.activity or _history_evidence(place))
                   and (not policy.activity or activity_evidence(place, policy.activity)))
        (supported if matches else other).append(place)

    rules = []
    if not (policy.search or policy.kind or policy.activity):
        supported = rank_highlights(supported)
        rules.append("broad_highlights")
    elif policy.hardship:
        supported.sort(key=lambda place: not HARDSHIP_SITE.search(f"{place.name} {place.sub_category}"))
        rules.append("hardship_evidence")
    elif policy.architecture:
        supported.sort(key=lambda place: not BUILT_SITE.search(place.sub_category))
        rules.append("architecture_evidence")
    elif policy.history:
        supported.sort(key=lambda place: not _history_evidence(place))
        rules.append("history_evidence")
    before_nearby = supported[:]
    _nearby(supported, local_places, policy.search)
    if supported != before_nearby:
        rules.append("named_anchor_distance")
    if policy.family and policy.activity in {"evening activities", "recreation", "indoor activities"}:
        supported.sort(key=lambda place: not FAMILY.search(place.search_text))
        rules.append("family_evidence")
    if policy.activity in DIVERSIFIED_ACTIVITIES and len(supported) > K:
        if policy.activity.endswith("photography"):
            group = lambda place: place.sub_category
        elif policy.activity in {"evening activities", "recreation"}:
            group = broad_activity_group
        else:
            group = venue_group
        supported = _diverse_order(supported, group)
        rules.append("diversity")
    return supported, other, rules


def cosine_rank(ranker, candidates, text):
    vector = ranker.model.encode(text, normalize_embeddings=True, show_progress_bar=False)
    embeddings = ranker.embeddings[[ranker.positions[place] for place in candidates]]
    scores = {place: float(score) for place, score in zip(candidates, embeddings @ vector)}
    return sorted(candidates, key=lambda place: (-scores[place], place.name.casefold(), place.attraction_id)), scores


def timed_rank(rank):
    for _ in range(WARMUP):
        rank()
    samples = []
    for _ in range(REPEATS):
        start = perf_counter_ns()
        result = rank()
        samples.append((perf_counter_ns() - start) / 1_000_000)
    return result, samples


def latency_summary(samples):
    return {"samples": len(samples), "median_ms": median(samples),
            "p95_ms": quantiles(samples, n=100, method="inclusive")[94]}


def rank_query(query, candidates, local_places, destinations, ranker):
    raw = query["query_text"]
    policy = prepare_hybrid(query, destinations)

    def keyword():
        tokens = words(raw)
        scores = {place: len(tokens & words(place.search_text)) for place in candidates}
        ordered = sorted(candidates, key=lambda place: (-scores[place], place.attraction_id))
        return [{"attraction_id": place.attraction_id, "keyword_overlap": scores[place]} for place in ordered], {}

    def semantic():
        ordered, scores = cosine_rank(ranker, candidates, raw)
        return [{"attraction_id": place.attraction_id, "cosine_similarity": scores[place]} for place in ordered], {}

    def hybrid():
        ordered, scores = cosine_rank(ranker, candidates, policy.shaped)
        supported, other, rules = adapted_hybrid(ordered, policy, local_places)
        rows = [{"attraction_id": place.attraction_id, "cosine_similarity": scores[place],
                 "evidence_partition": partition}
                for partition, group in (("supported", supported), ("remaining", other)) for place in group]
        return rows, {"rules": rules, "interpretation": vars(policy), "supported_count": len(supported)}

    results = {}
    for arm, runner in zip(ARMS, (keyword, semantic, hybrid)):
        (ranked, trace), samples = timed_rank(runner)
        check_ranking(query["candidate_attraction_ids"], ranked)
        results[arm] = {
            "ranked": ranked, "trace": trace, "warm_latency_ms": samples, "latency_summary": latency_summary(samples),
        }
    return results


def load_validation_labels(directory, manifest, queries):
    filename = VALIDATION_LABELS
    expected = manifest["completed_review"]["annotation_exports_sha256"][filename]
    verify_digests(directory, {filename: expected})
    annotation = read_json(directory / filename)
    require_equal(annotation["split"], "validation", "Annotation split")
    require_equal(annotation["source_workbook_check"]["checked_sha256"], manifest["workbook"]["sha256"],
                  "Workbook SHA-256 verified by validation annotation import")
    require_equal(annotation["provenance"]["sha256"], manifest["completed_review"]["review_workbook_sha256"],
                  "Completed review workbook SHA-256 cited by validation annotations")
    labels = {query["query_id"]: {} for query in queries}
    for row in annotation["judgments"]:
        query_labels = labels[row["query_id"]]
        key = row["attraction_id"]
        if key in query_labels:
            raise ValueError(f"Duplicate validation judgment for {row['query_id']}/{key}.")
        query_labels[key] = row["grade"]
    for query in queries:
        require_equal(set(labels[query["query_id"]]), set(query["candidate_attraction_ids"]),
                      f"{query['query_id']} labeled candidate IDs")
    return labels, expected


def score_validation(query, arms, labels):
    for arm in arms.values():
        ranked_ids = [row["attraction_id"] for row in arm["ranked"]]
        arm.update(score_query(query["candidate_attraction_ids"], ranked_ids, labels))
        for row in arm["ranked"]:
            row["grade"] = labels[row["attraction_id"]]


def snapshot_hashes():
    cache = Path(os.environ.get("EXPLORE_CAMBODIA_MODEL_CACHE") or MODEL_CACHE).expanduser()
    path = cache / f"{EMBEDDING_MODEL.rsplit('/', 1)[-1]}-{EMBEDDING_REVISION[:8]}"
    if any(not (path / name).is_file() for name in EMBEDDING_FILES):
        raise ValueError(f"The complete offline MiniLM snapshot is required at {path}.")
    return {name: digest(path / name) for name in EMBEDDING_FILES}


def run(mode, directory, workbook):
    manifest_file = directory / "dataset_manifest.json"
    manifest_hash = digest(manifest_file)
    manifest = read_json(manifest_file)
    workbook_hash = digest(workbook)
    require_equal(workbook_hash, manifest["workbook"]["sha256"], "Frozen tourism workbook SHA-256")
    if not (manifest["workbook"]["frozen"] and manifest["preparation_review"]["formal_baseline_evaluation_authorized"]):
        raise ValueError("The manifest must record a frozen workbook and authorization to run the baseline.")
    require_equal(manifest["models"]["embedding"], {"id": EMBEDDING_MODEL, "revision": EMBEDDING_REVISION},
                  "Original encoder pin")
    output = directory / OUTPUTS[mode]
    if output.exists():
        raise FileExistsError(f"Preserving existing baseline output {output}.")
    split = "validation" if mode == "validation" else "test"
    query_file = f"{split}_queries.json"
    query_hash = manifest["generated_json_sha256"][query_file]
    verify_digests(directory, {query_file: query_hash})
    queries = read_json(directory / query_file)
    require_equal({query["split"] for query in queries}, {split}, "Ranking query split")
    labels = None
    if mode == "validation":
        labels, annotation_hash = load_validation_labels(directory, manifest, queries)
    else:
        # Cite the frozen annotation checksum without opening or deserializing the test labels.
        annotation_hash = manifest["completed_review"]["annotation_exports_sha256"][TEST_LABELS]

    import torch

    started = datetime.now(timezone.utc).isoformat()
    torch.set_num_threads(CPU_THREADS)
    snapshot = snapshot_hashes()
    start = perf_counter_ns()
    catalogue = load_catalogue(workbook)
    load_ms = (perf_counter_ns() - start) / 1_000_000
    places = {place.attraction_id: place for place in catalogue.attractions}
    local = {name: [place for place in places.values() if place.destination == name] for name in catalogue.destinations}
    pools = {}
    for query in queries:
        local_ids = sorted(place.attraction_id for place in local[query["destination"]])
        if query["query_id"] == "TE09":
            require_equal(query["mandatory_constraints"]["location"], "Offshore island within the destination",
                          "TE09 offshore-island constraint")
            local_ids = sorted(set(local_ids) & {f"ATT-03-{i:04d}" for i in range(12, 19)})
            require_equal(len(local_ids), 7, "TE09 eligible island count")
        pools[query["query_id"]] = candidate_places(query, places, local_ids)
    start = perf_counter_ns()
    ranker = SemanticRanker(Catalogue(catalogue.attractions, [], []))
    index_ms = (perf_counter_ns() - start) / 1_000_000
    records = []
    for query in queries:
        query_id = query["query_id"]
        arms = rank_query(query, pools[query_id], local[query["destination"]], catalogue.destinations, ranker)
        if labels is not None:
            score_validation(query, arms, labels[query_id])
        records.append({"query_id": query_id, "query_text": query["query_text"], "destination": query["destination"],
                        "candidate_attraction_ids": query["candidate_attraction_ids"], "arms": arms})

    result = {
        "evaluator": {"version": VERSION, "sha256": digest(Path(__file__)),
                      "implementation_inputs": {name: digest(ROOT / name) for name in (
                          "scripts/evaluate_workbook.py", "src/tourism_chatbot/catalogue.py",
                          "src/tourism_chatbot/chatbot/engine.py", "src/tourism_chatbot/chatbot/intent.py",
                          "src/tourism_chatbot/recommendation/activities.py", "src/tourism_chatbot/recommendation/semantic.py",
                          "src/tourism_chatbot/recommendation/trip.py",
                      )}},
        "created_at_utc": started, "split": split,
        "purpose": "validation_model_selection_reference" if labels is not None else "sealed_final_test_unscored",
        "provenance": {"source_workbook_sha256": workbook_hash, "dataset_manifest_sha256": manifest_hash,
                       "query_sha256": query_hash, "reviewed_annotation_sha256": annotation_hash,
                       "annotation_opened": labels is not None},
        "configuration": {
            "arms": {"A": "keyword distinct token overlap", "B": "raw normalized cosine",
                     "D": "adapted hybrid with shaped-query cosine and evidence-priority partition"},
            "k": K, "arm_order": list(ARMS), "dtype": str(ranker.embeddings.dtype),
            "generation_used": False, "itinerary_used": False,
            "catalogue_size": len(places), "device": "cpu", "embedding_normalized": True,
            "encoder": {"id": EMBEDDING_MODEL, "revision": EMBEDDING_REVISION, "local_snapshot_sha256": snapshot},
            "generation_model_preserved": manifest["models"]["generation"],
            "latency": {"warmup_runs_per_query_arm": WARMUP, "timed_runs_per_query_arm": REPEATS,
                        "scope": "query encoding or tokenization, scoring, ordering and ranked record construction",
                        "excluded": "setup, hybrid parse, eligibility setup, metric scoring and output writing",
                        "p95": "inclusive linear quantile"},
        },
        "environment": {"os": platform.platform(), "architecture": platform.machine(),
                        "processor": platform.processor(), "logical_cpu_count": os.cpu_count(),
                        "python": platform.python_version(), "torch_cpu_threads": torch.get_num_threads(),
                        "torch_cuda_build": torch.version.cuda,
                        "packages": {name: metadata.version(name) for name in (
                            "torch", "sentence-transformers", "transformers", "numpy", "openpyxl",
                        )}},
        "setup_ms": {"workbook_load": load_ms, "encoder_load_and_index": index_ms},
        "latency_by_arm": {arm: latency_summary([value for row in records
                                                 for value in row["arms"][arm]["warm_latency_ms"]]) for arm in ARMS},
        "queries": records,
    }
    if labels is not None:
        result["paired_metrics"] = paired_metrics(records)
        result["evaluable_queries_by_arm"] = {
            arm: dict(Counter(metric for row in records for metric in METRICS
                              if row["arms"][arm]["metrics"][metric] is not None))
            for arm in ARMS
        }
    require_equal(digest(workbook), workbook_hash, "Frozen workbook SHA-256 after ranking")
    require_equal(digest(manifest_file), manifest_hash, "Dataset manifest SHA-256 after ranking")
    require_equal(snapshot_hashes(), snapshot, "Pinned encoder files after ranking")
    payload = (json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8")
    output.parent.mkdir(exist_ok=True)
    with output.open("xb") as destination:
        destination.write(payload)
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=tuple(OUTPUTS))
    parser.add_argument("--workbook", type=Path, help="Override the frozen source path recorded in the manifest.")
    parser.add_argument("--evaluation-dir", type=Path, default=EVALUATION)
    args = parser.parse_args()
    try:
        source = args.workbook or ROOT / read_json(args.evaluation_dir / "dataset_manifest.json")["workbook"]["path"]
        output = run(args.mode, args.evaluation_dir, source)
        print(f"Wrote {output.name} · SHA-256 {digest(output)}")
    except (OSError, ValueError, KeyError) as error:
        parser.exit(1, f"Baseline evaluation stopped: {error}\n")


if __name__ == "__main__":
    main()
