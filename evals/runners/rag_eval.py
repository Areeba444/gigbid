"""Compare retrieval methods against the past projects Gemini considers useful for each job.

The retrieval models run locally, so this is free to rerun.

Usage: python evals/runners/rag_eval.py
"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from evals.common import bootstrap_mean, labelled_jobs, prepare, write_result
from rag.retriever import DEFAULT_VARIANT, get_retriever

METHODS = {
    "v0_naive": "Word overlap",
    "v2_hybrid": "BM25 and word overlap",
    "dense": "Embeddings",
    "hybrid": "BM25 and embeddings",
    "rerank": "BM25 and embeddings, then a cross-encoder",
}


def recall_at_k(ranked: list[str], gold: set[str], k: int) -> float:
    return len(gold & set(ranked[:k])) / len(gold)


def ndcg_at_k(ranked: list[str], gold: set[str], k: int) -> float:
    dcg = sum(1 / math.log2(i + 2) for i, doc in enumerate(ranked[:k]) if doc in gold)
    return dcg / sum(1 / math.log2(i + 2) for i in range(min(len(gold), k)))


def main() -> int:
    prepare()
    jobs = [job for job in labelled_jobs() if job["label"]["evidence_ids"]]
    recalls: dict[str, list[float]] = {}
    summary = []
    for method, name in METHODS.items():
        rankings = [
            [
                hit["chunk_id"]
                for hit in get_retriever(method, job["target_persona"], evidence_only=True).retrieve(
                    f"{job['title']}. {job['description']} {' '.join(job['skill_tags'])}", k=10
                )
            ]
            for job in jobs
        ]
        gold = [set(job["label"]["evidence_ids"]) for job in jobs]
        recalls[method] = [recall_at_k(r, g, 5) for r, g in zip(rankings, gold, strict=True)]
        ndcg = sum(ndcg_at_k(r, g, 10) for r, g in zip(rankings, gold, strict=True)) / len(jobs)
        low, high = bootstrap_mean(recalls[method])
        summary.append(
            {
                "label": f"{name}: Recall@5",
                "value": f"{sum(recalls[method]) / len(jobs):.2f}",
                "note": f"95% interval {low:.2f} to {high:.2f}; nDCG@10 {ndcg:.2f}",
            }
        )
    for method, name in METHODS.items():
        if method != DEFAULT_VARIANT:
            gains = [a - b for a, b in zip(recalls[DEFAULT_VARIANT], recalls[method], strict=True)]
            low, high = bootstrap_mean(gains)
            summary.append(
                {
                    "label": f"Gain of the method in use over: {name}",
                    "value": f"{sum(gains) / len(gains):+.2f} Recall@5",
                    "note": f"Paired 95% interval {low:+.2f} to {high:+.2f}",
                }
            )
    write_result(
        "retrieval_comparison",
        f"Finding the past projects Gemini would pick ({len(jobs)} test jobs)",
        summary,
        limits="The reference answers are a model's opinion, not a person's. Each freelancer has only 15 past projects, so finding one in the top 5 is easy.",
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
