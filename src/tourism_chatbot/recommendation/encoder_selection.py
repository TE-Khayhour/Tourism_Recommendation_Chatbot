"""Select an attraction encoder while preserving the original stay and food index."""

from hashlib import file_digest
import logging
from pathlib import Path

from tourism_chatbot.catalogue import Catalogue, CataloguePlace
from tourism_chatbot.recommendation.semantic import SemanticRanker


DEFAULT_ATTRACTION_ENCODER = "original"
EXPANDED_ENCODER = "expanded-epoch-01"
EXPANDED_CHECKPOINT = (
    Path(__file__).resolve().parents[3]
    / "data/evaluation/phase5d/training_run/checkpoints/epoch-01"
)
EXPANDED_FILES_SHA256 = {
    "1_Pooling/config.json": "bb80272f7adad76ce93073c25e18113ee66be1e91f60bcdd72aa41d05b28247e",
    "config.json": "038a9fbf343363a7b9f8296a0a8402375e8e4e24f612ee4d7f1ec6fa67548508",
    "config_sentence_transformers.json": "bab637bbf75ba1574f7f3b4e3240784b1063046e939f0ddd315b763d4bcec4fc",
    "model.safetensors": "7b3be1d52c6019d2108096f2511e62ea6bfa58d3ab9e21fdaf7301042000c6f5",
    "modules.json": "5286260f53f0f5d318eb02f1565fd30f7ec7c6d305f41ad29e2bb3ec974046a6",
    "sentence_bert_config.json": "5fee3fcdc4a727fad422f0fed0c867b0921eefa9051de221521956ed42eb4c19",
    "special_tokens_map.json": "5aa43c2f985a25296d5a5ce621c2f77376ca8091a47993c492fd5460b895b140",
    "tokenizer.json": "851ca67100d372ca3ae031a6abd168f53489eebfd7d89523f35c5c9b4d372c3c",
    "tokenizer_config.json": "d4f505dfdb84b5a987fc5f520e0c2bac59e4ac6e43a1d00cab1e96647971dad8",
    "vocab.txt": "07eced375cec144d27c900241f3e339478dec958f92fddbc551f295c992038a3",
}
logger = logging.getLogger(__name__)


class AttractionEncoderRanker:
    """Use the expanded index only for attraction-only ranking calls."""

    attraction_encoder = EXPANDED_ENCODER

    def __init__(self, original, expanded):
        self.original = original
        self.expanded = expanded

    def rank(self, candidates, interest, *, highlights=False):
        if candidates and all(isinstance(record, CataloguePlace) for record in candidates):
            return self.expanded.rank(candidates, interest, highlights=highlights)
        return self.original.rank(candidates, interest, highlights=highlights)


class ExpandedAttractionIndex(SemanticRanker):
    """Build a local attraction-only index and use the existing cosine ranking."""

    def __init__(self, records: list[CataloguePlace], checkpoint: Path):
        from sentence_transformers import SentenceTransformer

        self.positions = {record: index for index, record in enumerate(records)}
        self.model = SentenceTransformer(str(checkpoint), device="cpu", local_files_only=True)
        self.embeddings = self.model.encode(
            [record.search_text for record in records],
            normalize_embeddings=True, show_progress_bar=False,
        )


def build_ranker(catalogue: Catalogue, mode: str, expanded_path: Path):
    original = SemanticRanker(catalogue)
    if mode == DEFAULT_ATTRACTION_ENCODER:
        return original
    if mode != EXPANDED_ENCODER:
        logger.warning("Unknown attraction encoder %r. Using the original encoder.", mode)
        return original
    expanded = load_expanded_index(catalogue, expanded_path)
    return AttractionEncoderRanker(original, expanded) if expanded is not None else original


def load_expanded_index(catalogue: Catalogue, expanded_path: Path) -> ExpandedAttractionIndex | None:
    """Load the locked checkpoint, or let the caller use its original index."""
    try:
        for relative_path, expected in EXPANDED_FILES_SHA256.items():
            with (expanded_path / relative_path).open("rb") as handle:
                if file_digest(handle, "sha256").hexdigest() != expected:
                    raise ValueError(f"Checkpoint checksum differs for {relative_path}")
        return ExpandedAttractionIndex(catalogue.attractions, expanded_path)
    except (ImportError, OSError, RuntimeError, ValueError) as error:
        logger.warning("Expanded attraction encoder unavailable at %s. Using the original encoder: %s",
                       expanded_path, error)
        return None
