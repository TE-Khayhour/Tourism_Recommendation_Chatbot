"""Load local Sentence-BERT models and extract normalized text embeddings."""

from pathlib import Path

from tourism_chatbot.settings import EMBEDDING_FILES, EMBEDDING_MODEL, EMBEDDING_REVISION, model_directory


def load_encoder(checkpoint: Path | None = None):
    """Load the pinned pretrained encoder or the supplied local checkpoint."""
    from sentence_transformers import SentenceTransformer

    if checkpoint is None:
        checkpoint = model_directory(EMBEDDING_MODEL, EMBEDDING_REVISION, EMBEDDING_FILES)
    return SentenceTransformer(str(checkpoint), device="cpu", local_files_only=True)


def encode_text(model, text: str | list[str]):
    return model.encode(text, normalize_embeddings=True, show_progress_bar=False)
