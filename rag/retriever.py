"""Entry point for portfolio retrieval."""
from functools import lru_cache
from typing import Any

from rag.ingest.chunker import load_all_chunks
from rag.variants.semantic import DenseRetriever, HybridRetriever, RerankRetriever
from rag.variants.v0_naive import V0NaiveRetriever
from rag.variants.v2_hybrid import V2HybridRRFRetriever

VARIANTS = {
    "v0_naive": V0NaiveRetriever,
    "v2_hybrid": V2HybridRRFRetriever,
    "dense": DenseRetriever,
    "hybrid": HybridRetriever,
    "rerank": RerankRetriever,
}
# Old proposals are marketing copy, not proof, so claims may rest only on case studies.
EVIDENCE_TYPES = {"case_study"}
DEFAULT_VARIANT = "hybrid"  # chosen in evals/results/retrieval_comparison.json


@lru_cache(maxsize=32)
def get_retriever(variant: str, persona_id: str, evidence_only: bool = False):
    chunks = load_all_chunks(persona_id)
    if evidence_only:
        chunks = [chunk for chunk in chunks if chunk.doc_type in EVIDENCE_TYPES]
    return VARIANTS[variant](chunks)


def retrieve_evidence(query: str, persona_id: str, k: int = 5) -> list[dict[str, Any]]:
    """Return portfolio items that can back a factual claim, best first."""
    return get_retriever(DEFAULT_VARIANT, persona_id, evidence_only=True).retrieve(query, k=k)


def warm_up(persona_ids: list[str]) -> None:
    """Load the embedding model before the first request needs it."""
    for persona_id in persona_ids:
        get_retriever(DEFAULT_VARIANT, persona_id, evidence_only=True)
