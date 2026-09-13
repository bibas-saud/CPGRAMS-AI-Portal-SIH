import os
from functools import lru_cache
from pathlib import Path

# Keep the HF cache out of Desktop/OneDrive (Windows Search indexer stalls on
# partial downloads there). Must be set before any huggingface import.
os.environ.setdefault(
    "HF_HOME",
    str(Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / "cpgrams_hf"),
)
# The snapshot is fully pre-downloaded at setup time; default to offline so
# model loads never hit the network mid-demo. Override with HF_HUB_OFFLINE=0.
os.environ.setdefault("HF_HUB_OFFLINE", "1")

from app.config import settings


@lru_cache(maxsize=1)
def get_embedder():
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(settings.embedding_model)


def embed_text(text: str) -> list[float]:
    """Embed English-normalized text with all-MiniLM-L6-v2 (Section 7).

    Groq offers no embeddings endpoint, so this runs locally — the summary
    is always normalized to English before embedding, so a plain English
    model is sufficient.
    """
    vector = get_embedder().encode([text], normalize_embeddings=True)
    return vector[0].tolist()
