"""Two small models that run on this machine.

The embedding model turns a text into a list of numbers, so that texts with a similar meaning get
similar numbers. They are made once and saved, and comparing them is quick. The reranker reads a
question and a text together, which judges better but has to be done again for every question.
"""

import asyncio
from collections.abc import Sequence
from functools import cache

from fastembed import TextEmbedding
from fastembed.rerank.cross_encoder import TextCrossEncoder

from app.config import settings


async def embed(texts: Sequence[str]) -> list[list[float]]:
    # The models compute for a while, and in this thread everything else would have to wait.
    return await asyncio.to_thread(_embed, texts) if texts else []


async def score(question: str, texts: Sequence[str]) -> list[float]:
    """How well each text answers the question, according to the reranker. Higher is better."""
    return await asyncio.to_thread(_score, question, texts) if texts else []


def _embed(texts: Sequence[str]) -> list[list[float]]:
    return [vector.tolist() for vector in _embedding_model().embed(texts)]


def _score(question: str, texts: Sequence[str]) -> list[float]:
    return list(_reranker().rerank(question, texts))


@cache
def _embedding_model() -> TextEmbedding:
    return TextEmbedding(settings.embedding_model, cache_dir=str(settings.models_dir))


@cache
def _reranker() -> TextCrossEncoder:
    return TextCrossEncoder(settings.reranker_model, cache_dir=str(settings.models_dir))
