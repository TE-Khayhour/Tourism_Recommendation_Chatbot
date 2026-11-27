"""Freeze and score the locked Phase 4D attraction-ranking comparison."""

import argparse
from copy import deepcopy
import csv
from datetime import datetime, timezone
from importlib import metadata
import json
import math
import os
from pathlib import Path
import platform
from statistics import mean
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts import evaluate_attraction_baselines as baseline
from scripts.evaluate_fine_tuned_attractions import CheckpointIndex
from tourism_chatbot.catalogue import load_catalogue
from tourism_chatbot.settings import GENERATION_FILES, GENERATION_MODEL, GENERATION_REVISION, MODEL_CACHE

DATA = baseline.EVALUATION
OUTPUT = DATA / "phase4d"
CHECKPOINT = ROOT / "artifacts/models/phase4c_minilm_pilot/epoch-03"
WEIGHTS_SHA256 = "632e46ecd827ae20d40be044301639dd95a98e943ab349daf162aa3a26eba958"
VERSION = "phase4d-final-attractions-v1"
FROZEN = "fine_tuned_rankings_frozen.json"
LOCK = "integrity_freeze_manifest.json"
FINAL = "final_test_evaluation.json"
METHODS = {
    "A": "Traditional keyword matching",
    "B": "Original MiniLM",
    "C": "Fine-tuned MiniLM epoch 3",
    "D": "Original MiniLM with adapted hybrid ranking",
    "E": "Fine-tuned MiniLM epoch 3 with adapted hybrid ranking",
}
PAIRS = (("C", "B"), ("E", "D"), ("D", "B"), ("E", "C"), ("C", "A"), ("E", "A"))


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def write_json(path, data):
    payload = (json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8")
    with path.open("xb") as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())


