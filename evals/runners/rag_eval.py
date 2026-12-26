"""Compare retrieval methods on hand-labelled evidence. No model calls, so it is free to rerun.

Usage: python evals/runners/rag_eval.py [dev|test]   (default: test)
"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from evals.common import bootstrap_mean, labelled_jobs, write_result
from rag.retriever import DEFAULT_VARIANT, get_retriever

METHODS = {"v0_naive": "Word overlap", "v2_hybrid": "BM25 and word overlap, fused"}


def recall_at_k(ranked: list[str], gold: set[str], k: int) -> float:
    return len(gold & set(ranked[:k])) / len(gold)


def ndcg_at_k(ranked: list[str], gold: set[str], k: int) -> float:
    dcg = sum(1 / math.log2(i + 2) for i, doc in enumerate(ranked[:k]) if doc in gold)
    return dcg / sum(1 / math.log2(i + 2) for i in range(min(len(gold), k)))


def main() -> int:
    split = sys.argv[1] if len(sys.argv) > 1 else "test"
    jobs = [job for job in labelled_jobs(split) if job["label"]["evidence_ids"]]
    if not jobs:
        sys.exit("None of the labelled jobs in this split has evidence ticked.")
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
        "retrieval_comparison" if split == "test" else f"retrieval_comparison_{split}",
        f"Finding the right past projects ({len(jobs)} {split} jobs)",
        summary,
        limits="Each freelancer has only 15 past projects, so finding one in the top 5 is easy.",
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
