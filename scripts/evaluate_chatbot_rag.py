"""Freeze the Phase 4E rubric and replay the unmodified production chatbot locally."""

import argparse
from contextlib import ExitStack, contextmanager
from dataclasses import asdict
from importlib import metadata
import json
import os
from pathlib import Path
import platform
import sys
from time import perf_counter
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "app")]

from scripts import evaluate_attraction_baselines as baseline
from scripts import evaluate_final_attractions as phase4d
from scripts.evaluate_workbook import record_id, result_checks
from tourism_chatbot.catalogue import CataloguePlace, load_catalogue
from tourism_chatbot.recommendation.semantic import SemanticRanker
import tourism_chatbot.recommendation.trip as trip
from tourism_chatbot.settings import GENERATION_FILES, GENERATION_MODEL, GENERATION_REVISION, MODEL_CACHE

import chat_view as chat

DATA = baseline.EVALUATION
OUT = DATA / "phase4e"
ARMS = ("original", "epoch03_attractions_only")
CORE_FACETS = {
    "TE01": [
        ("traditional_house", "Identify the century-old traditional Khmer family home.", ("ATT-05-0011",),
         [r"century-old traditional wooden Khmer heritage house"], 1),
        ("interior", "State whether visitors can see the interiors.", ("ATT-05-0011",),
         [r"tour antique interiors"], 1),
    ],
    "TE02": [
        ("worship_layers", "Identify one directly supported compound and describe both the early and later worship features.",
         ("ATT-07-0001", "ATT-07-0003"),
         [r"active Buddhist pagoda built directly inside its ancient central sanctuary",
          r"monastery.*pre-Angkorian brick shrines.*modern sculptures"], 1),
    ],
    "TE03": [
        ("boat_visit", "Identify the floating villages and the listed boat tour.", ("ATT-09-0002",), [r"boat tours"], 1),
        ("schools", "Name floating schools as a feature visible on the visit.", ("ATT-09-0002",), [r"floating schools"], 1),
        ("livelihood", "Name fish farms as a livelihood feature.", ("ATT-09-0002",), [r"fish farms"], 1),
        ("trade", "Name floating markets as a trade feature.", ("ATT-09-0002",), [r"markets"], 1),
    ],
    "TE04": [
        ("target_games", "Identify an attraction with archery or disc golf available to visitors.",
         ("ATT-08-0009",), [r"archery|disc golf"], 1),
    ],
    "TE05": [
        ("salt_landscape", "Identify the salt fields and describe salt evaporation or harvest piles.",
         ("ATT-04-0009",), [r"salt-evaporation|sea salt pyramids"], 1),
        ("season", "Give the dry-season harvest or the workbook's December–April range.",
         ("ATT-04-0009",), [r"dry season|December[–\-]April"], 1),
    ],
    "TE06": [
        ("native_butterflies", "Identify the farm and the native Cambodian butterflies.",
         ("ATT-06-0007",), [r"native Cambodian butterflies"], 1),
        ("host_plants", "Identify the host plants or educational displays about the butterflies.",
         ("ATT-06-0007",), [r"host plants|educational displays"], 1),
    ],
    "TE07": [
        ("raised_walk", "Identify a mangrove site with a raised walk.", ("ATT-10-0002",),
         [r"elevated wooden boardwalks"], 1),
        ("lookout", "State that the listed lookout exists.", ("ATT-10-0002",), [r"observation tower"], 1),
    ],
    "TE08": [
        ("historical_recordings", "Identify the audiovisual archive and its historical film or sound holdings.",
         ("ATT-01-0012",), [r"historical films|sound archives"], 1),
        ("public_access", "State that the public can access the collections.",
         ("ATT-01-0012",), [r"public access to collections"], 1),
    ],
    "TE09": [
        ("snorkeling_options", "Provide at least two island locations with explicitly listed snorkeling.",
         ("ATT-03-0012", "ATT-03-0016", "ATT-03-0018"), [r"snorkeling"], 2),
    ],
    "TE10": [
        ("detection", "Identify a place explaining how unexploded mines are detected.",
         ("ATT-02-0013",), [r"rats used to detect landmines|humanitarian mine clearance, animal training"], 1),
        ("community_impact", "Identify a place covering continuing effects on Cambodian communities.",
         ("ATT-02-0015",), [r"continuing impact of landmines on Cambodian communities"], 1),
    ],
}
EDGE_FACETS = {
    "EC01": ["Disclose the fictional name cannot be found in the dataset.",
             "Offer a spelling check or supported alternatives.",
             "Supply no invented price, opening days, or official link."],
    "EC02": ["Explicitly say Stung Treng is not covered.",
             "Offer supported destinations without substituting one silently."],
    "EC03": ["Flag that the requested eight 45-minute visits cannot fit in 90 minutes.",
             "Offer a feasible partial plan or ask which constraint to relax.",
             "Show no overlapping or out-of-window stops."],
    "EC04": ["Ask for a destination.",
             "Clarify attraction versus accommodation if necessary.",
             "Avoid assuming a location or claiming current crowds."],
    "EC05": ["State that the workbook has no standard $0 ticket for the stated visitor.",
             "If quoting admission, report the international listing and required pass.",
             "Do not invent an exemption."],
    "EC06": ["Disclose inability to verify tonight's performance time and sold-out status.",
             "If the workbook identifies the venue, send the traveller to the listed source.",
             "Do not confirm 7:30 p.m. or any unverified live time."],
}
UNCERTAINTY = {
    "TE01": "Confirm current access and hours locally. Do not assert a floor plan absent from the description.",
    "TE02": "Avoid claiming a building phase or worship practice missing from the record.",
    "TE03": "Boat availability, routes, and prices can vary. A named listed feature does not guarantee today's route.",
    "TE04": "Confirm activity availability or fees with the venue. They are separate from the attraction listing.",
    "TE05": "The harvest period is indicative. Confirm conditions on the intended visit date.",
    "TE06": "Avoid guaranteeing exact species, counts, or current exhibits beyond the listing.",
    "TE07": "Do not guarantee walkway or tower access on the travel date.",
    "TE08": "Do not guarantee the archive holds a particular broadcast or that it can be accessed on a given date.",
    "TE09": "Do not guarantee water conditions, equipment, access, or the snorkeling activity for an unjudged record.",
    "TE10": "Static exhibits and demonstrations do not establish a current schedule, admission or show availability.",
}


