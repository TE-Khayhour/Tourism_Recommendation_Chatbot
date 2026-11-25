"""Index and rank the pilot catalogue with local Sentence-BERT embeddings."""

from collections import Counter
import math
import re
from collections.abc import Sequence
from typing import TypeVar

from tourism_chatbot.catalogue import Accommodation, Catalogue, CataloguePlace, FoodPlace
from tourism_chatbot.settings import EMBEDDING_FILES, EMBEDDING_MODEL, EMBEDDING_REVISION, model_directory


def matches_kind(place: CataloguePlace, kind: str) -> bool:
    if not kind:
        return True
    terms = r"temples?|wat|pagodas?|prasat" if kind in {"temple", "pagoda"} else re.escape(kind) + "s?"
    label = f"{place.name} {place.category} {place.sub_category}"
    return bool(re.search(rf"\b(?:{terms})\b", label, re.IGNORECASE))


def requested_attraction_kind(query: str) -> str:
    kinds = {match.rstrip("s") for match in re.findall(
        r"\b(?:museums?|temples?|waterfalls?|pagodas?|parks?|beach(?:es)?)\b", query.casefold(),
    )}
    if "beache" in kinds:
        kinds.remove("beache")
        kinds.add("beach")
    return kinds.pop() if len(kinds) == 1 else ""


def attraction_prominence(place: CataloguePlace, review_scale: float) -> float:
    """Combine the workbook's normalized visitor signals."""
    return (
        0.60 * (place.popularity_score or 0) / 100
        + 0.12 * (place.rating or 0) / 5
        + 0.10 * math.log1p(place.review_count or 0) / review_scale
    )


def rank_highlights(places: list[CataloguePlace]) -> list[CataloguePlace]:
    """Use visitor signals and a category repeat penalty for broad sightseeing."""
    largest_review_count = max((place.review_count or 0 for place in places), default=0)
    review_scale = math.log1p(largest_review_count) or 1
    scores = {}
    for index, place in enumerate(places):
        scores[place] = (
            attraction_prominence(place, review_scale)
            + 0.08 * (1 - index / len(places))
            - 0.10 * (place.category in {"Market & Shopping", "Entertainment & Recreation"})
        )
    remaining = list(places)
    ranked = []
    categories = Counter()
    while remaining:
        place = max(remaining, key=lambda candidate: (
            candidate.is_main_attraction,
            scores[candidate] - 0.14 * categories[candidate.category],
        ))
        remaining.remove(place)
        ranked.append(place)
        categories[place.category] += 1
    return ranked


Record = TypeVar("Record", CataloguePlace, Accommodation, FoodPlace)


class SemanticRanker:
    def __init__(self, catalogue: Catalogue):
        from sentence_transformers import SentenceTransformer

        records = [*catalogue.attractions, *catalogue.accommodations, *catalogue.food]
        self.positions = {record: index for index, record in enumerate(records)}
        path = model_directory(EMBEDDING_MODEL, EMBEDDING_REVISION, EMBEDDING_FILES)
        self.model = SentenceTransformer(str(path), device="cpu", local_files_only=True)
        self.embeddings = self.model.encode(
            [record.search_text for record in records],
            normalize_embeddings=True, show_progress_bar=False,
        )

    def rank(self, candidates: Sequence[Record], interest: str, *, highlights: bool = False) -> list[Record]:
        if not candidates:
            return []
        query = self.model.encode(interest, normalize_embeddings=True, show_progress_bar=False)
        scores = self.embeddings[[self.positions[record] for record in candidates]] @ query
        return [record for record, _ in sorted(
            zip(candidates, scores),
            key=lambda item: (-item[1] - self._boost(item[0]), item[0].name.casefold()),
        )]

    @staticmethod
    def _boost(record):
        if isinstance(record, Accommodation):
            return 0.035 * (record.popularity_score or 0) / 100
        return 0.0
