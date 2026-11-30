"""Configure, freeze ranks, then score the locked Phase 5D held-out experiment."""

import argparse
from copy import deepcopy
import csv
from datetime import datetime, timezone
from hashlib import file_digest
import math
import os
from pathlib import Path
import platform
from statistics import mean
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[4]
PHASE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(PHASE / "training_tools")]
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

import train_expanded as validated
from scripts import evaluate_attraction_baselines as baseline
from scripts.evaluate_final_attractions import compare_rank_records, load_test_judgments, write_json
from scripts.evaluate_fine_tuned_attractions import CheckpointIndex
from tourism_chatbot.catalogue import load_catalogue

OUT = PHASE / "heldout_evaluation"
CONFIG = "experimental_configuration.json"
RANKINGS = "heldout_rankings_frozen.json"
LOCK = "rankings_lock.json"
FINAL = "heldout_evaluation.json"
METHODS = {
    "A": ("Keyword baseline", None, "keyword"),
    "B": ("Original pretrained raw SBERT", "original", "raw"),
    "C": ("Phase 4C epoch 03 raw SBERT", "phase4c", "raw"),
    "D": ("Original pretrained hybrid SBERT", "original", "hybrid"),
    "E": ("Phase 4C epoch 03 hybrid SBERT", "phase4c", "hybrid"),
    "F": ("Expanded epoch 01 raw SBERT", "expanded", "raw"),
    "G": ("Expanded epoch 01 hybrid SBERT", "expanded", "hybrid"),
}
PAIRS = (("C", "B"), ("F", "B"), ("F", "C"), ("E", "D"), ("G", "D"), ("G", "E"))
TRAINING = PHASE / "training_run"
QUERIES = validated.FINALIZED / "heldout/test_queries.json"
LABELS = validated.FINALIZED / "heldout/reviewed_test_labels.json"


def now():
    return datetime.now(timezone.utc).isoformat()