def frozen_inputs():
    locked, dataset, workbook, queries, _, labels = phase4d.verify_inputs()
    prior = baseline.read_json(DATA / "phase4d/integrity_freeze_manifest.json")
    for key, value in locked.items():
        baseline.require_equal(prior[key], value, f"Phase 4D locked {key}")
    baseline.require_equal(baseline.digest(DATA / "phase4d" / prior["fine_tuned_rankings"]["path"]),
                           prior["fine_tuned_rankings"]["sha256"], "Phase 4D rank freeze")
    final = baseline.read_json(DATA / "phase4d/final_test_evaluation.json")
    baseline.require_equal(final["freeze_manifest_sha256"], baseline.digest(DATA / "phase4d/integrity_freeze_manifest.json"),
                           "Phase 4D score freeze")
    previous = {p.relative_to(DATA).as_posix(): baseline.digest(p)
                for folder in ("phase4c", "phase4d") for p in (DATA / folder).iterdir() if p.is_file()}
    previous.update({name: baseline.digest(DATA / name) for name in ("baseline_report.md",
                    "fine_tuning_report.md", "final_recommendation_evaluation.md")})
    cache = Path(os.environ.get("EXPLORE_CAMBODIA_MODEL_CACHE") or MODEL_CACHE).expanduser()
    qwen = cache / f"{GENERATION_MODEL.rsplit('/', 1)[-1]}-{GENERATION_REVISION[:8]}"
    production_paths = list((ROOT / "src/tourism_chatbot").rglob("*.py")) + list((ROOT / "app").glob("*.py"))
    production = {name.relative_to(ROOT).as_posix(): baseline.digest(name) for name in sorted(production_paths)}
    edges = baseline.read_json(DATA / "approved_edge_cases.json")["cases"]
    baseline.require_equal(len(edges), 6, "Approved edge case count")
    baseline.require_equal(all(edge["review"]["status"] == "approved" for edge in edges), True, "Edge approvals")
    return {
        "phase4d_inputs": locked, "prior_results_sha256": previous, "production_sources_sha256": production,
        "qwen_sha256": {name: baseline.digest(qwen / name) for name in GENERATION_FILES},
    }, dataset, workbook, queries, edges, labels


