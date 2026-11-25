"""Paths and pinned model versions for Explore Cambodia."""

import os
from pathlib import Path


MODEL_CACHE = Path(__file__).resolve().parents[2] / "artifacts" / "models" / "huggingface"
EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
EMBEDDING_REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
GENERATION_MODEL = "Qwen/Qwen2.5-3B-Instruct"
GENERATION_REVISION = "aa8e72537993ba99e69dfaafa59ed015b17504d1"

EMBEDDING_FILES = (
    "1_Pooling/config.json", "config.json", "config_sentence_transformers.json",
    "model.safetensors", "modules.json", "sentence_bert_config.json",
    "special_tokens_map.json", "tokenizer.json", "tokenizer_config.json", "vocab.txt",
)
GENERATION_FILES = (
    "config.json", "generation_config.json", "merges.txt", "model.safetensors.index.json",
    "model-00001-of-00002.safetensors", "model-00002-of-00002.safetensors",
    "tokenizer.json", "tokenizer_config.json", "vocab.json",
)


def model_directory(repo: str, revision: str, files: tuple[str, ...]) -> Path:
    from huggingface_hub import snapshot_download

    # A local snapshot directory works on Windows without creating symlinks.
    override = os.environ.get("EXPLORE_CAMBODIA_MODEL_CACHE")
    cache = Path(override).expanduser() if override else MODEL_CACHE
    path = cache / f"{repo.rsplit('/', 1)[-1]}-{revision[:8]}"
    if not all((path / name).is_file() for name in files):
        snapshot_download(repo, revision=revision, local_dir=path, allow_patterns=files)
    return path
