"""Run the frozen Phase 5D.3 pilot using the historical training and ranking code."""

from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
import json
import math
import os
import random
from statistics import mean
import sys
from time import perf_counter
import warnings

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

from scripts import train_attraction_encoder as pilot
from scripts import evaluate_attraction_baselines as ranking
from scripts.evaluate_fine_tuned_attractions import CheckpointIndex, compare_checkpoints
from tourism_chatbot.catalogue import WORKBOOK, load_catalogue

PHASE = Path(__file__).resolve().parents[1]
FINALIZED = PHASE / "finalized"
OUT = PHASE / "training_run"
CONFIG = "training_configuration_proposed.json"
HISTORICAL = ROOT / "data/evaluation/phase4c"
EPOCHS = (1, 2, 3)


def now():
    return datetime.now(timezone.utc).isoformat()


def require(condition, description):
    if not condition:
        raise ValueError(description)


def verify(directory, checksums):
    for name, expected in checksums.items():
        require(ranking.digest(directory / name) == expected, f"Checksum mismatch: {name}")


def file_hashes(directory):
    return {path.relative_to(directory).as_posix(): ranking.digest(path)
            for path in sorted(directory.rglob("*")) if path.is_file()}


def input_integrity():
    draft = ranking.read_json(PHASE / "integrity_manifest.json")
    freeze = ranking.read_json(FINALIZED / "integrity_manifest.json")
    protected = ranking.read_json(PHASE / "protected_inputs_before.json")
    require(len(protected) == freeze["protected_files_verified"] == 313, "Protected file count changed.")
    require(ranking.digest(PHASE / "integrity_manifest.json") == freeze["phase5d1_integrity_manifest_sha256"],
            "Phase 5D.1 manifest changed.")
    verify(ROOT, protected)
    verify(PHASE, draft["phase5d_files_sha256"])
    # Check held-out files as opaque bytes. Their records are never loaded.
    verify(FINALIZED, freeze["finalized_files_sha256"])
    verify(PHASE, {
        "phase5d1_manual_review_draft.xlsx": freeze["draft_review_workbook_sha256"],
        "phase5d1_manual_review_draft_completed.xlsx": freeze["completed_review_workbook_sha256"],
        "finalization_tools/freeze.py": freeze["freeze_tool_sha256"],
    })
    require(ranking.digest(WORKBOOK) == freeze["frozen_workbook_sha256"], "Frozen workbook changed.")
    return {
        "protected_files_verified": len(protected),
        "phase5d1_manifest_sha256": ranking.digest(PHASE / "integrity_manifest.json"),
        "phase5d2_manifest_sha256": ranking.digest(FINALIZED / "integrity_manifest.json"),
        "protected_inventory_sha256": ranking.digest(PHASE / "protected_inputs_before.json"),
        "workbook_sha256": freeze["frozen_workbook_sha256"],
        "frozen_files_verified": freeze["finalized_files_sha256"],
        "heldout_access": "Opaque SHA-256 verification only. No JSON parsing, ranking, scoring or use for selection.",
    }


