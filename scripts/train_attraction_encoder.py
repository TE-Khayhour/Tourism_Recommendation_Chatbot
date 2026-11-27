"""Run the fixed Phase 4C MiniLM pilot and choose a checkpoint on validation."""

import argparse
from datetime import datetime, timezone
from hashlib import sha256
from importlib import metadata
import json
import os
from pathlib import Path
import platform
import random
import subprocess
import sys
from time import perf_counter
import warnings

import numpy as np
import torch
import torch.nn.functional as F
from sentence_transformers import SentenceTransformer
from sentence_transformers.sentence_transformer.losses.triplet import TripletDistanceMetric, TripletLoss
from sentence_transformers.util import batch_to_device

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts import evaluate_attraction_baselines as baseline
from scripts.evaluate_fine_tuned_attractions import ValidationSet, compare_checkpoints, select_checkpoint
from tourism_chatbot.settings import EMBEDDING_MODEL, EMBEDDING_REVISION, GENERATION_FILES, GENERATION_MODEL
from tourism_chatbot.settings import GENERATION_REVISION, MODEL_CACHE

VERSION = "phase4c-minilm-pilot-v1"
INPUTS = ("query", "positive", "negative")
TRAIN_FILE = "approved_train_triplets.jsonl"
SEED = 20261125
MARGIN = 0.20
LEARNING_RATE = 2e-5
MICRO_BATCH = 4
ACCUMULATE = 2
EPOCHS = 3
MAX_LENGTH = 256
WEIGHT_DECAY = 0.01
DEVICE = "cuda:0"
MIB = 1024 ** 2


def write_json(path, data):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
                         encoding="utf-8", newline="\n")
    temporary.replace(path)


def model_paths():
    cache = Path(os.environ.get("EXPLORE_CAMBODIA_MODEL_CACHE") or MODEL_CACHE).expanduser()
    base = cache / f"{EMBEDDING_MODEL.rsplit('/', 1)[-1]}-{EMBEDDING_REVISION[:8]}"
    qwen = cache / f"{GENERATION_MODEL.rsplit('/', 1)[-1]}-{GENERATION_REVISION[:8]}"
    return base, qwen


def input_integrity(directory, workbook, manifest, run_manifest):
    baseline.require_equal(run_manifest["status"], "validation_scored_final_test_frozen_unscored", "Baseline status")
    baseline.require_equal(run_manifest["frozen_workbook_sha256"], manifest["workbook"]["sha256"],
                           "Workbook pin shared by phases 4A and 4B")
    paths = {
        "dataset_manifest": (directory / "dataset_manifest.json", None),
        "baseline_run_manifest": (directory / "baseline_run_manifest.json", None),
        "workbook": (workbook, manifest["workbook"]["sha256"]),
        "prepared_training": (directory / "train_pairs.jsonl", manifest["generated_json_sha256"]["train_pairs.jsonl"]),
        "approved_training": (directory / TRAIN_FILE, manifest["completed_review"]["annotation_exports_sha256"][TRAIN_FILE]),
        "validation_queries": (directory / "validation_queries.json",
                               manifest["generated_json_sha256"]["validation_queries.json"]),
        "validation_annotations": (directory / baseline.VALIDATION_LABELS, run_manifest["validation"]["reviewed_annotations_sha256"]),
        "baseline_input_manifest": (directory / run_manifest["dataset_manifest_at_run"]["path"],
                                    run_manifest["dataset_manifest_at_run"]["sha256"]),
        "baseline_validation": (directory / run_manifest["validation"]["results_path"], run_manifest["validation"]["sha256"]),
        # Digest these artifacts as opaque files. No final-test JSON is parsed.
        "sealed_rankings": (directory / run_manifest["final_test"]["rankings_path"],
                            run_manifest["final_test"]["rankings_sha256"]),
        "sealed_labels": (directory / run_manifest["final_test"]["reviewed_annotations_path"],
                          run_manifest["final_test"]["reviewed_annotations_sha256"]),
        "baseline_evaluator": (Path(baseline.__file__), run_manifest["evaluator"]["sha256"]),
    }
    hashes = {}
    for label, (path, expected) in paths.items():
        hashes[label] = baseline.digest(path)
        if expected is not None:
            baseline.require_equal(hashes[label], expected, f"{label} checksum")

    _, qwen = model_paths()
    qwen_files = {}
    for name in GENERATION_FILES:
        info = (qwen / name).stat()
        qwen_files[name] = {"size_bytes": info.st_size, "modified_ns": info.st_mtime_ns}
    return {"input_sha256": hashes, "encoder_snapshot_sha256": baseline.snapshot_hashes(),
            "qwen_snapshot_file_metadata": qwen_files, "sealed_content_parsed": False}