def verify_inputs():
    dataset = baseline.read_json(DATA / "dataset_manifest.json")
    run = baseline.read_json(DATA / "baseline_run_manifest.json")
    selected = baseline.read_json(DATA / "phase4c/selected_checkpoint_manifest.json")
    training = baseline.read_json(DATA / "phase4c/training_config.json")
    integrity = baseline.read_json(DATA / "phase4c/environment_and_integrity.json")
    workbook = ROOT / dataset["workbook"]["path"]
    frozen_path = run["final_test"]["rankings_path"]
    labels_path = run["final_test"]["reviewed_annotations_path"]
    baseline.require_equal(selected["status"], "validation_selected", "Checkpoint selection status")
    baseline.require_equal(selected["epoch"], 3, "Selected checkpoint epoch")
    baseline.require_equal(Path(selected["checkpoint"]).resolve(), CHECKPOINT.resolve(), "Selected checkpoint path")
    baseline.require_equal(selected["checkpoint_sha256"]["model.safetensors"], WEIGHTS_SHA256, "Approved weights pin")
    baseline.require_equal(integrity["before"], integrity["after"], "Phase 4C integrity")
    baseline.require_equal(dataset["workbook"]["sha256"], run["frozen_workbook_sha256"], "Frozen workbook pin")
    baseline.require_equal(dataset["models"]["embedding"], {"id": baseline.EMBEDDING_MODEL,
                           "revision": baseline.EMBEDDING_REVISION}, "Original encoder revision")
    baseline.require_equal(training["base_revision"], baseline.EMBEDDING_REVISION, "Training encoder revision")
    baseline.require_equal(dataset["completed_review"]["annotation_exports_sha256"][labels_path],
                           run["final_test"]["reviewed_annotations_sha256"], "Test annotations pin")
    expected = {
        **dataset["generated_json_sha256"],
        **dataset["completed_review"]["annotation_exports_sha256"],
        "dataset_manifest.json": integrity["before"]["input_sha256"]["dataset_manifest"],
        "baseline_run_manifest.json": selected["frozen_baseline_manifest_sha256"],
        run["dataset_manifest_at_run"]["path"]: run["dataset_manifest_at_run"]["sha256"],
        run["validation"]["results_path"]: run["validation"]["sha256"],
        "reviewed_validation_labels.json": run["validation"]["reviewed_annotations_sha256"],
        frozen_path: run["final_test"]["rankings_sha256"],
        "dataset_review.xlsx": dataset["completed_review"]["original_review_workbook"]["sha256"],
        "dataset_review_completed.xlsx": dataset["completed_review"]["review_workbook_sha256"],
    }
    # The label checksum is computed over opaque bytes. Only score() parses the JSON.
    baseline.verify_digests(DATA, expected)
    baseline.require_equal(baseline.digest(workbook), run["frozen_workbook_sha256"], "Tourism workbook")
    baseline.verify_digests(CHECKPOINT, selected["checkpoint_sha256"])
    baseline.require_equal(baseline.digest(Path(baseline.__file__)), run["evaluator"]["sha256"], "Phase 4B evaluator")
    adapter = Path(CheckpointIndex.__module__.replace(".", "/") + ".py")
    baseline.require_equal(baseline.digest(ROOT / adapter), training["validation_adapter_sha256"], "Checkpoint index adapter")
    original = baseline.snapshot_hashes()
    baseline.require_equal(original, integrity["before"]["encoder_snapshot_sha256"], "Original MiniLM snapshot")
    cache = Path(os.environ.get("EXPLORE_CAMBODIA_MODEL_CACHE") or MODEL_CACHE).expanduser()
    qwen = cache / f"{GENERATION_MODEL.rsplit('/', 1)[-1]}-{GENERATION_REVISION[:8]}"
    qwen_files = {}
    for name in GENERATION_FILES:
        info = (qwen / name).stat()
        qwen_files[name] = {"size_bytes": info.st_size, "modified_ns": info.st_mtime_ns}
    baseline.require_equal(qwen_files, integrity["before"]["qwen_snapshot_file_metadata"], "Pinned Qwen file metadata")
    frozen = baseline.read_json(DATA / frozen_path)
    baseline.require_equal(frozen["purpose"], "sealed_final_test_unscored", "Frozen baseline purpose")
    baseline.require_equal(frozen["provenance"]["annotation_opened"], False, "Baseline scoring state")
    baseline.require_equal(frozen["provenance"]["query_sha256"], expected["test_queries.json"], "Frozen query hash")
    baseline.require_equal(frozen["provenance"]["reviewed_annotation_sha256"], expected[labels_path], "Frozen label hash")
    baseline.require_equal(frozen["provenance"]["source_workbook_sha256"], dataset["workbook"]["sha256"], "Baseline workbook")
    baseline.require_equal(frozen["configuration"], training["validation_configuration"], "Frozen ranking configuration")
    baseline.require_equal(frozen["configuration"]["encoder"]["local_snapshot_sha256"], original, "Baseline encoder files")
    baseline.require_equal(frozen["evaluator"]["sha256"], run["evaluator"]["sha256"], "Frozen evaluator identity")
    baseline.verify_digests(ROOT, frozen["evaluator"]["implementation_inputs"])
    queries = baseline.read_json(DATA / "test_queries.json")
    baseline.require_equal(len(queries), 10, "Final test query count")
    baseline.require_equal({query["split"] for query in queries}, {"test"}, "Final query split")
    compare_rank_records(queries, frozen["queries"], baseline.ARMS)
    metadata_files = ("selected_checkpoint_manifest.json", "training_config.json", "training_history.json",
                      "validation_comparison.json", "environment_and_integrity.json", "smoke_test.json",
                      "validation_epoch_01.json", "validation_epoch_02.json", "validation_epoch_03.json",
                      "warnings_and_status.json")
    verified = {
        "artifact_sha256": expected,
        "phase4c_sha256": {name: baseline.digest(DATA / "phase4c" / name) for name in metadata_files},
        "workbook_sha256": dataset["workbook"]["sha256"],
        "selection": {"epoch": 3, "path": CHECKPOINT.relative_to(ROOT).as_posix(),
                      "file_sha256": selected["checkpoint_sha256"]},
        "original_encoder": frozen["configuration"]["encoder"],
        "phase4b_evaluator": frozen["evaluator"],
        "phase4d_evaluator": {"version": VERSION, "sha256": baseline.digest(Path(__file__)),
                              "index_adapter_sha256": training["validation_adapter_sha256"]},
        "ranking_configuration": frozen["configuration"], "methods": METHODS,
        "qwen_snapshot_file_metadata": qwen_files,
    }
    return verified, dataset, workbook, queries, frozen, DATA / labels_path


