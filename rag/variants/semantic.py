"""Retrieval with local models: an embedding model and a cross-encoder.

An embedding model reads the query and each document separately, so documents can be embedded
once. A cross-encoder reads the two together: more accurate, but it runs again for every pair.
"""
from functools import lru_cache
from typing import Any

import numpy as np
from rank_bm25 import BM25Okapi

from rag.ingest.chunker import CorpusChunk
from rag.variants.v0_naive import tokenize

EMBEDDING_MODEL = "BAAI/bge-small-en-v1.5"
RERANK_MODEL = "Xenova/ms-marco-MiniLM-L-6-v2"
RRF_K = 60


@lru_cache
def embedding_model():
    # Imported here so tests that replace the model do not load the library.
    from fastembed import TextEmbedding

    return TextEmbedding(EMBEDDING_MODEL, threads=2)


@lru_cache
def rerank_model():
    from fastembed.rerank.cross_encoder import TextCrossEncoder

    return TextCrossEncoder(RERANK_MODEL)


def fuse(*score_lists: np.ndarray) -> np.ndarray:
    """Reciprocal rank fusion: combine rankings by position, since raw scores are not comparable."""
    total = np.zeros(len(score_lists[0]))
    for scores in score_lists:
        ranks = np.empty(len(scores))
        ranks[np.argsort(-scores, kind="stable")] = np.arange(1, len(scores) + 1)
        total += 1 / (RRF_K + ranks)
    return total


class DenseRetriever:
    """Rank by meaning: cosine similarity between embeddings."""

    def __init__(self, chunks: list[CorpusChunk]):
        self.chunks = chunks
        self.vectors = np.array(list(embedding_model().embed([chunk.text for chunk in chunks])))

    def scores(self, query: str) -> np.ndarray:
        vector = next(iter(embedding_model().query_embed(query)))
        return self.vectors @ vector  # vectors have length 1, so this is the cosine

    def retrieve(self, query: str, k: int = 5) -> list[dict[str, Any]]:
        scores = self.scores(query)
        best = np.argsort(-scores, kind="stable")[:k]
        return [
            {**self.chunks[i].to_dict(), "retrieval_score": round(float(scores[i]), 5)} for i in best
        ]


class HybridRetriever(DenseRetriever):
    """Embeddings for meaning, fused with BM25 for exact names such as `vLLM`."""

    def __init__(self, chunks: list[CorpusChunk]):
        super().__init__(chunks)
        self.bm25 = BM25Okapi([tokenize(chunk.text) for chunk in chunks])

    def scores(self, query: str) -> np.ndarray:
        return fuse(super().scores(query), np.array(self.bm25.get_scores(tokenize(query))))


class RerankRetriever(HybridRetriever):
    """Take the best ten from the hybrid ranking and let the cross-encoder reorder them."""

    candidates = 10

    def scores(self, query: str) -> np.ndarray:
        first = super().scores(query)
        shortlist = np.argsort(-first, kind="stable")[: self.candidates]
        scores = first - 1000.0  # anything outside the shortlist stays below it, in its old order
        texts = [self.chunks[i].text for i in shortlist]
        scores[shortlist] = list(rerank_model().rerank(query, texts))
        return scores