def load_triplets(directory, validation):
    def rows(name):
        return [json.loads(line) for line in (directory / name).read_text(encoding="utf-8").splitlines()]

    approved, prepared = rows(TRAIN_FILE), rows("train_pairs.jsonl")
    original_fields = [{name: value for name, value in item.items() if name != "review"} for item in approved]
    baseline.require_equal(original_fields, prepared, "Approved triplet content and order")
    baseline.require_equal(len(approved), 53, "Approved triplet count")
    baseline.require_equal(len({row["query_id"] for row in approved}), 40, "Unique training requests")
    baseline.require_equal(len({row["example_id"] for row in approved}), len(approved), "Unique triplet IDs")
    attractions = {place.attraction_id: place for place in validation.catalogue.attractions}
    for row in approved:
        baseline.require_equal(row["review"]["status"], "approved", f"{row['example_id']} review status")
        for role in ("positive", "negative"):
            place = attractions[row[f"{role}_id"]]
            baseline.require_equal(row[role], place.search_text, f"{row['example_id']} {role} production text")
    return approved


def seed_random_state():
    random.seed(SEED)
    np.random.seed(SEED)
    torch.manual_seed(SEED)
    torch.cuda.manual_seed_all(SEED)


def new_optimizer(model):
    return torch.optim.AdamW(model.parameters(), lr=LEARNING_RATE, weight_decay=WEIGHT_DECAY,
                             betas=(0.9, 0.999), eps=1e-8, foreach=False, fused=False)


def load_encoder(checkpoint, device=DEVICE):
    model = SentenceTransformer(str(checkpoint), device=device, local_files_only=True)
    baseline.require_equal(model.max_seq_length, MAX_LENGTH, "MiniLM token limit")
    return model


def parameter_hash(model):
    digest = sha256()
    for name, parameter in model.named_parameters():
        digest.update(name.encode("utf-8") + b"\0")
        digest.update(parameter.detach().cpu().contiguous().numpy().tobytes())
    return digest.hexdigest()


def save_checkpoint(model, path):
    path.mkdir()
    model.save_pretrained(str(path), create_model_card=False, safe_serialization=True)
    return {file.relative_to(path).as_posix(): baseline.digest(file)
            for file in sorted(path.rglob("*")) if file.is_file()}


def microbatch_groups(examples):
    step_size = MICRO_BATCH * ACCUMULATE
    for start in range(0, len(examples), step_size):
        update = examples[start:start + step_size]
        yield [update[offset:offset + MICRO_BATCH] for offset in range(0, len(update), MICRO_BATCH)]


def triplet_embeddings(model, rows, mixed_precision):
    texts = [[row[key] for row in rows] for key in INPUTS]
    features = [batch_to_device(model.tokenize(column), model.device) for column in texts]
    with torch.autocast("cuda", dtype=torch.bfloat16, enabled=mixed_precision):
        embeddings = [model(feature)["sentence_embedding"] for feature in features]
    return [embedding.float() for embedding in embeddings]


def cosine_terms(embeddings):
    anchor, positive, negative = embeddings
    normalized = [F.normalize(matrix, p=2, dim=-1) for matrix in (anchor, positive, negative)]
    query, pos, neg = normalized
    return (query * pos).sum(dim=-1), (query * neg).sum(dim=-1)


def reference_losses(positive, negative):
    return torch.relu(MARGIN - (positive - negative))