def sha(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def checked_configuration():
    protected = validated.input_integrity()
    proposal, original, phase4c, reference = validated.model_and_config()
    training_manifest = baseline.read_json(TRAINING / "integrity_manifest.json")
    require(training_manifest["training_complete"] and not training_manifest["heldout_parsed"]
            and not training_manifest["heldout_scored"], "Phase 5D.3 did not report a sealed held-out split.")
    validated.verify(TRAINING, training_manifest["outputs_sha256"])
    validated.verify(PHASE / "training_tools", training_manifest["adapter_and_test_sha256"])
    selection_file = TRAINING / "checkpoint_selection.json"
    selection = baseline.read_json(selection_file)
    require(selection["validation_only"] and not selection["heldout_scored"]
            and selection["primary_hybrid_epoch"] == 1
            and selection["primary_raw_and_hybrid_arms"] == ["F1", "G1"],
            "The previously locked Phase 5D.3 selection differs from the requested checkpoint.")
    require(sha(TRAINING / "validation_comparison.json") == selection["validation_metrics_sha256"],
            "Historical validation metrics changed.")
    expanded = ROOT / selection["checkpoint"]
    validated.verify(expanded, selection["checkpoint_files_sha256"])
    require(len({original.resolve(), phase4c.resolve(), expanded.resolve()}) == 3, "Checkpoint paths collide.")
    runtime_config = baseline.read_json(TRAINING / "training_config.json")
    source_files = (
        "scripts/evaluate_attraction_baselines.py", "scripts/evaluate_final_attractions.py",
        "scripts/evaluate_fine_tuned_attractions.py", "scripts/evaluate_workbook.py",
        "src/tourism_chatbot/catalogue.py", "src/tourism_chatbot/chatbot/engine.py",
        "src/tourism_chatbot/chatbot/intent.py", "src/tourism_chatbot/recommendation/activities.py",
        "src/tourism_chatbot/recommendation/semantic.py", "src/tourism_chatbot/recommendation/trip.py",
    )
    sources = {name: sha(ROOT / name) for name in source_files}
    require(sources[source_files[0]] == runtime_config["ranking_source_sha256"],
            "Phase 5D.3 ranking implementation changed.")
    return {
        "version": "phase5d-final-seven-arm-v1",
        "status": "configuration_fixed_without_heldout_judgments",
        "heldout_labels_parsed": False, "protected_inputs": protected,
        "phase5d3_integrity_manifest_sha256": sha(TRAINING / "integrity_manifest.json"),
        "selected_checkpoint_manifest_sha256": sha(selection_file),
        "checkpoints": {
            name: {"path": str(path.relative_to(ROOT).as_posix()), "file_sha256": digests}
            for name, path, digests in (
                ("original", original, proposal["original_snapshot_sha256"]),
                ("phase4c", phase4c, reference["checkpoint_sha256"]),
                ("expanded", expanded, selection["checkpoint_files_sha256"]),
            )
        },
        "original_encoder_revision": proposal["base_revision"],
        "methods": {key: {"name": name, "checkpoint": checkpoint, "route": route}
                    for key, (name, checkpoint, route) in METHODS.items()},
        "ranking_sources_sha256": sources,
        "evaluator_sha256": sha(Path(__file__)),
        "heldout_query_sha256": sha(QUERIES), "heldout_labels_sha256": sha(LABELS),
        "calibration": {
            "corpus": "All 146 frozen workbook attractions using production search_text.",
            "eligibility": "Use each frozen destination pool in its existing order. No arm removes candidates.",
            "keyword": "Distinct overlapping tokens and attraction-ID tie-break.",
            "semantic": "CPU float32 normalized cosine, with name and ID tie-break.",
            "hybrid": "Existing Phase 5D.3 adapter: Qwen-free parser, shaped query, evidence partition and existing reranking.",
            "constraints": "Candidate membership is frozen by destination. Reviewed grades reflect the request constraints.",
            "qwen_loaded": False, "hybrid_optimization": False, "training": False,
            "k": baseline.K, "metrics": list(baseline.METRICS),
            "binary_relevance": [1, 2], "precision_denominator": 3,
            "ndcg_gain": "2^grade - 1",
            "missing_labels": "Keep null. Unjudged top three invalidates Precision and Hit Rate; incomplete pool or zero relevant invalidates Recall and NDCG.",
            "macro": "Common evaluable query intersection across all seven arms, per metric.",
            "paired_tie_tolerance": 1e-12,
            "latency": {"device": "cpu", "cpu_threads": baseline.CPU_THREADS,
                        "warmups": baseline.WARMUP, "samples_per_query": baseline.REPEATS,
                        "scope": "Tokenization or query encoding, scoring and ranking. Excludes index build and hybrid parsing."},
            "contrast_order": [list(pair) for pair in PAIRS],
        },
    }


def configure():
    require(not OUT.exists(), "Preserving existing experiment directory.")
    configuration = checked_configuration()
    OUT.mkdir()
    write_json(OUT / CONFIG, configuration)
    print("Verified and locked the seven configurations and metric rules. Held-out labels were not parsed.", flush=True)


def query_views():
    frozen = baseline.read_json(QUERIES)
    keys = ("query_id", "query_text", "destination", "candidate_attraction_ids")
    require(len(frozen) == len({query["query_id"] for query in frozen}) == 20, "Frozen test query count differs.")
    require(all(row["split"] == "test" for row in frozen), "Unexpected query split.")
    # Only this restricted projection reaches ranking. Review metadata stays outside the ranker.
    return [{key: row[key] for key in keys} for row in frozen]


def freeze():
    require(not (OUT / RANKINGS).exists() and not (OUT / LOCK).exists(), "Rankings already present.")
    config = baseline.read_json(OUT / CONFIG)
    require(config == checked_configuration(), "Inputs differ from the frozen configuration.")
    start = perf_counter()
    catalogue = load_catalogue()
    load_seconds = perf_counter() - start
    require(len(catalogue.attractions) == 146, "The full frozen catalogue is required.")
    local = {destination: [place for place in catalogue.attractions if place.destination == destination]
             for destination in catalogue.destinations}
    queries = query_views()
    for query in queries:
        require(query["candidate_attraction_ids"] == [place.attraction_id for place in local[query["destination"]]],
                "The frozen destination candidate sequence differs.")
    require(sum(len(query["candidate_attraction_ids"]) for query in queries) == 292, "Candidate row count differs.")
    validated.pilot.torch.set_num_threads(baseline.CPU_THREADS)
    records = [dict(query, arms={}) for query in queries]
    index_seconds = {}
    for model, mapping in (("original", {"A": "A", "B": "B", "D": "D"}),
                           ("phase4c", {"C": "B", "E": "D"}), ("expanded", {"F": "B", "G": "D"})):
        start = perf_counter()
        index = CheckpointIndex(ROOT / config["checkpoints"][model]["path"], catalogue.attractions)
        index_seconds[model] = perf_counter() - start
        require(str(index.embeddings.dtype) == "float32", "Expected float32 CPU retrieval.")
        for query, row in zip(queries, records, strict=True):
            pool = local[query["destination"]]
            ranks = baseline.rank_query(query, pool, pool, catalogue.destinations, index)
            row["arms"].update({arm: ranks[source_arm] for arm, source_arm in mapping.items()})
        print(f"Ranked all 20 queries for {model}.", flush=True)
    compare_rank_records(queries, records, METHODS)
    require(config == checked_configuration(), "Inputs changed during ranking.")
    write_json(OUT / RANKINGS, {
        "status": "frozen_unscored", "annotations_parsed": False, "created_at_utc": now(),
        "environment": {"platform": platform.platform(), "processor": platform.processor(),
                        "logical_cpus": os.cpu_count(), "python": platform.python_version(),
                        "torch": validated.pilot.torch.__version__, "cpu_threads": baseline.CPU_THREADS},
        "setup_seconds": {"catalogue": load_seconds, "index_by_checkpoint": index_seconds}, "queries": records,
    })
    write_json(OUT / LOCK, {
        "status": "rankings_locked_before_annotation_parse", "annotations_parsed": False,
        "frozen_at_utc": now(), "configuration_sha256": sha(OUT / CONFIG),
        "rankings_path": RANKINGS, "rankings_sha256": sha(OUT / RANKINGS),
    })
    print("All seven arms are frozen. The relevance judgments remain unopened.", flush=True)


def verify_lock(config, lock, current_config, path):
    require(lock["status"] == "rankings_locked_before_annotation_parse" and not lock["annotations_parsed"],
            "Valid pre-annotation ranking lock required.")
    require(config == current_config and sha(path / CONFIG) == lock["configuration_sha256"]
            and lock["rankings_path"] == RANKINGS and sha(path / RANKINGS) == lock["rankings_sha256"],
            "Locked configuration or rankings changed.")


def common_metrics(rows):
    output = {}
    for metric in baseline.METRICS:
        eligible = [row for row in rows if all(row["arms"][arm]["metrics"][metric] is not None for arm in METHODS)]
        output[metric] = {
            "query_ids": [row["query_id"] for row in eligible], "evaluable_query_count": len(eligible),
            "mean_by_arm": {arm: mean(row["arms"][arm]["metrics"][metric] for row in eligible) if eligible else None
                            for arm in METHODS},
        }
    return output


def paired(rows, macros):
    by_id = {row["query_id"]: row["arms"] for row in rows}
    output = {}
    for later, reference in PAIRS:
        metrics = {}
        for metric, macro in macros.items():
            changes = []
            for key in macro["query_ids"]:
                before = by_id[key][reference]["metrics"][metric]
                after = by_id[key][later]["metrics"][metric]
                delta = after - before
                outcome = "tie" if math.isclose(delta, 0, rel_tol=0, abs_tol=1e-12) else "win" if delta > 0 else "loss"
                changes.append({"query_id": key, "reference": before, "comparison": after, "delta": delta,
                                "relative_delta_percent": 100 * delta / before if before else None, "outcome": outcome})
            base = macro["mean_by_arm"][reference]
            delta = macro["mean_by_arm"][later] - base if changes else None
            metrics[metric] = {
                "reference_mean": base, "comparison_mean": macro["mean_by_arm"][later], "delta": delta,
                "absolute_delta": abs(delta) if delta is not None else None,
                "relative_delta_percent": 100 * delta / base if base else None,
                "wins": sum(item["outcome"] == "win" for item in changes),
                "ties": sum(item["outcome"] == "tie" for item in changes),
                "losses": sum(item["outcome"] == "loss" for item in changes),
                "paired_queries": changes,
            }
        output[f"{later}_vs_{reference}"] = metrics
    return output


def score():
    outputs = (FINAL, "macro_metrics.json", "paired_comparisons.json", "latency.json", "summary.csv")
    require(not any((OUT / name).exists() for name in outputs), "Preserving existing score outputs.")
    config, lock = (baseline.read_json(OUT / filename) for filename in (CONFIG, LOCK))
    verify_lock(config, lock, checked_configuration(), OUT)
    frozen = baseline.read_json(OUT / RANKINGS)
    require(frozen["status"] == "frozen_unscored" and not frozen["annotations_parsed"], "Expected unscored frozen ranks.")
    queries = query_views()
    compare_rank_records(queries, frozen["queries"], METHODS)
    opened_at = now()
    require(opened_at >= lock["frozen_at_utc"], "Clock precedes the ranking lock.")
    annotations = baseline.read_json(LABELS)
    require(annotations["provenance"]["sha256"] == baseline.read_json(
        validated.FINALIZED / "integrity_manifest.json")["completed_review_workbook_sha256"],
        "Held-out relevance annotations do not match the reviewed workbook.")
    grades = load_test_judgments(annotations, queries)
    require(sum(grade is None for row in grades.values() for grade in row.values()) == 3,
            "Frozen test grade null count differs.")
    records = deepcopy(frozen["queries"])
    for row in records:
        baseline.score_validation(row, row["arms"], grades[row["query_id"]])
    macro = common_metrics(records)
    comparisons = paired(records, macro)
    coverage = {arm: baseline.coverage(
        sum(row["arms"][arm]["top3_judgment_coverage"]["judged"] for row in records),
        sum(row["arms"][arm]["top3_judgment_coverage"]["total"] for row in records),
    ) for arm in METHODS}
    pool = baseline.coverage(sum(grade is not None for labels in grades.values() for grade in labels.values()),
                             sum(len(labels) for labels in grades.values()))
    availability = {arm: {metric: [row["query_id"] for row in records if row["arms"][arm]["metrics"][metric] is not None]
                          for metric in baseline.METRICS} for arm in METHODS}
    latency = {
        "timed_scope": config["calibration"]["latency"], "environment": frozen["environment"],
        "setup_seconds": frozen["setup_seconds"],
        "arms": {arm: baseline.latency_summary(
            [sample for row in records for sample in row["arms"][arm]["warm_latency_ms"]]
        ) for arm in METHODS},
    }
    verify_lock(config, lock, checked_configuration(), OUT)
    write_json(OUT / FINAL, {
        "status": "heldout_scored_from_locked_ranks", "annotations_parsed_at_utc": opened_at,
        "rankings_lock_sha256": sha(OUT / LOCK), "rankings_sha256": lock["rankings_sha256"],
        "methods": config["methods"], "query_results": records,
        "evaluable_queries_by_arm": availability, "candidate_judgment_coverage": pool,
        "top3_judgment_coverage_by_arm": coverage,
    })
    write_json(OUT / "macro_metrics.json", {
        "metrics": macro, "candidate_judgment_coverage": pool, "top3_judgment_coverage_by_arm": coverage,
    })
    write_json(OUT / "paired_comparisons.json", comparisons)
    write_json(OUT / "latency.json", latency)
    with (OUT / "summary.csv").open("x", encoding="utf-8", newline="") as target:
        csv_writer = csv.writer(target)
        csv_writer.writerow(["arm", "method", *baseline.METRICS, *("evaluable_" + key for key in baseline.METRICS),
                             "pool_judged", "pool_total", "top3_judged", "top3_total",
                             "samples", "median_ms", "p95_ms"])
        for arm, (name, _, _) in METHODS.items():
            time = latency["arms"][arm]
            csv_writer.writerow([arm, name, *(macro[metric]["mean_by_arm"][arm] for metric in baseline.METRICS),
                                 *(macro[metric]["evaluable_query_count"] for metric in baseline.METRICS),
                                 pool["judged"], pool["total"], coverage[arm]["judged"], coverage[arm]["total"],
                                 time["samples"], time["median_ms"], time["p95_ms"]])
    print("Scored all seven arms from the verified frozen rankings and shared held-out judgments.", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("configure", "freeze", "score"))
    {"configure": configure, "freeze": freeze, "score": score}[parser.parse_args().stage]()