def model_and_config():
    config = ranking.read_json(FINALIZED / CONFIG)
    base, _ = pilot.model_paths()
    paths = config["paths_relative_to_phase5d2"]
    require(set(paths.values()) == {
        "train/approved_train_triplets.jsonl", "train/train_pairs.jsonl",
        "validation/validation_queries.json", "validation/reviewed_validation_labels.json",
    }, "Training and validation inputs must use the four frozen model-facing paths.")
    expected_config = {
        "base_model": pilot.EMBEDDING_MODEL, "base_revision": pilot.EMBEDDING_REVISION,
        "device": pilot.DEVICE, "margin": pilot.MARGIN, "learning_rate": pilot.LEARNING_RATE,
        "weight_decay": pilot.WEIGHT_DECAY, "microbatch_size": pilot.MICRO_BATCH,
        "gradient_accumulation_steps": pilot.ACCUMULATE, "max_epochs": pilot.EPOCHS,
        "seed": pilot.SEED, "max_sequence_length": pilot.MAX_LENGTH,
        "input_order": list(pilot.INPUTS), "loss": "Sentence Transformers TripletLoss", "distance_metric": "cosine",
        "optimizer": "AdamW", "betas": [0.9, 0.999], "eps": 1e-8, "fused": False, "foreach": False,
        "scheduler": None, "deterministic_algorithms": True, "cublas_workspace_config": ":4096:8",
        "qwen_loaded": False, "optimizer_updates_per_epoch": 44, "microbatches_per_epoch": 87,
        "last_update_microbatches": [1], "renormalize_microbatch_mean_by_example_count": True,
        "mixed_precision": "BF16 encoder autocast, FP32 parameters, loss and AdamW moments",
    }
    for key, expected in expected_config.items():
        require(config[key] == expected, f"Frozen configuration differs from reused trainer: {key}")
    require(ranking.digest(Path(pilot.__file__)) == config["implementation"]["source_sha256"], "Historical trainer changed.")
    selected = ranking.read_json(HISTORICAL / "selected_checkpoint_manifest.json")
    before4c = ranking.read_json(HISTORICAL / "environment_and_integrity.json")["before"]
    require(config["original_snapshot_sha256"] == before4c["encoder_snapshot_sha256"],
            "Original checkpoint does not match Phase 4C.")
    verify(base, config["original_snapshot_sha256"])
    reference = ROOT / "artifacts/models/phase4c_minilm_pilot/epoch-03"
    require(selected["epoch"] == 3 and base.resolve() != reference.resolve(), "Checkpoint identities are not distinct.")
    verify(reference, selected["checkpoint_sha256"])
    return config, base, reference, selected


def load_training(paths, catalogue):
    def rows(key):
        return [json.loads(line) for line in (FINALIZED / paths[key]).read_text(encoding="utf-8").splitlines()]

    examples = rows("approved_training")
    require([{k: v for k, v in row.items() if k != "review"} for row in examples] == rows("prepared_training"),
            "Approved and prepared training inputs differ.")
    places = {place.attraction_id: place for place in catalogue.attractions}
    require(len(examples) == len({row["example_id"] for row in examples}) == 345, "Training count differs.")
    require(len({row["query_id"] for row in examples}) == len({row["query"] for row in examples}) == 332,
            "Distinct training query count differs.")
    require({row["positive_id"] for row in examples} == set(places) and len(places) == 146, "Positive coverage differs.")
    require(len({row["negative_id"] for row in examples}) == 102, "Negative coverage differs.")
    require(sum("prior_approval" in row["review"] for row in examples) == 53, "Inherited training record count differs.")
    for row in examples:
        pos, neg = (places[row[f"{role}_id"]] for role in ("positive", "negative"))
        require(row["review"]["status"] == "approved" and row["split"] == "train"
                and pos != neg and pos.destination == neg.destination == row["destination"]
                and pos.search_text == row["positive"] and neg.search_text == row["negative"],
                f"Invalid train example {row['example_id']}")
    return examples


class Validation:
    def __init__(self, paths, catalogue):
        self.catalogue = catalogue
        self.queries = ranking.read_json(FINALIZED / paths["validation_queries"])
        label_export = ranking.read_json(FINALIZED / paths["validation_labels"])
        require(label_export["split"] == "validation", "Only validation labels may be parsed.")
        self.labels = defaultdict(dict)
        for row in label_export["judgments"]:
            grades = self.labels[row["query_id"]]
            require(row["attraction_id"] not in grades, "Duplicate validation judgment.")
            grades[row["attraction_id"]] = row["grade"]
        ids = {query["query_id"] for query in self.queries}
        require(len(ids) == len(self.queries) == 20 and ids == set(self.labels), "Validation query set differs.")
        self.local = {name: [place for place in catalogue.attractions if place.destination == name]
                      for name in catalogue.destinations}
        self.pools = {}
        for query in self.queries:
            key = query["query_id"]
            candidates = self.local[query["destination"]]
            expected = [place.attraction_id for place in candidates]
            require(query["split"] == "validation" and query["review"]["status"] == "approved"
                    and query["candidate_attraction_ids"] == expected and set(expected) == self.labels[key].keys(),
                    f"Frozen validation pool or query changed for {key}")
            # Apply the same validation and missing-grade semantics that score the ranks.
            ranking.score_query(expected, [], self.labels[key])
            self.pools[key] = candidates
        require(sum(len(grades) for grades in self.labels.values()) == 292, "Validation candidate row count changed.")
        require(sum(None not in grades.values() for grades in self.labels.values()) == 18,
                "Fully judged validation query count changed.")

    def evaluate(self, checkpoint, mapping, epoch=None):
        started = perf_counter()
        index = CheckpointIndex(checkpoint, self.catalogue.attractions)
        index_seconds = perf_counter() - started
        rows = []
        for query in self.queries:
            key = query["query_id"]
            all_arms = ranking.rank_query(query, self.pools[key], self.local[query["destination"]],
                                          self.catalogue.destinations, index)
            arms = {name: all_arms[prior] for name, prior in mapping.items()}
            ranking.score_validation(query, arms, self.labels[key])
            rows.append({k: query[k] for k in ("query_id", "query_text", "destination", "candidate_attraction_ids")}
                        | {"arms": arms})
        return {"epoch": epoch, "checkpoint": str(checkpoint.relative_to(ROOT)), "index_seconds": index_seconds,
                "seconds": perf_counter() - started, "encoder_dtype": str(index.embeddings.dtype), "queries": rows}