def compare_rank_records(queries, records, arms):
    baseline.require_equal(len(records), len(queries), "Ranking query count")
    for query, record in zip(queries, records):
        for key in ("query_id", "query_text", "destination", "candidate_attraction_ids"):
            baseline.require_equal(record[key], query[key], f"{query['query_id']} {key}")
        baseline.require_equal(set(record["arms"]), set(arms), "Ranking arms")
        for result in record["arms"].values():
            baseline.check_ranking(query["candidate_attraction_ids"], result["ranked"])
            baseline.require_equal(len(result["warm_latency_ms"]), baseline.REPEATS, "Warm timing sample count")
            if "metrics" in result or any("grade" in item for item in result["ranked"]):
                raise ValueError("Ranking freeze contains relevance data.")


def freeze():
    if OUTPUT.exists():
        raise FileExistsError(f"Preserving existing final evaluation directory {OUTPUT}.")
    verified, _, workbook, queries, original, _ = verify_inputs()
    import torch

    torch.set_num_threads(baseline.CPU_THREADS)
    environment = {
        "os": platform.platform(), "architecture": platform.machine(), "processor": platform.processor(),
        "logical_cpu_count": os.cpu_count(), "python": platform.python_version(), "torch_cpu_threads": torch.get_num_threads(),
        "packages": {name: metadata.version(name) for name in original["environment"]["packages"]},
    }
    for name in ("architecture", "processor", "logical_cpu_count", "torch_cpu_threads"):
        baseline.require_equal(environment[name], original["environment"][name], f"Phase 4B timing environment {name}")
    started = perf_counter()
    catalogue = load_catalogue(workbook)
    load_ms = (perf_counter() - started) * 1000
    places = {place.attraction_id: place for place in catalogue.attractions}
    baseline.require_equal(len(places), 146, "Indexed attraction count")
    local = {name: [place for place in places.values() if place.destination == name] for name in catalogue.destinations}
    started = perf_counter()
    index = CheckpointIndex(CHECKPOINT, catalogue.attractions)
    index_ms = (perf_counter() - started) * 1000
    baseline.require_equal(str(index.embeddings.dtype), original["configuration"]["dtype"], "Index embedding dtype")
    records = []
    for query in queries:
        ids = sorted(place.attraction_id for place in local[query["destination"]])
        if query["query_id"] == "TE09":
            baseline.require_equal(query["mandatory_constraints"]["location"], "Offshore island within the destination",
                                   "TE09 location constraint")
            ids = sorted(set(ids) & {f"ATT-03-{i:04d}" for i in range(12, 19)})
            baseline.require_equal(len(ids), 7, "TE09 eligible island count")
        pool = baseline.candidate_places(query, places, ids)
        ranked = baseline.rank_query(query, pool, local[query["destination"]], catalogue.destinations, index)
        records.append({**query, "arms": {"C": ranked["B"], "E": ranked["D"]}})
    compare_rank_records(queries, records, ("C", "E"))
    baseline.require_equal(verify_inputs()[0], verified, "Protected inputs after ranking")
    OUTPUT.mkdir()
    write_json(OUTPUT / FROZEN, {
        "status": "frozen_unscored", "epoch": 3, "annotations_parsed": False,
        "created_at_utc": utc_now(), "environment": environment,
        "configuration": original["configuration"]["latency"], "device": "cpu", "qwen_loaded": False,
        "setup_ms": {"workbook_load": load_ms, "encoder_load_and_index": index_ms}, "queries": records,
    })
    write_json(OUTPUT / LOCK, {
        **verified, "status": "rankings_locked_before_annotation_parse", "created_at_utc": utc_now(),
        "fine_tuned_rankings": {"path": FROZEN, "sha256": baseline.digest(OUTPUT / FROZEN)},
        "annotations_parsed": False,
    })
    print("Verified the locked epoch-03 checkpoint and froze unscored C/E rankings.", flush=True)


