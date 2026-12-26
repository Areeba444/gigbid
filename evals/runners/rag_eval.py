"""Retrieval benchmark for the RAG variants. Every number written here is measured.

The dev set repeats a few job templates many times, so jobs are de-duplicated by text
first; otherwise repeats would make the sample look larger than it is.

Not measured here: proposal quality, reply rate and cost. The variants are lexical
(token overlap, BM25, Jaccard); none uses embeddings or a cross-encoder yet.

Usage: python evals/runners/rag_eval.py
"""
import json
import math
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from rag.retriever import get_retriever  # noqa: E402

DATASET = ROOT / "evals" / "datasets" / "dev_eval_jobs_200.json"
OUTPUT = ROOT / "evals" / "results" / "rag_metrics.json"

VARIANTS = {
    "v0_naive": "V0 token-count cosine",
    "v1_decomp": "V1 V0 + query splitting",
    "v2_hybrid": "V2 BM25 + V0, rank fusion",
    "v3_rerank": "V3 V2 + Jaccard re-scoring",
    "v4_outcome": "V4 V3 + outcome multipliers (used by the agent)",
    "v8_self_rag": "V8 V4 + score threshold",
}


def recall_at_k(ranked: list[str], gold: set[str], k: int) -> float:
    return len(gold & set(ranked[:k])) / len(gold)


def ndcg_at_k(ranked: list[str], gold: set[str], k: int) -> float:
    dcg = sum(1 / math.log2(i + 2) for i, doc in enumerate(ranked[:k]) if doc in gold)
    ideal = sum(1 / math.log2(i + 2) for i in range(min(len(gold), k)))
    return dcg / ideal


def load_distinct_jobs() -> list[dict]:
    """Return one job per distinct text, keeping only jobs with gold evidence."""
    jobs = json.loads(DATASET.read_text(encoding="utf-8"))
    distinct = {}
    for job in jobs:
        if job["gold_labels"]["gold_evidence_ids"]:
            distinct.setdefault((job["target_persona"], job["title"], job["description"]), job)
    return list(distinct.values())


def evaluate(variant: str, jobs: list[dict]) -> dict:
    retrievers = {p: get_retriever(variant, p) for p in {j["target_persona"] for j in jobs}}
    recalls, ndcgs, latencies = [], [], []
    for job in jobs:
        gold = set(job["gold_labels"]["gold_evidence_ids"])
        query = f"{job['title']}. {job['description']}"
        start = time.perf_counter()
        hits = retrievers[job["target_persona"]].retrieve(query, k=10)
        latencies.append((time.perf_counter() - start) * 1000)
        ranked = [hit["chunk_id"] for hit in hits]
        recalls.append(recall_at_k(ranked, gold, 5))
        ndcgs.append(ndcg_at_k(ranked, gold, 10))
    return {
        "variant": VARIANTS[variant],
        "recall_at_5": round(sum(recalls) / len(jobs), 3),
        "ndcg_at_10": round(sum(ndcgs) / len(jobs), 3),
        "mean_retrieval_ms": round(sum(latencies) / len(jobs), 2),
    }


def main() -> None:
    jobs = load_distinct_jobs()
    report = {
        "experiment": "Retrieval on distinct dev jobs with gold evidence",
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "distinct_jobs": len(jobs),
        "limitations": "Tiny synthetic sample with one template-assigned gold document per job. "
        "Differences between variants are not statistically meaningful.",
        "results": [evaluate(variant, jobs) for variant in VARIANTS],
    }
    OUTPUT.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