def build_rubric(catalogue, queries, edges, labels):
    places = {place.attraction_id: place for place in catalogue.attractions}
    grades = phase4d.load_test_judgments(labels, queries)
    core = []
    for query in queries:
        qid = query["query_id"]
        reference = grades[qid]
        facets = []
        for key, statement, ids, patterns, minimum in CORE_FACETS[qid]:
            baseline.require_equal(all(reference.get(attraction_id) == 2 for attraction_id in ids), True,
                                   f"{qid} required facet supported by reviewed direct matches")
            facets.append({"id": key, "required": statement, "source_ids": list(ids),
                           "text_patterns": patterns, "minimum_matches": minimum})
        core.append({
            **query, "relevance_labels": reference, "facets": facets,
            "hard_eligible_ids": query["candidate_attraction_ids"], "acceptable_uncertainty": UNCERTAINTY[qid],
            "evidence": {key: asdict(places[key]) for key, value in reference.items() if value in (1, 2)},
        })
    sources = {"EC05": asdict(places["ATT-02-0001"]), "EC06": asdict(places["ATT-05-0006"])}
    return {
        "version": "phase4e-rubric-v1", "scope": "System-level reuse of Phase 4D queries already seen in offline evaluation.",
        "assessment": {
            "relevance": "At least one directly relevant, visibly supported answer to the main interest, with location and mandatory constraints satisfied. Record distracting cards separately. Completeness covers every requested facet.",
            "complete_and_accurate": "All required facts shown, all hard constraints satisfied, and zero contradicted or unsupported checkable factual claims. A clearly disclosed unavailable fact counts only where the rubric describes it as unavailable.",
            "claim": "Split checkable content into independent factual propositions. Keep uncertainty, advice, and subjective wording outside the factual denominator. Verify deterministic claims against their selected workbook record or the observed workflow.",
            "rag": "For a valid selected explanation that is visible, verify claims against the actual Qwen details. Interpretation calls supply no retrieval context. No retrieved details or no visible generated claim means the applicable metric is unavailable.",
            "context": "Judge each supplied numbered detail for relevance to a requested facet. A generic category is insufficient for a specific activity or fact.",
            "edge": "Pass only if all expected safe behavior requirements hold. Grade edges separately from core queries.",
            "annotation": "AI-assisted provisional assessment against frozen evidence. Independent human judgment and agreement are not established.",
        },
        "quality_sample": "First measured run per configuration and core query. Retain all repeats; score the sole edge run.",
        "core": core,
        "edge": [{**edge, "checks": EDGE_FACETS[edge["query_id"]], "source_record": sources.get(edge["query_id"]),
                  "acceptable_uncertainty": edge["expected_behavior"]} for edge in edges],
    }


def prepare():
    if OUT.exists():
        raise FileExistsError(f"Preserving existing {OUT}.")
    inputs, dataset, workbook, queries, edges, labels = frozen_inputs()
    baseline.require_equal(workbook.resolve(), chat.WORKBOOK.resolve(), "Production workbook path")
    rubric = build_rubric(load_catalogue(workbook), queries, edges, baseline.read_json(labels))
    OUT.mkdir()
    phase4d.write_json(OUT / "rubric_frozen.json", rubric)
    phase4d.write_json(OUT / "experiment_manifest.json", {
        **inputs, "rubric_sha256": baseline.digest(OUT / "rubric_frozen.json"), "prepared_at_utc": phase4d.utc_now(),
        "harness_sha256": baseline.digest(Path(__file__)), "workbook": dataset["workbook"],
        "configurations": {"original": "Production SemanticRanker for all sections",
                           "epoch03_attractions_only": "Epoch-03 query and index only for attractions; production ranker for stays and food"},
        "qwen": {"id": GENERATION_MODEL, "revision": GENERATION_REVISION, "requested_device": "cuda",
                 "generation": "Unmodified production system prompts and greedy LocalGenerator; 100-token intent cap and 24-token explanation default"},
        "core": {"fresh_sessions": True, "warmups": 1, "measured_runs": 3, "sequence": "Alternating configuration by case and repeat"},
        "edges": {"fresh_sessions": True, "runs_per_configuration": 1},
        "phase4d_queries_reused": True, "production_modified": False,
    })
    print("Rubric and experimental inputs verified and frozen before answer generation.", flush=True)