def load_test_judgments(annotations, queries):
    baseline.require_equal(annotations["split"], "test", "Reviewed annotation split")
    grades = {query["query_id"]: {} for query in queries}
    for row in annotations["judgments"]:
        target = grades[row["query_id"]]
        attraction = row["attraction_id"]
        if attraction in target:
            raise ValueError(f"A candidate was judged twice for {row['query_id']}/{attraction}.")
        target[attraction] = row["grade"]
    for query in queries:
        baseline.require_equal(grades[query["query_id"]].keys(), set(query["candidate_attraction_ids"]),
                               f"{query['query_id']} labeled IDs")
    return grades


def summarize(rows):
    metrics = {}
    for metric in baseline.METRICS:
        eligible = [row for row in rows if all(row["arms"][arm]["metrics"][metric] is not None for arm in METHODS)]
        metrics[metric] = {
            "evaluable_query_count": len(eligible), "query_ids": [row["query_id"] for row in eligible],
            "mean_by_arm": {arm: mean(row["arms"][arm]["metrics"][metric] for row in eligible)
                            if eligible else None for arm in METHODS},
        }
    return metrics


def paired_differences(rows, macros):
    by_id = {row["query_id"]: row["arms"] for row in rows}
    results = {}
    for left, right in PAIRS:
        comparison = {}
        for metric, summary in macros.items():
            paired = []
            for query_id in summary["query_ids"]:
                arms = by_id[query_id]
                difference = arms[left]["metrics"][metric] - arms[right]["metrics"][metric]
                outcome = "tie" if math.isclose(difference, 0, rel_tol=0, abs_tol=1e-12) else "win" if difference > 0 else "loss"
                paired.append({"query_id": query_id, "delta": difference, "outcome": outcome})
            delta = mean(item["delta"] for item in paired) if paired else None
            comparison[metric] = {
                "delta": delta, "absolute_delta": abs(delta) if delta is not None else None,
                "wins": sum(item["outcome"] == "win" for item in paired),
                "ties": sum(item["outcome"] == "tie" for item in paired),
                "losses": sum(item["outcome"] == "loss" for item in paired),
                "paired_queries": paired,
            }
        results[f"{left}_vs_{right}"] = comparison
    return results


