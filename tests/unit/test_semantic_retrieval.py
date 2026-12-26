import numpy as np
import pytest

from rag.ingest.chunker import CorpusChunk
from rag.variants import semantic

TEXTS = ["contract search for lawyers", "online shop theme", "sales forecast"]
VECTORS = {"contract search for lawyers": [1, 0], "online shop theme": [0, 1], "sales forecast": [0.6, 0.8]}


class FakeEmbeddings:
    def embed(self, texts):
        return (np.array(VECTORS[text], dtype=float) for text in texts)

    def query_embed(self, query):
        yield np.array([1.0, 0.0])


class FakeReranker:
    def rerank(self, query, texts):
        return [float(text == "online shop theme") for text in texts]


@pytest.fixture
def chunks(monkeypatch):
    monkeypatch.setattr(semantic, "embedding_model", FakeEmbeddings)
    monkeypatch.setattr(semantic, "rerank_model", FakeReranker)
    return [CorpusChunk(f"c{i}", "p", "case_study", t, t, {}) for i, t in enumerate(TEXTS)]


def order(retriever, query="legal documents", k=3):
    return [hit["chunk_id"] for hit in retriever.retrieve(query, k=k)]


def test_dense_ranks_by_cosine(chunks):
    assert order(semantic.DenseRetriever(chunks)) == ["c0", "c2", "c1"]


def test_fusion_rewards_agreement_between_rankings():
    fused = semantic.fuse(np.array([3.0, 2.0, 1.0]), np.array([1.0, 3.0, 2.0]))
    assert fused.argmax() == 1


def test_reranker_reorders_only_the_shortlist(chunks, monkeypatch):
    assert order(semantic.RerankRetriever(chunks))[0] == "c1"
    monkeypatch.setattr(semantic.RerankRetriever, "candidates", 2)
    query = "sales documents"  # keywords favour c2, so c1 is third before reranking
    assert order(semantic.RerankRetriever(chunks), query)[-1] == "c1"
