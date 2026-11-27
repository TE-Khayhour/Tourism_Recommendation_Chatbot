"""Evaluate pilot checkpoints using the frozen Phase 4B validation procedures."""

from statistics import mean
from time import perf_counter

from sentence_transformers import SentenceTransformer

from scripts import evaluate_attraction_baselines as baseline
from tourism_chatbot.catalogue import load_catalogue


class CheckpointIndex:
    def __init__(self, checkpoint, attractions):
        self.model = SentenceTransformer(str(checkpoint), device="cpu", local_files_only=True)
        self.positions = {place: index for index, place in enumerate(attractions)}
        self.embeddings = self.model.encode(
            [place.search_text for place in attractions], normalize_embeddings=True, show_progress_bar=False,
        )


class ValidationSet:
    def __init__(self, directory, manifest, workbook, frozen_results):
        self.queries = baseline.read_json(directory / "validation_queries.json")
        self.labels, self.label_hash = baseline.load_validation_labels(directory, manifest, self.queries)
        self.frozen = {row["query_id"]: row for row in frozen_results["queries"]}
        self.catalogue = load_catalogue(workbook)
        places = {place.attraction_id: place for place in self.catalogue.attractions}
        self.local = {name: [place for place in places.values() if place.destination == name]
                      for name in self.catalogue.destinations}
        self.pools = {}
        baseline.require_equal([query["query_id"] for query in self.queries], list(self.frozen), "Frozen validation sequence")
        for query in self.queries:
            query_id = query["query_id"]
            frozen_query = self.frozen[query_id]
            baseline.require_equal(query["query_text"], frozen_query["query_text"], f"{query_id} frozen validation request")
            baseline.require_equal(query["candidate_attraction_ids"], frozen_query["candidate_attraction_ids"],
                                   f"{query_id} frozen validation pool")
            expected = sorted(place.attraction_id for place in self.local[query["destination"]])
            self.pools[query_id] = baseline.candidate_places(query, places, expected)

    def evaluate(self, checkpoint, epoch):
        started = perf_counter()
        index = CheckpointIndex(checkpoint, self.catalogue.attractions)
        index_ms = (perf_counter() - started) * 1000
        records = []
        for query in self.queries:
            query_id = query["query_id"]
            # The original evaluator computes its keyword arm as well. Only its
            # semantic routes are retained, under the fine-tuned arm IDs.
            ranking = baseline.rank_query(query, self.pools[query_id], self.local[query["destination"]],
                                          self.catalogue.destinations, index)
            arms = {"C": ranking["B"], "E": ranking["D"]}
            baseline.score_validation(query, arms, self.labels[query_id])
            records.append({"query_id": query_id, "query_text": query["query_text"], "destination": query["destination"],
                            "candidate_attraction_ids": query["candidate_attraction_ids"], "arms": arms})
        return {
            "epoch": epoch, "index_load_and_encode_ms": index_ms, "encoder_dtype": str(index.embeddings.dtype),
            "validation_annotations_sha256": self.label_hash, "queries": records,
            "latency_by_arm": {
                arm: baseline.latency_summary([ms for row in records for ms in row["arms"][arm]["warm_latency_ms"]])
                for arm in ("C", "E")
            },
            "evaluable_query_count_by_arm": {
                arm: {metric: sum(row["arms"][arm]["metrics"][metric] is not None for row in records)
                      for metric in baseline.METRICS}
                for arm in ("C", "E")
            },
        }


def compare_checkpoints(frozen, runs):
    """Intersect evaluable queries across all original arms and trained epochs."""
    rows = {query_id: dict(record["arms"]) for query_id, record in frozen.items()}
    for run in runs:
        baseline.require_equal([row["query_id"] for row in run["queries"]], list(rows), "Validation sequence across epochs")
        for record in run["queries"]:
            rows[record["query_id"]].update({f"{arm}{run['epoch']}": scores for arm, scores in record["arms"].items()})
    arms = list(next(iter(rows.values())))
    metrics = {}
    for metric in baseline.METRICS:
        available = [query_id for query_id, values in rows.items()
                     if all(values[arm]["metrics"][metric] is not None for arm in arms)]
        metrics[metric] = {
            "query_ids": available, "evaluable_query_count": len(available),
            "mean_by_arm": {arm: mean(rows[query_id][arm]["metrics"][metric] for query_id in available)
                            if available else None for arm in arms},
        }
    return {
        "macro_metrics": metrics,
        "top3_judgment_coverage": {
            arm: baseline.coverage(sum(values[arm]["top3_judgment_coverage"]["judged"] for values in rows.values()),
                                   sum(values[arm]["top3_judgment_coverage"]["total"] for values in rows.values()))
            for arm in arms
        },
    }


def select_checkpoint(comparison, epochs):
    ndcg = comparison["macro_metrics"]["ndcg_at_3"]["mean_by_arm"]
    recall = comparison["macro_metrics"]["recall_at_3"]["mean_by_arm"]
    if any(ndcg[f"C{epoch}"] is None or recall[f"C{epoch}"] is None for epoch in epochs):
        raise ValueError("The validation pools cannot support the predefined checkpoint selection metrics.")
    return max(epochs, key=lambda epoch: (ndcg[f"C{epoch}"], recall[f"C{epoch}"], -epoch))