def export_csv(macros, top3, candidates, latency):
    with (OUTPUT / "summary.csv").open("x", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        counts = ["evaluable_queries_for_" + metric for metric in baseline.METRICS]
        writer.writerow(["arm", "method", *baseline.METRICS, *counts, "candidate_judged", "candidate_total",
                         "top3_judged", "top3_returned", "warm_median_ms", "warm_p95_ms", "timing_source"])
        for arm, method in METHODS.items():
            timing = latency[arm]
            writer.writerow([arm, method, *(macros[metric]["mean_by_arm"][arm] for metric in baseline.METRICS),
                             *(macros[metric]["evaluable_query_count"] for metric in baseline.METRICS),
                             candidates["judged"], candidates["total"], top3[arm]["judged"], top3[arm]["total"],
                             timing["median_ms"], timing["p95_ms"], timing["source"]])


def score():
    outputs = (FINAL, "macro_metrics.json", "paired_comparisons.json", "latency.json", "summary.csv")
    if any((OUTPUT / name).exists() for name in outputs):
        raise FileExistsError("Preserving existing Phase 4D results.")
    verified, dataset, workbook, queries, original, label_path = verify_inputs()
    lock = baseline.read_json(OUTPUT / LOCK)
    baseline.require_equal(lock["status"], "rankings_locked_before_annotation_parse", "Ranking lock status")
    baseline.require_equal(lock["annotations_parsed"], False, "Ranking lock annotation state")
    for name, value in verified.items():
        baseline.require_equal(lock[name], value, f"Locked {name}")
    baseline.require_equal(lock["fine_tuned_rankings"]["path"], FROZEN, "Locked ranking filename")
    baseline.require_equal(baseline.digest(OUTPUT / FROZEN), lock["fine_tuned_rankings"]["sha256"], "Fine-tuned ranking hash")
    tuned = baseline.read_json(OUTPUT / FROZEN)
    baseline.require_equal(tuned["status"], "frozen_unscored", "Fine-tuned ranking status")
    baseline.require_equal(tuned["annotations_parsed"], False, "Fine-tuned ranking annotation state")
    baseline.require_equal(tuned["epoch"], 3, "Frozen fine-tuned epoch")
    compare_rank_records(queries, tuned["queries"], ("C", "E"))

    annotation_opened_at = utc_now()
    annotations = baseline.read_json(label_path)
    baseline.require_equal(annotations["source_workbook_check"]["checked_sha256"], dataset["workbook"]["sha256"],
                           "Source workbook recorded for final annotations")
    baseline.require_equal(annotations["provenance"]["sha256"], dataset["completed_review"]["review_workbook_sha256"],
                           "Final annotation review workbook")
    grades = load_test_judgments(annotations, queries)
    records = []
    for query, rest, trained in zip(queries, original["queries"], tuned["queries"]):
        joined = {**rest["arms"], **trained["arms"]}
        arms = {arm: deepcopy(joined[arm]) for arm in METHODS}
        baseline.score_validation(query, arms, grades[query["query_id"]])
        records.append({**query, "arms": arms})
    macros = summarize(records)
    comparisons = paired_differences(records, macros)
    coverage = {arm: baseline.coverage(
        sum(row["arms"][arm]["top3_judgment_coverage"]["judged"] for row in records),
        sum(row["arms"][arm]["top3_judgment_coverage"]["total"] for row in records),
    ) for arm in METHODS}
    candidates = baseline.coverage(
        sum(row["arms"]["A"]["candidate_judgment_coverage"]["judged"] for row in records),
        sum(row["arms"]["A"]["candidate_judgment_coverage"]["total"] for row in records),
    )
    availability = {arm: {
        metric: [row["query_id"] for row in records if row["arms"][arm]["metrics"][metric] is not None]
        for metric in baseline.METRICS
    } for arm in METHODS}
    latency = {}
    for arm in METHODS:
        if arm in baseline.ARMS:
            latency[arm] = {**original["latency_by_arm"][arm], "source": "frozen_phase4b"}
        else:
            samples = [ms for row in tuned["queries"] for ms in row["arms"][arm]["warm_latency_ms"]]
            latency[arm] = {**baseline.latency_summary(samples), "source": "phase4d_epoch_03"}
    timing = {"warm_by_arm": latency, "configuration": original["configuration"]["latency"],
              "setup_ms": {"frozen_phase4b": original["setup_ms"], "phase4d_epoch_03": tuned["setup_ms"]},
              "environment": {"frozen_phase4b": original["environment"], "phase4d_epoch_03": tuned["environment"]}}
    catalogue = {place.attraction_id: {
        "name": place.name, "description": place.description, "destination": place.destination, "category": place.category,
    } for place in load_catalogue(workbook).attractions}
    baseline.require_equal(verify_inputs()[0], verified, "Protected inputs after scoring")
    baseline.require_equal(baseline.digest(OUTPUT / FROZEN), lock["fine_tuned_rankings"]["sha256"], "Unchanged ranking freeze")
    write_json(OUTPUT / FINAL, {
        "version": VERSION, "status": "held_out_scored", "annotations_parsed_at_utc": annotation_opened_at,
        "freeze_manifest_sha256": baseline.digest(OUTPUT / LOCK), "methods": METHODS, "checkpoint_epoch": 3,
        "candidate_judgment_coverage": candidates, "top3_judgment_coverage_by_arm": coverage,
        "evaluable_queries_by_arm": {arm: {metric: {"count": len(ids), "query_ids": ids}
                                         for metric, ids in metrics.items()} for arm, metrics in availability.items()},
        "macro_metrics": macros, "paired_comparisons": comparisons, "latency": timing,
        "query_results": records, "catalogue_evidence": catalogue,
    })
    write_json(OUTPUT / "macro_metrics.json", {
        "metrics": macros, "candidate_judgment_coverage": candidates, "top3_judgment_coverage_by_arm": coverage,
    })
    write_json(OUTPUT / "paired_comparisons.json", comparisons)
    write_json(OUTPUT / "latency.json", timing)
    export_csv(macros, coverage, candidates, latency)
    print("Scored all five arms using the frozen final-test rankings and reviewed labels.", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("freeze", "score"))
    args = parser.parse_args()
    try:
        (freeze if args.mode == "freeze" else score)()
    except (OSError, ValueError, KeyError) as error:
        parser.exit(1, f"Phase 4D stopped: {error}\n")


if __name__ == "__main__":
    main()