def choose(comparison, arm):
    ndcg = comparison["macro_metrics"]["ndcg_at_3"]["mean_by_arm"]
    recall = comparison["macro_metrics"]["recall_at_3"]["mean_by_arm"]
    require(all(ndcg[f"{arm}{epoch}"] is not None and recall[f"{arm}{epoch}"] is not None for epoch in EPOCHS),
            "No common validation set for the frozen selection criterion.")
    return max(EPOCHS, key=lambda epoch: (ndcg[f"{arm}{epoch}"], recall[f"{arm}{epoch}"], -epoch))


def verify_epoch(record, epoch):
    updates = record["optimizer_updates"]
    batches = record["batches"]
    require(len(updates) == 44 and len(batches) == 87 and record["triplets"] == 345,
            f"Unexpected batch count in epoch {epoch}")
    require(all(row["microbatches"] == [4, 4] for row in updates[:-1]) and updates[-1]["microbatches"] == [1],
            "Unexpected last update grouping.")
    require(all(row["update_weight"] == 0.5 for row in batches[:-1]) and batches[-1]["update_weight"] == 1.0,
            "Microbatch weighting does not account for the final singleton.")
    require([row["optimizer_step"] for row in updates] == list(range(44 * (epoch - 1) + 1, 44 * epoch + 1)),
            "AdamW state did not persist across epochs.")
    require(all(math.isfinite(row["gradient_l2"]) and math.isfinite(row["tracked_delta_l2"]) for row in updates),
            "Non-finite gradients or weight delta.")


