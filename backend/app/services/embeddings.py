import hashlib
import logging
import math
import os
import re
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

logger = logging.getLogger(__name__)

EMBEDDING_DIM = 384
_TOKEN_RE = re.compile(r"[a-z0-9]+")
_fallback_logged = False


@lru_cache(maxsize=1)
def get_embedder():
    """Load sentence-transformers if available; otherwise use the hashing fallback.

    The full local install uses all-MiniLM-L6-v2. Lean deployments (e.g. a
    512MB Render instance) set EMBEDDING_BACKEND=hash and skip PyTorch entirely.
    """
    if settings.embedding_backend.lower() == "hash":
        return None
    try:
        from sentence_transformers import SentenceTransformer

        return SentenceTransformer(settings.embedding_model)
    except Exception as exc:  # missing package, offline cache miss, OOM, ...
        global _fallback_logged
        if not _fallback_logged:
            logger.warning("Falling back to hashing embeddings (%s)", exc)
            _fallback_logged = True
        return None


def _hash_embedding(text: str) -> list[float]:
    """Deterministic 384-dim bag-of-words embedding using only the stdlib.

    Identical normalized summaries produce identical vectors, and summaries that
    share words/locality tokens land close together, which is enough for the
    category+area filtered duplicate search used by this demo.
    """
    tokens = _TOKEN_RE.findall(text.lower())
    vector = [0.0] * EMBEDDING_DIM
    for token in tokens:
        digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
        vector[int.from_bytes(digest, "big") % EMBEDDING_DIM] += 1.0
    for first, second in zip(tokens, tokens[1:]):
        digest = hashlib.blake2b(f"{first} {second}".encode("utf-8"), digest_size=8).digest()
        vector[int.from_bytes(digest, "big") % EMBEDDING_DIM] += 0.5
    norm = math.sqrt(sum(value * value for value in vector)) or 1.0
    return [value / norm for value in vector]


def embed_text(text: str) -> list[float]:
    """Embed English-normalized text for duplicate detection (Section 7).

    Groq offers no embeddings endpoint, so this runs locally. The summary is
    always normalized to English before embedding, so a plain English model is
    sufficient. When sentence-transformers is unavailable, a deterministic
    hashing vectorizer keeps the filing pipeline working without PyTorch.
    """
    embedder = get_embedder()
    if embedder is None:
        return _hash_embedding(text)
    vector = embedder.encode([text], normalize_embeddings=True)
    return vector[0].tolist()