def similarity_summary(positive, negative):
    gaps = positive - negative
    satisfied = int((gaps >= MARGIN).sum().item())
    return {"triplets": len(gaps), "positive_cosine_mean": positive.mean().item(),
            "negative_cosine_mean": negative.mean().item(), "cosine_gap_mean": gaps.mean().item(),
            "margin_satisfied": satisfied, "margin_satisfaction_rate": satisfied / len(gaps)}


@torch.inference_mode()
def measure_triplets(model, examples):
    model.eval()
    positive, negative = [], []
    for start in range(0, len(examples), MICRO_BATCH):
        pos, neg = cosine_terms(triplet_embeddings(model, examples[start:start + MICRO_BATCH], mixed_precision=False))
        positive.append(pos.cpu())
        negative.append(neg.cpu())
    pos, neg = torch.cat(positive), torch.cat(negative)
    return {**similarity_summary(pos, neg), "objective": reference_losses(pos, neg).mean().item()}, pos - neg


def memory_info():
    return {"peak_allocated_mib": torch.cuda.max_memory_allocated() / MIB,
            "peak_reserved_mib": torch.cuda.max_memory_reserved() / MIB}


def fit_epoch(model, loss_function, optimizer, examples):
    started = perf_counter()
    model.train()
    name, tracked = next((name, param) for name, param in model.named_parameters()
                         if "query.weight" in name and param.requires_grad)
    batches, updates, positive, negative = [], [], [], []
    for group in microbatch_groups(examples):
        update_size = sum(map(len, group))
        optimizer.zero_grad(set_to_none=True)
        for batch in group:
            embeddings = triplet_embeddings(model, batch, mixed_precision=True)
            loss = loss_function.compute_loss_from_embeddings(embeddings, labels=None)
            if not torch.isfinite(loss):
                raise RuntimeError("Non-finite triplet loss.")
            with torch.no_grad():
                pos, neg = cosine_terms(embeddings)
                positive.append(pos.cpu())
                negative.append(neg.cpu())
                torch.testing.assert_close(loss, reference_losses(pos, neg).mean(), atol=2e-7, rtol=1e-5)
            weight = len(batch) / update_size
            (loss * weight).backward()
            batches.append({"examples": [row["example_id"] for row in batch], "loss": loss.item(),
                            "update_weight": weight, "update_in_epoch": len(updates) + 1,
                            "learning_rate": optimizer.param_groups[0]["lr"], **similarity_summary(pos, neg)})
        gradients = [param.grad.detach() for param in model.parameters() if param.grad is not None]
        if not gradients:
            raise RuntimeError("No encoder gradients were produced.")
        norms = torch.stack([torch.linalg.vector_norm(grad.float()) for grad in gradients])
        if not torch.isfinite(norms).all():
            raise RuntimeError("Non-finite encoder gradients.")
        before = tracked.detach().clone()
        optimizer.step()
        delta = tracked.detach() - before
        if not torch.isfinite(tracked).all():
            raise RuntimeError("Non-finite encoder parameters after AdamW step.")
        updates.append({"update_in_epoch": len(updates) + 1, "triplets": update_size,
                        "microbatches": list(map(len, group)), "gradient_tensors": len(gradients),
                        "nonzero_gradient_tensors": int(torch.count_nonzero(norms).item()),
                        "gradient_l2": torch.linalg.vector_norm(norms).item(),
                        "optimizer_step": int(optimizer.state[tracked]["step"].item()),
                        "tracked_tensor": name, "tracked_parameter_dtype": str(tracked.dtype),
                        "adamw_moment_dtype": str(optimizer.state[tracked]["exp_avg"].dtype),
                        "tracked_delta_l2": torch.linalg.vector_norm(delta).item(),
                        "tracked_max_abs_delta": delta.abs().max().item()})
    batch_ids = [example for batch in batches for example in batch["examples"]]
    baseline.require_equal(batch_ids, [row["example_id"] for row in examples], "Executed triplet sequence")
    torch.cuda.synchronize()
    return {"seconds": perf_counter() - started, "mean_loss": sum(batch["loss"] * len(batch["examples"])
                                                                for batch in batches) / len(examples),
            "learning_rate": optimizer.param_groups[0]["lr"], "batches": batches, "optimizer_updates": updates,
            **similarity_summary(torch.cat(positive), torch.cat(negative)), **memory_info()}