def run():
    require(not OUT.exists(), "Refusing to reuse an existing run directory.")
    before = input_integrity()
    config, base, initial, reference = model_and_config()
    os.environ["CUBLAS_WORKSPACE_CONFIG"] = config["cublas_workspace_config"]
    torch = pilot.torch
    require(torch.cuda.is_available() and torch.cuda.is_bf16_supported(), "CUDA BF16 is required by the proposal.")
    torch.use_deterministic_algorithms(True)
    torch.set_num_threads(ranking.CPU_THREADS)
    paths = config["paths_relative_to_phase5d2"]
    catalogue = load_catalogue()
    training = load_training(paths, catalogue)
    validation = Validation(paths, catalogue)
    checkpoints = OUT / "checkpoints"
    checkpoints.mkdir(parents=True)
    config = dict(config, status="executing_approved_proposal", started_at_utc=now(), deviations=[],
                  adapter_sha256=ranking.digest(Path(__file__)),
                  ranking_source_sha256=ranking.digest(Path(ranking.__file__)),
                  latency={"warmups": ranking.WARMUP, "samples_per_query": ranking.REPEATS, "device": "cpu",
                           "scope": "Warm ranking including query encode/score and ordering; excludes hybrid parsing and index build."})
    pilot.write_json(OUT / "training_config.json", config)
    pilot.write_json(OUT / "preflight.json", {"integrity": before, "environment": pilot.environment(),
                     "triplets": len(training), "distinct_queries": 332, "positive_attractions": 146,
                     "base_snapshot": str(base.relative_to(ROOT)), "reference_checkpoint": str(initial.relative_to(ROOT)),
                     "validation_queries": len(validation.queries)})
    print("Preflight passed. Starting the Phase 4C CUDA BF16 smoke procedure.", flush=True)

    started = perf_counter()
    smoke = pilot.smoke_test(base, checkpoints / "smoke", training)
    require(smoke["initial_parameter_sha256"] == reference["original_parameter_sha256"],
            "Smoke test did not initialize the original Phase 4C parameters.")
    smoke["seconds"] = perf_counter() - started
    pilot.write_json(OUT / "smoke_test.json", smoke)
    print("Smoke passed: BF16, finite nonzero gradients, updated parameters, and checkpoint reload.", flush=True)
    torch.cuda.empty_cache()

    original_scores = validation.evaluate(base, {"A": "A", "B": "B", "D": "D"})
    prior_scores = validation.evaluate(initial, {"C": "B", "E": "D"})
    fixed = {}
    for a, b in zip(original_scores["queries"], prior_scores["queries"], strict=True):
        require(a["query_id"] == b["query_id"] and a["candidate_attraction_ids"] == b["candidate_attraction_ids"],
                "Fixed reference arms do not share the same candidate pools.")
        fixed[a["query_id"]] = {**a, "arms": {arm: (a["arms"] | b["arms"])[arm] for arm in "ABCDE"}}
    pilot.write_json(OUT / "validation_reference_arms.json", {
        "queries": list(fixed.values()),
        "original": {k: v for k, v in original_scores.items() if k != "queries"},
        "phase4c_epoch03": {k: v for k, v in prior_scores.items() if k != "queries"},
    })
    print("Validation reference arms A–E captured on the 20 frozen requests.", flush=True)

    pilot.seed_random_state()
    model = pilot.load_encoder(base)
    optimizer = pilot.new_optimizer(model)
    pristine = pilot.parameter_hash(model)
    require(pristine == smoke["initial_parameter_sha256"] and len(optimizer.state) == 0,
            "Formal training did not restart with pristine original parameters and empty optimizer state.")
    history = {"pristine_parameter_sha256": pristine, "initial_optimizer_states": len(optimizer.state), "epochs": []}
    completed = []
    hashes = {pristine}
    order = random.Random(config["seed"])
    started = perf_counter()
    for epoch in EPOCHS:
        torch.cuda.reset_peak_memory_stats()
        sequence = order.sample(training, len(training))
        record = pilot.fit_epoch(model, pilot.triplet_loss(model), optimizer, sequence)
        verify_epoch(record, epoch)
        record["epoch"] = epoch
        record["parameter_sha256"] = pilot.parameter_hash(model)
        require(record["parameter_sha256"] not in hashes, "Epoch did not change the parameter fingerprint.")
        hashes.add(record["parameter_sha256"])
        step = perf_counter()
        record["training_evaluation_float32"], _ = pilot.measure_triplets(model, training)
        record["training_evaluation_float32_seconds"] = perf_counter() - step
        checkpoint = checkpoints / f"epoch-{epoch:02d}"
        step = perf_counter()
        record["checkpoint_sha256"] = pilot.save_checkpoint(model, checkpoint)
        record["checkpoint_save_seconds"] = perf_counter() - step
        record["checkpoint"] = str(checkpoint.relative_to(ROOT))
        validation_run = validation.evaluate(checkpoint, {"F": "B", "G": "D"}, epoch)
        record["ranking_validation_seconds"] = validation_run["seconds"]
        record["validation_index_seconds"] = validation_run["index_seconds"]
        verify(checkpoint, record["checkpoint_sha256"])
        pilot.write_json(OUT / f"validation_epoch_{epoch:02d}.json", validation_run)
        completed.append(validation_run)
        history["epochs"].append(record)
        pilot.write_json(OUT / "training_history.json", history)
        print(f"Epoch {epoch}: loss {record['mean_loss']:.6f}, {len(record['optimizer_updates'])} updates; rankings saved.",
              flush=True)

    history["optimizer_training_seconds"] = sum(row["seconds"] for row in history["epochs"])
    history["formal_seconds_including_validation_and_saves"] = perf_counter() - started
    pilot.write_json(OUT / "training_history.json", history)
    comparison = compare_checkpoints(fixed, completed)
    variants = {key: dict(value["arms"]) for key, value in fixed.items()}
    for result in completed:
        for row in result["queries"]:
            variants[row["query_id"]].update({f"{arm}{result['epoch']}": value for arm, value in row["arms"].items()})
    comparison["latency_by_arm"] = {
        arm: ranking.latency_summary([sample for row in variants.values() for sample in row[arm]["warm_latency_ms"]])
        for arm in next(iter(variants.values()))
    }
    hybrid_epoch, raw_epoch = choose(comparison, "G"), choose(comparison, "F")
    selected = history["epochs"][hybrid_epoch - 1]
    write_interpretation(comparison, variants, hybrid_epoch, raw_epoch)
    pilot.write_json(OUT / "validation_comparison.json", comparison)
    pilot.write_json(OUT / "checkpoint_selection.json", {
        "validation_only": True, "heldout_scored": False, "criterion": config["validation"]["checkpoint_selection"],
        "primary_hybrid_epoch": hybrid_epoch, "checkpoint": selected["checkpoint"],
        "checkpoint_files_sha256": selected["checkpoint_sha256"], "parameter_sha256": selected["parameter_sha256"],
        "best_raw_epoch_diagnostic": raw_epoch, "primary_raw_and_hybrid_arms": [f"F{hybrid_epoch}", f"G{hybrid_epoch}"],
        "diagnostic_raw_arm": f"F{raw_epoch}", "original_parameter_sha256": pristine,
        "initial_finetune_reference": str(initial.relative_to(ROOT)),
        "validation_metrics_sha256": ranking.digest(OUT / "validation_comparison.json"),
        "production_integration": False,
    })
    require(input_integrity() == before, "Protected or frozen inputs changed after training.")
    model_and_config()
    pilot.write_json(OUT / "integrity_manifest.json", {
        "status": "verified", "protected_before_and_after": before, "training_complete": True,
        "heldout_scored": False, "heldout_parsed": False, "outputs_sha256": file_hashes(OUT),
    })
    print(f"Hybrid-primary epoch {hybrid_epoch}; best raw epoch {raw_epoch}.", flush=True)


