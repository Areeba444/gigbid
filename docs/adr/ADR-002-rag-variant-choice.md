# ADR 002: Outcome-Aware Hybrid RAG as Shipped Production Variant

## Status: Under review

The figures that first justified this decision were not measured and have been removed.

## Context:
Proposals need relevant portfolio evidence, and exact technology names (e.g. `vLLM`, `Celery`) matter when matching it.

## Decision:
The agent uses **Variant V4 (Outcome-Aware Ranking)**:
- BM25 fused with token-count cosine handles exact technology tokens (e.g. `vLLM`, `Celery`).
- Multipliers boost proposals that won (+35%) and case studies with numerical metrics (+25%).
- A dedicated Claim Verifier audits factual claims before human review.

## Consequences:
- On 15 distinct dev jobs, V4 scores Recall@5 0.733 and the simpler V2 scores 0.800 (`evals/results/rag_metrics.json`). The sample is too small to separate them, but nothing here supports V4's extra complexity.
- No variant uses embeddings or a cross-encoder yet. The choice will be revisited once they do and the eval set is larger.