def synthesize_loss_check(loss_function):
    anchor = torch.tensor([[1., 0.], [1., 0.]])
    positive = torch.tensor([[1., 0.], [0., 1.]])
    negative = torch.tensor([[0., 1.], [1., 0.]])
    embeddings = [anchor, positive, negative]
    actual = loss_function.compute_loss_from_embeddings(embeddings, labels=None)
    torch.testing.assert_close(actual, torch.tensor((1 + MARGIN) / 2))
    return actual.item()


def triplet_loss(model):
    return TripletLoss(model, distance_metric=TripletDistanceMetric.COSINE, triplet_margin=MARGIN)


def smoke_test(checkpoint, output, examples):
    seed_random_state()
    model = load_encoder(checkpoint)
    original_hash = parameter_hash(model)
    initial, gaps = measure_triplets(model, examples)
    loss_function = triplet_loss(model)
    manual_check = synthesize_loss_check(loss_function)
    # Use the lowest-gap examples for the smoke update to exercise a nonzero
    # gradient. The formal experiment reopens the original checkpoint.
    order = sorted(range(len(examples)), key=lambda index: gaps[index].item())
    selected = [examples[index] for index in order[:MICRO_BATCH * ACCUMULATE]]
    first_linear = next(module for module in model.modules() if isinstance(module, torch.nn.Linear))
    dtypes = set()
    hook = first_linear.register_forward_hook(lambda _module, _input, result: dtypes.add(str(result.dtype)))
    try:
        torch.cuda.reset_peak_memory_stats()
        step = fit_epoch(model, loss_function, new_optimizer(model), selected)
    finally:
        hook.remove()
    update, = step["optimizer_updates"]
    baseline.require_equal(dtypes, {"torch.bfloat16"}, "Observed BF16 linear operation")
    updated_hash = parameter_hash(model)
    if not (step["mean_loss"] > 0 and update["gradient_l2"] > 0
            and update["tracked_delta_l2"] > 0 and updated_hash != original_hash):
        raise RuntimeError("Smoke test did not verify a nonzero loss, gradients and parameter update.")
    files = save_checkpoint(model, output)
    model.eval()
    sample = [row["query"] for row in selected[:2]]
    expected = model.encode(sample, normalize_embeddings=True, show_progress_bar=False)
    restored = load_encoder(output)
    baseline.require_equal(parameter_hash(restored), updated_hash, "Smoke checkpoint parameter fingerprint on reload")
    actual = restored.encode(sample, normalize_embeddings=True, show_progress_bar=False)
    np.testing.assert_allclose(actual, expected, rtol=1e-5, atol=1e-6)
    return {
        "initial_parameter_sha256": original_hash, "updated_parameter_sha256": updated_hash,
        "input_order": list(INPUTS), "synthetic_reference_loss": manual_check,
        "pre_optimization_training_triplets": initial, "step": step, "bf16_linear_output_dtypes": sorted(dtypes),
        "checkpoint_sha256": files, "checkpoint_round_trip": True,
        "max_reloaded_embedding_difference": float(np.max(np.abs(actual - expected))),
    }


def environment():
    gpu = torch.cuda.get_device_properties(0)
    driver = subprocess.run(["nvidia-smi", "--query-gpu=driver_version", "--format=csv,noheader"],
                            check=True, text=True, capture_output=True).stdout.strip().splitlines()[0]
    return {"platform": platform.platform(), "python": platform.python_version(), "cuda": torch.version.cuda,
            "driver": driver, "gpu": gpu.name, "gpu_memory_mib": gpu.total_memory / MIB,
            "compute_capability": list(torch.cuda.get_device_capability()),
            "bf16_supported": torch.cuda.is_bf16_supported(), "validation_threads": torch.get_num_threads(),
            "packages": {name: metadata.version(name) for name in (
                "torch", "sentence-transformers", "transformers", "numpy", "openpyxl",
            )}}


