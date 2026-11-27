"""Capture the local Phase 4F recovery checkpoint and production response traces."""

import argparse
from contextlib import nullcontext
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from time import perf_counter
from unittest.mock import patch
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "evaluation"
OUT = DATA / "phase4f"
sys.path[:0] = [str(ROOT), str(ROOT / "src"), str(ROOT / "app")]


def digest(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def write_json(path, data):
    with path.open("x", encoding="utf-8", newline="\n") as output:
        json.dump(data, output, indent=2, ensure_ascii=False)
        output.write("\n")


def checkpoint():
    from tourism_chatbot.catalogue import WORKBOOK
    from tourism_chatbot.settings import (
        EMBEDDING_FILES, EMBEDDING_MODEL, EMBEDDING_REVISION, GENERATION_FILES, GENERATION_MODEL,
        GENERATION_REVISION, MODEL_CACHE,
    )

    OUT.mkdir(exist_ok=True)
    manifest = json.loads((DATA / "phase4e/experiment_manifest.json").read_text(encoding="utf-8"))
    if digest(WORKBOOK) != manifest["phase4d_inputs"]["workbook_sha256"]:
        raise ValueError("The active workbook checksum differs from the frozen experiment.")
    paths = [WORKBOOK, ROOT / "data/fine_tuning_preparation.md"]
    paths.extend(path for path in DATA.rglob("*") if path.is_file() and OUT not in path.parents)
    selection = manifest["phase4d_inputs"]["selection"]
    paths.extend(ROOT / selection["path"] / name for name in selection["file_sha256"])
    cache = Path(os.environ.get("EXPLORE_CAMBODIA_MODEL_CACHE") or MODEL_CACHE)
    for model, revision, names in (
        (EMBEDDING_MODEL, EMBEDDING_REVISION, EMBEDDING_FILES),
        (GENERATION_MODEL, GENERATION_REVISION, GENERATION_FILES),
    ):
        snapshot = cache / f"{model.rsplit('/', 1)[-1]}-{revision[:8]}"
        paths.extend(snapshot / name for name in names)
    protected = {str(path): digest(path) for path in sorted(set(paths))}
    for name, checksum in selection["file_sha256"].items():
        if protected[str(ROOT / selection["path"] / name)] != checksum:
            raise ValueError(f"Locked checkpoint checksum differs for {name}.")
    original = cache / f"{EMBEDDING_MODEL.rsplit('/', 1)[-1]}-{EMBEDDING_REVISION[:8]}"
    for name, checksum in manifest["phase4d_inputs"]["original_encoder"]["local_snapshot_sha256"].items():
        if protected[str(original / name)] != checksum:
            raise ValueError(f"Original snapshot checksum differs for {name}.")
    files = subprocess.check_output(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                                    cwd=ROOT).decode("utf-8").split("\0")
    files = sorted({name for name in files if name and (ROOT / name).is_file()
                    and (Path(name).name == ".env.example" or not Path(name).name.startswith(".env"))})
    archive = OUT / "recovery_checkpoint.zip"
    checksums = {name: digest(ROOT / name) for name in files}
    with ZipFile(archive, "x", compression=ZIP_DEFLATED) as saved:
        for name in files:
            saved.write(ROOT / name, name)
    with ZipFile(archive) as saved:
        if saved.testzip() or any(hashlib.sha256(saved.read(name)).hexdigest() != checksum
                                 for name, checksum in checksums.items()):
            raise ValueError("Recovery archive verification failed.")
    write_json(OUT / "recovery_checkpoint.json", {
        "created": datetime.now().astimezone().isoformat(), "head": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        "archive_sha256": digest(archive), "working_tree_files": checksums,
        "protected_in_place": protected,
    })
    print(f"Verified recovery archive with {len(files)} files and {len(protected)} protected files in place.")


def verify():
    checkpoint = json.loads((OUT / "recovery_checkpoint.json").read_text(encoding="utf-8"))
    protected = checkpoint["protected_in_place"]
    finalized_report = str(DATA / "rag_evaluation_report.md")
    original_report = OUT / "phase4e_report_before_manual_review.md"
    changed = [path for path, value in protected.items() if path != finalized_report and digest(Path(path)) != value]
    review = json.loads((OUT / "phase4e_manual_review_verification.json").read_text(encoding="utf-8"))
    review_sources_ok = all(digest(DATA / "phase4e" / name) == checksum for name, checksum in review["sha256"].items())
    archived_report_ok = digest(original_report) == protected[finalized_report]
    archive_ok = digest(OUT / "recovery_checkpoint.zip") == checkpoint["archive_sha256"]
    evaluation_paths = (
        "scripts/evaluate_attraction_baselines.py", "scripts/evaluate_final_attractions.py",
        "scripts/evaluate_fine_tuned_attractions.py", "scripts/evaluate_chatbot_rag.py",
        "scripts/grade_chatbot_rag.py", "scripts/evaluate_workbook.py", "src/tourism_chatbot/settings.py",
    )
    preserved = {name: digest(ROOT / name) == checkpoint["working_tree_files"][name]
                 for name in evaluation_paths}
    output = {path.name: digest(path) for path in sorted(OUT.iterdir())
              if path.is_file() and path.name != "integrity_manifest.json"}
    write_json(OUT / "integrity_manifest.json", {
        "protected_files_verified_in_place": len(protected) - len(changed) - 1, "changed_protected_files": changed,
        "authorized_phase4e_report_update": {
            "archived_original_sha256": digest(original_report), "archived_copy_matches": archived_report_ok,
            "final_report_sha256": digest(Path(finalized_report)), "review_inputs_match": review_sources_ok,
        },
        "recovery_archive_verified": archive_ok, "preserved_evaluators_and_model_settings": preserved,
        "phase4f_files_sha256": output, "main_report_sha256": digest(DATA / "reliability_improvement_report.md"),
    })
    if changed or not all((archive_ok, archived_report_ok, review_sources_ok, *preserved.values())):
        raise ValueError("Protected state changed.")


def capture(mode, output_dir=OUT):
    import torch
    from scripts import evaluate_chatbot_rag as prior

    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    torch.set_num_threads(4)
    catalogue = prior.load_catalogue(prior.chat.WORKBOOK)
    original, original_index_ms = prior.measured_index(lambda: prior.SemanticRanker(catalogue))
    started = perf_counter()
    generator = prior.chat.LocalGenerator("cuda")
    torch.cuda.synchronize()
    qwen_load_ms = (perf_counter() - started) * 1000
    supplement_path = OUT / "supplementary_cases_frozen.json"
    supplement = json.loads(supplement_path.read_text(encoding="utf-8"))
    if (OUT / "supplementary_cases.sha256").read_text(encoding="ascii").strip() != digest(supplement_path):
        raise ValueError("Frozen supplementary rubric checksum differs.")
    rubric = json.loads((DATA / "phase4e/rubric_frozen.json").read_text(encoding="utf-8"))
    groups = {"supplementary": supplement["cases"]}
    if mode == "improved":
        groups = {"core": rubric["core"], "edge": rubric["edge"], **groups}
    write_json(output_dir / f"{mode}_environment.json", {
        "time": datetime.now().astimezone().isoformat(), "python": sys.version, "torch": torch.__version__,
        "device": torch.cuda.get_device_name(), "cuda": torch.version.cuda, "cpu_threads": torch.get_num_threads(),
        "qwen_dtype": str(generator.model.dtype), "qwen_load_ms": qwen_load_ms,
        "original_index": original_index_ms, "supplementary_rubric_sha256": digest(supplement_path),
        "production_files": {name: digest(ROOT / name) for name in (
            "app/chat_view.py", "src/tourism_chatbot/chatbot/scope.py", "src/tourism_chatbot/chatbot/engine.py",
            "src/tourism_chatbot/chatbot/explanations.py", "src/tourism_chatbot/recommendation/itinerary.py",
            "src/tourism_chatbot/chatbot/intent.py", "src/tourism_chatbot/recommendation/activities.py",
            "src/tourism_chatbot/recommendation/trip.py",
        )},
    })
    with (output_dir / f"{mode}_traces.jsonl").open("x", encoding="utf-8", newline="\n") as output:
        for group, cases in groups.items():
            for case in cases:
                messages = case.get("turns") or [case["query_text"]]
                for repeat in (range(4) if group == "core" else range(2) if group == "supplementary" else (1,)):
                    session = prior.Session()
                    with patch.object(prior, "Session", return_value=session):
                        for index, message in enumerate(messages, 1):
                            # service_turn normally starts a fresh session. Preserve preference state within this dialogue.
                            reset = patch.object(prior.chat, "reset_pilot", lambda: None) if index > 1 else nullcontext()
                            with reset:
                                run = prior.service_turn(message, catalogue, original, None, generator)
                            output.write(json.dumps({
                                "query_id": case["query_id"], "group": group, "arm": "original", "repeat": repeat,
                                "warmup": repeat == 0, "turn": index, **run,
                            }, ensure_ascii=False, allow_nan=False) + "\n")
                            output.flush()
                print(f"{mode} {case['query_id']}", flush=True)


def verify_app():
    from dataclasses import asdict
    from streamlit.testing.v1 import AppTest
    from tourism_chatbot.recommendation.itinerary import visit_window
    from tourism_chatbot.settings import EMBEDDING_MODEL, EMBEDDING_REVISION, GENERATION_MODEL, GENERATION_REVISION

    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["EXPLORE_CAMBODIA_QWEN_DEVICE"] = "cuda"
    app = AppTest.from_file(str(ROOT / "app/main.py")).run(timeout=60)
    assert not app.exception and app.sidebar.checkbox(key="use_local_qwen").value
    turns = []

    def submit(text):
        app.chat_input[0].set_value(text).run(timeout=120)
        assert not app.exception, app.exception
        request = app.session_state["pilot_request"]
        response = app.session_state["pilot_messages"][-1]
        links = [(item.proto.label, item.proto.url) for item in app.chat_message[-1].get("link_button")]
        result = response.get("results")
        turns.append({
            "user": text, "visible_reply": app.chat_message[-1].get("text")[0].value,
            "links": links, "request": asdict(request),
            "selected": {section: [record.name for record in getattr(result, section)]
                         for section in ("attractions", "accommodations", "food")} if result else {},
            "admission_totals": result.admission_totals if result else {},
            "plan": [[(visit.place.name, visit.start, visit.end) for visit in day]
                     for day in result.plan] if result and result.plan else None,
        })
        return request, result, links

    request, result, links = submit("Recommend three historical attractions in Siem Reap.")
    assert request.destination == "Siem Reap" and result.attractions and links
    request, result, _ = submit("I’m an international visitor and my total admission budget is $40.")
    assert request.visitor == "foreign" and request.searches["attractions"].budget == 40
    assert result.attractions and result.admission_totals["foreign"] <= 40
    request, result, links = submit("I only have four hours to explore.")
    assert request.available_minutes == 240 and result.plan and links
    start, end = visit_window(request)
    assert all(start <= visit.start < visit.end <= end for day in result.plan for visit in day)
    assert result.admission_totals["foreign"] <= 40
    request, result, links = submit("Find a riverside hotel in Kampot under $80 per room.")
    assert request.destination == "Kampot" and result.accommodations and links
    assert all(record.max_price_usd < 80 for record in result.accommodations)
    request, result, links = submit("Find a vegan lunch in Kampot.")
    assert request.destination == "Kampot" and result.food and links
    assert all(record.vegan_friendly and "lunch" in record.meals.casefold() for record in result.food)
    request, result, links = submit("When does the National Museum of Cambodia close?")
    assert result is None and ("View source", "https://www.nmc.gov.kh/index.php/pages/museum-admission") in links
    app.sidebar.button[0].click().run()
    assert not app.exception and not app.chat_message
    assert app.session_state["pilot_request"].destination is None and not app.session_state["pilot_messages"]
    write_json(OUT / "streamlit_workflows.json", {
        "entry_point": "app/main.py", "surface": "Streamlit AppTest", "real_model_loaders": True,
        "encoder": [EMBEDDING_MODEL, EMBEDDING_REVISION], "qwen": [GENERATION_MODEL, GENERATION_REVISION],
        "reset_cleared_history_and_destinations": True, "turns": turns,
    })
    print(f"{len(turns)} application workflow turns and reset passed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("checkpoint", "baseline", "improved", "app", "verify"))
    parser.add_argument("--output-dir", type=Path, default=OUT, help="Existing output directory for a separate replay.")
    args = parser.parse_args()
    if args.mode in ("baseline", "improved"):
        capture(args.mode, args.output_dir)
    else:
        {"checkpoint": checkpoint, "app": verify_app, "verify": verify}[args.mode]()
