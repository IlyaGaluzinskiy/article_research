"""
EmbedderAgent — computes sentence embeddings using a local sentence-transformers model.
No API key required. Model is downloaded once and cached on first use.
"""
from functools import lru_cache

import numpy as np
from sentence_transformers import SentenceTransformer

from app.agents.base import PaperInput, VectorAdvisory
from app.config import get_settings


@lru_cache(maxsize=1)
def _get_model() -> SentenceTransformer:
    settings = get_settings()
    return SentenceTransformer(settings.embedding_model)


class EmbedderAgent:
    """Produces a normalised embedding for text using a local ST model."""

    async def run(self, input: PaperInput) -> VectorAdvisory:  # noqa: A002
        model = _get_model()
        # Run in a thread to avoid blocking the event loop
        import asyncio

        loop = asyncio.get_event_loop()
        embedding = await loop.run_in_executor(
            None,
            lambda: model.encode(input.abstract, normalize_embeddings=True),
        )
        return VectorAdvisory(embedding=embedding.tolist())

    async def embed_text(self, text: str) -> list[float]:
        """Convenience method: embed arbitrary text (used for topic descriptions)."""
        model = _get_model()
        import asyncio

        loop = asyncio.get_event_loop()
        embedding = await loop.run_in_executor(
            None,
            lambda: model.encode(text, normalize_embeddings=True),
        )
        return embedding.tolist()


_embedder: EmbedderAgent | None = None


def get_embedder() -> EmbedderAgent:
    global _embedder
    if _embedder is None:
        _embedder = EmbedderAgent()
    return _embedder