def run(directory, results, checkpoints):
    os.environ["CUBLAS_WORKSPACE_CONFIG"] = ":4096:8"
    torch.use_deterministic_algorithms(True)
    torch.set_num_threads(baseline.CPU_THREADS)
    manifest = baseline.read_json(directory / "dataset_manifest.json")
    run_manifest = baseline.read_json(directory / "baseline_run_manifest.json")
    workbook = ROOT / manifest["workbook"]["path"]
    before = input_integrity(directory, workbook, manifest, run_manifest)
    baseline.require_equal(manifest["models"]["embedding"], {"id": EMBEDDING_MODEL, "revision": EMBEDDING_REVISION},
                           "Approved pretrained MiniLM revision")
    frozen = baseline.read_json(directory / run_manifest["validation"]["results_path"])
    baseline.require_equal(frozen["configuration"]["encoder"]["local_snapshot_sha256"],
                           before["encoder_snapshot_sha256"], "MiniLM files used in Phase 4B")
    validation = ValidationSet(directory, manifest, workbook, frozen)
    training = load_triplets(directory, validation)
    if not torch.cuda.is_available() or not torch.cuda.is_bf16_supported():
        raise RuntimeError("The approved CUDA BF16 pilot requires a compatible local GPU.")
    if results.exists() or checkpoints.exists():
        raise FileExistsError("Preserving existing Phase 4C result or checkpoint directories.")
    results.mkdir(parents=True)
    checkpoints.mkdir(parents=True)
    config = {
        "version": VERSION, "base_model": EMBEDDING_MODEL, "base_revision": EMBEDDING_REVISION,
        "device": DEVICE, "mixed_precision": "BF16 encoder autocast, FP32 parameters, loss and AdamW moments",
        "loss": "Sentence Transformers TripletLoss", "distance_metric": "cosine", "margin": MARGIN,
        "optimizer": "AdamW", "learning_rate": LEARNING_RATE, "weight_decay": WEIGHT_DECAY,
        "betas": [0.9, 0.999], "eps": 1e-8, "fused": False, "foreach": False, "scheduler": None,
        "microbatch_size": MICRO_BATCH, "gradient_accumulation_steps": ACCUMULATE, "max_epochs": EPOCHS,
        "max_sequence_length": MAX_LENGTH, "seed": SEED, "deterministic_algorithms": True,
        "cublas_workspace_config": os.environ["CUBLAS_WORKSPACE_CONFIG"], "qwen_loaded": False,
        "input_order": list(INPUTS), "training_examples": len(training), "unique_training_requests": 40,
        "validation_configuration": frozen["configuration"],
        "training_script_sha256": baseline.digest(Path(__file__)),
        "validation_adapter_sha256": baseline.digest(ROOT / "scripts" / "evaluate_fine_tuned_attractions.py"),
        "started_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    write_json(results / "training_config.json", config)
    write_json(results / "environment_and_integrity.json", {"environment": environment(), "before": before})
    base, _ = model_paths()
    smoke = smoke_test(base, checkpoints / "smoke", training)
    write_json(results / "smoke_test.json", smoke)
    print("CUDA BF16 smoke passed, including checked gradients and checkpoint reload.", flush=True)

    torch.cuda.empty_cache()
    seed_random_state()
    model = load_encoder(base)
    optimizer = new_optimizer(model)
    pristine_hash = parameter_hash(model)
    baseline.require_equal(pristine_hash, smoke["initial_parameter_sha256"], "Fresh pretrained parameters after smoke")
    baseline.require_equal(len(optimizer.state), 0, "Fresh optimizer state after smoke")
    history = {"fresh_pretrained_parameter_sha256": pristine_hash, "random_seed_reset": SEED,
               "optimizer_state_entries_before_training": len(optimizer.state), "epochs": []}
    results_by_epoch = []
    order_generator = random.Random(SEED)
    started = perf_counter()
    for epoch in range(1, EPOCHS + 1):
        sequence = order_generator.sample(training, len(training))
        torch.cuda.reset_peak_memory_stats()
        record = fit_epoch(model, triplet_loss(model), optimizer, sequence)
        record["epoch"] = epoch
        record["parameter_sha256"] = parameter_hash(model)
        record["training_evaluation_float32"], _ = measure_triplets(model, training)
        path = checkpoints / f"epoch-{epoch:02d}"
        record["checkpoint"] = str(path)
        record["checkpoint_sha256"] = save_checkpoint(model, path)
        history["epochs"].append(record)
        write_json(results / "training_history.json", history)
        evaluated = validation.evaluate(path, epoch)
        write_json(results / f"validation_epoch_{epoch:02d}.json", evaluated)
        results_by_epoch.append(evaluated)
        print(f"Epoch {epoch}/{EPOCHS} complete. Training loss {record['mean_loss']:.6f}.", flush=True)
    history["optimizer_training_seconds"] = sum(record["seconds"] for record in history["epochs"])
    history["elapsed_seconds_including_validation"] = perf_counter() - started
    write_json(results / "training_history.json", history)
    comparison = compare_checkpoints(validation.frozen, results_by_epoch)
    write_json(results / "validation_comparison.json", comparison)
    selected = select_checkpoint(comparison, list(range(1, EPOCHS + 1)))
    record = history["epochs"][selected - 1]
    after = input_integrity(directory, workbook, manifest, run_manifest)
    baseline.require_equal(after, before, "Frozen inputs and original model files after training")
    details = baseline.read_json(results / "environment_and_integrity.json")
    details["after"] = after
    details["checksums_match"] = True
    write_json(results / "environment_and_integrity.json", details)
    write_json(results / "selected_checkpoint_manifest.json", {
        "status": "validation_selected", "epoch": selected, "checkpoint": record["checkpoint"],
        "selection_rule": ["Highest raw C validation NDCG@3", "Highest raw C validation Recall@3", "Earlier epoch"],
        "selected_raw_validation_metrics": {
            name: value["mean_by_arm"][f"C{selected}"] for name, value in comparison["macro_metrics"].items()
        },
        "query_ids_by_metric": {name: value["query_ids"] for name, value in comparison["macro_metrics"].items()},
        "checkpoint_sha256": record["checkpoint_sha256"], "parameter_sha256": record["parameter_sha256"],
        "original_parameter_sha256": pristine_hash, "original_encoder_retained": True,
        "frozen_baseline_manifest_sha256": before["input_sha256"]["baseline_run_manifest"],
        "validation_only": True, "final_test_scored": False, "production_integration": False,
    })
    print(f"Selected epoch {selected} on raw validation NDCG@3 and the frozen tie-breaks.", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evaluation-dir", type=Path, default=baseline.EVALUATION)
    parser.add_argument("--results-dir", type=Path, default=baseline.EVALUATION / "phase4c")
    parser.add_argument("--checkpoints-dir", type=Path, default=ROOT / "artifacts" / "models" / "phase4c_minilm_pilot")
    args = parser.parse_args()
    result_path = args.results_dir
    existed = result_path.exists()
    blocker = None
    with warnings.catch_warnings(record=True) as captured:
        warnings.simplefilter("always")
        try:
            run(args.evaluation_dir, result_path, args.checkpoints_dir)
        except (OSError, ValueError, RuntimeError, KeyError, AssertionError) as error:
            blocker = f"{type(error).__name__}: {error}"
        if not existed and result_path.is_dir():
            write_json(result_path / "warnings_and_status.json", {
                "status": "blocked" if blocker else "complete", "blocker": blocker,
                "warnings": [{"category": item.category.__name__, "message": str(item.message),
                              "file": Path(item.filename).name, "line": item.lineno} for item in captured],
            })
    if blocker:
        parser.exit(1, f"Phase 4C stopped: {blocker}\n")


if __name__ == "__main__":
    main()
