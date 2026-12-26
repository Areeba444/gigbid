"""Entry point for portfolio retrieval."""
from functools import lru_cache
from typing import Any

from rag.ingest.chunker import load_all_chunks
from rag.variants.v0_naive import V0NaiveRetriever
from rag.variants.v1_decomp import V1RequirementDecompositionRetriever
from rag.variants.v2_hybrid import V2HybridRRFRetriever
from rag.variants.v3_rerank import V3CrossEncoderRerankRetriever
from rag.variants.v4_outcome import V4OutcomeAwareRetriever, V8SelfRAGRetriever

VARIANTS = {
    "v0_naive": V0NaiveRetriever,
    "v1_decomp": V1RequirementDecompositionRetriever,
    "v2_hybrid": V2HybridRRFRetriever,
    "v3_rerank": V3CrossEncoderRerankRetriever,
    "v4_outcome": V4OutcomeAwareRetriever,
    "v8_self_rag": V8SelfRAGRetriever,
}
# Old proposals are marketing copy, not proof, so claims may rest only on case studies.
EVIDENCE_TYPES = {"case_study"}
DEFAULT_VARIANT = "v2_hybrid"


@lru_cache(maxsize=32)
def get_retriever(variant: str, persona_id: str, evidence_only: bool = False):
    chunks = load_all_chunks(persona_id)
    if evidence_only:
        chunks = [chunk for chunk in chunks if chunk.doc_type in EVIDENCE_TYPES]
    return VARIANTS[variant](chunks)


def retrieve_evidence(query: str, persona_id: str, k: int = 5) -> list[dict[str, Any]]:
    """Return portfolio items that can back a factual claim, best first."""
    return get_retriever(DEFAULT_VARIANT, persona_id, evidence_only=True).retrieve(query, k=k)