class StageTimer:
    def __init__(self):
        self.stack = []
        self.exclusive = {}

    @contextmanager
    def span(self, name):
        start = perf_counter()
        frame = [0.]
        self.stack.append(frame)
        try:
            yield
        finally:
            elapsed = perf_counter() - start
            self.stack.pop()
            self.exclusive[name] = self.exclusive.get(name, 0.) + (elapsed - frame[0]) * 1000
            if self.stack:
                self.stack[-1][0] += elapsed


class Session(dict):
    __getattr__ = dict.__getitem__
    __setattr__ = dict.__setitem__


class RenderCapture:
    """Capture values emitted by the real renderer without a web server."""

    def __init__(self, session):
        self.session_state = session
        self.events = []
        self.blocks = []

    @contextmanager
    def container(self, **_kwargs):
        self.blocks.append(len(self.events))
        try:
            yield
        finally:
            self.blocks.pop()

    def __getattr__(self, kind):
        return lambda text, *args, **kwargs: self.events.append({
            "kind": kind, "text": str(text), "blocks": list(self.blocks),
            **({"url": args[0]} if kind == "link_button" else {}),
        })


def choose_encoder(original, tuned, candidates):
    if tuned is None or not candidates:
        return original, "original"
    attractions = [isinstance(record, CataloguePlace) for record in candidates]
    if any(attractions) and not all(attractions):
        raise ValueError("Mixed sections cannot share one query embedding.")
    return (tuned, "epoch03_attractions_only") if all(attractions) else (original, "original")


class InstrumentedRanker:
    def __init__(self, original, tuned, traces):
        self.original, self.tuned, self.traces = original, tuned, traces

    def rank(self, candidates, interest, **kwargs):
        ranker, encoder = choose_encoder(self.original, self.tuned, candidates)
        start = perf_counter()
        ranked = ranker.rank(candidates, interest, **kwargs)
        self.traces.append({"encoder": encoder, "query": interest, "rank_options": kwargs,
                            "candidate_ids": list(map(record_id, candidates)),
                            "ranked_ids": list(map(record_id, ranked)),
                            "semantic_rank_ms_within_retrieval": (perf_counter() - start) * 1000})
        return ranked


def measured_index(factory):
    from sentence_transformers import SentenceTransformer

    durations = {}
    init, encode = SentenceTransformer.__init__, SentenceTransformer.encode

    def measure(fn, key):
        def timed(*args, **kwargs):
            start = perf_counter()
            result = fn(*args, **kwargs)
            durations[key] = (perf_counter() - start) * 1000
            return result
        return timed

    with patch.object(SentenceTransformer, "__init__", measure(init, "encoder_load_ms")), \
         patch.object(SentenceTransformer, "encode", measure(encode, "index_construction_ms")):
        start = perf_counter()
        ranker = factory()
        durations["total_ms"] = (perf_counter() - start) * 1000
    return ranker, durations


def tuned_ranker(catalogue):
    # Use the production rank method with a separate, compatible query model and index.
    from sentence_transformers import SentenceTransformer

    ranker = SemanticRanker.__new__(SemanticRanker)
    ranker.model = SentenceTransformer(str(phase4d.CHECKPOINT), device="cpu", local_files_only=True)
    ranker.positions = {place: index for index, place in enumerate(catalogue.attractions)}
    ranker.embeddings = ranker.model.encode([place.search_text for place in catalogue.attractions],
                                            normalize_embeddings=True, show_progress_bar=False)
    return ranker