def write_interpretation(comparison, variants, hybrid_epoch, raw_epoch):
    contrasts = [
        ("initial_raw_vs_original", "C", "B"), ("initial_hybrid_vs_original", "E", "D"),
        ("expanded_raw_vs_original", f"F{hybrid_epoch}", "B"),
        ("expanded_raw_vs_initial", f"F{hybrid_epoch}", "C"),
        ("expanded_hybrid_vs_original", f"G{hybrid_epoch}", "D"),
        ("expanded_hybrid_vs_initial", f"G{hybrid_epoch}", "E"),
        ("best_raw_diagnostic_vs_initial", f"F{raw_epoch}", "C"),
    ]
    report = {}
    for name, after, before in contrasts:
        changes = []
        for key, row in variants.items():
            left, right = row[after], row[before]
            top = lambda arm: [item["attraction_id"] for item in arm["ranked"][:ranking.K]]
            metrics = {}
            for metric in ranking.METRICS:
                include = key in comparison["macro_metrics"][metric]["query_ids"]
                metrics[metric] = left["metrics"][metric] - right["metrics"][metric] if include else None
            changes.append({"query_id": key, "candidate_count": len(left["ranked"]),
                            "before_top3": top(right), "after_top3": top(left), "delta": metrics})
        macro = {}
        for metric in ranking.METRICS:
            values = [row["delta"][metric] for row in changes if row["delta"][metric] is not None]
            macro[metric] = {"mean_delta": mean(values) if values else None,
                             "wins": sum(delta > 1e-12 for delta in values),
                             "ties": sum(abs(delta) <= 1e-12 for delta in values),
                             "losses": sum(delta < -1e-12 for delta in values)}
        report[name] = {"after": after, "before": before, "macro": macro, "queries": changes}
    pilot.write_json(OUT / "paired_validation_deltas.json", report)


if __name__ == "__main__":
    with warnings.catch_warnings(record=True) as notes:
        warnings.simplefilter("always")
        existed = OUT.exists()
        status = "complete"
        try:
            run()
        except Exception:
            status = "failed"
            raise
        finally:
            if not existed and OUT.is_dir():
                pilot.write_json(OUT / "run_status.json", {
                    "status": status, "finished_at_utc": now(),
                    "warnings": [{"category": note.category.__name__, "message": str(note.message),
                                  "file": Path(note.filename).name} for note in notes],
                })