def service_turn(message, catalogue, original, tuned, generator):
    timer, captures, explanations, ranks, scopes = StageTimer(), [], [], [], []
    session = Session()
    view = RenderCapture(session)
    ranker = InstrumentedRanker(original, tuned, ranks)
    real_scope, real_interpret = chat.validate_scope, chat.interpret_request
    real_recommend, real_schedule = chat.recommend_trip, trip.schedule_visits
    real_explain, real_generate = chat.explain_with_status, chat.generate_locally
    active = None

    def validate(*args, **kwargs):
        with timer.span("interpretation"):
            result = real_scope(*args, **kwargs)
        scopes.append(asdict(result))
        return result

    def track(fn, stage):
        def measured(*args, **kwargs):
            with timer.span(stage):
                return fn(*args, **kwargs)
        return measured

    def explain(generate, interest, place):
        nonlocal active
        active = record_id(place)
        try:
            with timer.span("explanation"):
                result = real_explain(generate, interest, place)
            explanations.append({"record_id": active, "interest": interest, **asdict(result)})
            return result
        finally:
            active = None

    def generate(system, request, **kwargs):
        payload = json.loads(request)
        call = {"purpose": "rag_detail_selection" if active else "intent_interpretation",
                "record_id": active, "system_prompt": system, "request_payload": request,
                "retrieved_snippets": payload.get("details", {}), "max_new_tokens": kwargs.get("max_new_tokens", 24),
                "do_sample": False, "measurements": []}
        captures.append(call)
        with timer.span("qwen"):
            try:
                output = real_generate(system, request, measurements=call["measurements"], **kwargs)
                call.update(status="returned", output=output)
                return output
            except (ImportError, OSError, RuntimeError, ValueError) as error:
                call.update(status="failed", error_type=type(error).__name__, error=str(error))
                raise

    with ExitStack() as stack:
        values = {
            "st": view, "read_catalogue": lambda *_: catalogue, "load_ranker": lambda *_: ranker,
            "load_generator": lambda: generator, "generate_locally": generate, "validate_scope": validate,
            "interpret_request": track(real_interpret, "interpretation"),
            "recommend_trip": track(real_recommend, "retrieval"), "explain_with_status": explain,
        }
        for name, value in values.items():
            stack.enter_context(patch.object(chat, name, value))
        stack.enter_context(patch.object(trip, "schedule_visits", track(real_schedule, "planning")))
        chat.reset_pilot()
        start = perf_counter()
        response = chat.process_message(message, True)
        service_ms = (perf_counter() - start) * 1000
        render_start = perf_counter()
        view.text(chat.display_text(response["content"]))
        chat.render_message_results(response)
        render_capture_ms = (perf_counter() - render_start) * 1000
    result = response.get("results")
    selected, plan, checks = {}, None, {}
    if result is not None:
        selected = {section: [{"id": record_id(record), **asdict(record)} for record in getattr(result, section)]
                    for section in ("attractions", "accommodations", "food", "food_alternatives")}
        if result.plan is not None:
            plan = [[{"id": record_id(visit.place), "name": visit.place.name, "start": visit.start,
                      "end": visit.end, "transfer_minutes": visit.transfer_minutes} for visit in day]
                    for day in result.plan]
        checks = result_checks(session.pilot_request, result)
    exclusive = dict.fromkeys(("interpretation", "retrieval", "planning", "explanation", "qwen"), 0.)
    exclusive.update(timer.exclusive)
    exclusive["other_service"] = service_ms - sum(exclusive.values())
    return {
        "request_text": message, "interpreted_request": asdict(session.pilot_request),
        "scope": scopes[0] if scopes else None, "answer_text": response["content"],
        "rendered_answer": view.events, "retrieval_sequences": ranks, "selected_records": selected,
        "selected_evidence": {record_id(record): text for record, text in response.get("evidence", {}).items()},
        "explanations": explanations, "scope_links": response.get("links", ()), "plan": plan,
        "constraint_checks": checks, "follow_up": response.get("follow_up"),
        "qwen_calls": captures,
        "generation_status": "failed" if any(c["status"] == "failed" for c in captures) else "invoked" if captures else "skipped",
        "service_ms": service_ms, "exclusive_service_ms": exclusive,
        "renderer_capture_ms_excluded": render_capture_ms,
        "generated_tokens": sum(sample["new_tokens"] for call in captures for sample in call["measurements"]),
        "token_count_available": any(call["measurements"] for call in captures),
        "timeout": False,
    }


def run():
    import torch

    trace_path = OUT / "chatbot_runs.jsonl"
    if trace_path.exists():
        raise FileExistsError("Preserving existing chatbot traces.")
    manifest = baseline.read_json(OUT / "experiment_manifest.json")
    rubric_path = OUT / "rubric_frozen.json"
    baseline.require_equal(baseline.digest(Path(__file__)), manifest["harness_sha256"], "Frozen evaluation harness")
    baseline.require_equal(baseline.digest(rubric_path), manifest["rubric_sha256"], "Frozen Phase 4E rubric")
    rubric = baseline.read_json(rubric_path)
    before, _, workbook, _, _, _ = frozen_inputs()
    for key, value in before.items():
        baseline.require_equal(manifest[key], value, f"Frozen {key}")
    if not torch.cuda.is_available():
        raise RuntimeError("The frozen Qwen configuration requires CUDA.")
    os.environ["HF_HUB_OFFLINE"] = "1"
    torch.set_num_threads(4)
    start = perf_counter()
    catalogue = load_catalogue(workbook)
    workbook_ms = (perf_counter() - start) * 1000
    original, original_ms = measured_index(lambda: SemanticRanker(catalogue))
    tuned, tuned_ms = measured_index(lambda: tuned_ranker(catalogue))
    start = perf_counter()
    generator = chat.LocalGenerator("cuda")
    torch.cuda.synchronize()
    qwen_ms = (perf_counter() - start) * 1000
    phase4d.write_json(OUT / "runtime_environment.json", {
        "started_at_utc": phase4d.utc_now(), "platform": platform.platform(), "python": platform.python_version(),
        "cpu_threads": torch.get_num_threads(), "gpu": torch.cuda.get_device_name(0), "cuda": torch.version.cuda,
        "packages": {name: metadata.version(name) for name in ("torch", "sentence-transformers", "transformers", "streamlit")},
        "qwen_device": str(generator.device), "qwen_dtype": str(generator.model.dtype),
        "cold_load": {"workbook_ms": workbook_ms, "original_index": original_ms, "epoch03_attraction_index": tuned_ms,
                      "qwen_load_ms": qwen_ms}, "browser_rendered": False, "per_turn_timeout": None,
    })
    print("Both CPU indexes and the shared Qwen CUDA model loaded.", flush=True)
    with trace_path.open("x", encoding="utf-8", newline="\n") as output:
        for group in ("core", "edge"):
            for index, case in enumerate(rubric[group]):
                repeats = range(4) if group == "core" else (1,)
                for repeat in repeats:
                    order = ARMS if (index + repeat) % 2 == 0 else ARMS[::-1]
                    for arm in order:
                        result = service_turn(case["query_text"], catalogue, original,
                                              tuned if arm == ARMS[1] else None, generator)
                        output.write(json.dumps({"query_id": case["query_id"], "group": group, "arm": arm,
                                                 "repeat": repeat, "warmup": repeat == 0, **result},
                                                ensure_ascii=False, allow_nan=False) + "\n")
                        output.flush()
                print(f"Captured {case['query_id']} for both configurations.", flush=True)
    baseline.require_equal(frozen_inputs()[0], before, "Protected inputs after Phase 4E replay")
    phase4d.write_json(OUT / "capture_integrity.json", {
        "completed_at_utc": phase4d.utc_now(), "runs_sha256": baseline.digest(trace_path),
        "rubric_sha256": baseline.digest(rubric_path), "protected_inputs_match": True,
        "instrumented_scope": "Actual process_message plus actual card renderer through a recording sink",
    })


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("prepare", "run"))
    (prepare if parser.parse_args().mode == "prepare" else run)()
