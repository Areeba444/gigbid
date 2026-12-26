"""Bid/skip benchmark: runs the real risk, fit and decision nodes against gold labels.

The nodes are called in sequence because the compiled graph does not run yet.
"watch" counts as not bidding. Jobs are de-duplicated by text (see rag_eval.py).

Usage: python evals/runners/decision_eval.py
"""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from agent.nodes.decision import decision_node  # noqa: E402
from agent.nodes.fit_matcher import fit_matcher_node  # noqa: E402
from agent.nodes.risk_assessor import risk_assessor_node  # noqa: E402

DATASET = ROOT / "evals" / "datasets" / "dev_eval_jobs_200.json"
OUTPUT = ROOT / "evals" / "results" / "decision_metrics.json"


def predicts_bid(job: dict) -> bool:
    # Gold labels are removed so no node can read the answer.
    visible = {key: value for key, value in job.items() if key != "gold_labels"}
    state = {"job_raw": visible, "persona_id": job["target_persona"]}
    state.update(risk_assessor_node(state))
    state.update(fit_matcher_node(state))
    return decision_node(state)["bid_decision"]["action"] == "bid"


def score(jobs: list[dict]) -> dict:
    counts = {"bid_correct": 0, "bid_wrong": 0, "skip_correct": 0, "skip_wrong": 0}
    for job in jobs:
        gold, predicted = job["gold_labels"]["bid_or_skip"], predicts_bid(job)
        counts[f"{'bid' if predicted else 'skip'}_{'correct' if gold == predicted else 'wrong'}"] += 1
    correct = counts["bid_correct"] + counts["skip_correct"]
    bids = counts["bid_correct"] + counts["bid_wrong"]
    return {
        "jobs": len(jobs),
        "accuracy": round(correct / len(jobs), 3),
        "bid_precision": round(counts["bid_correct"] / bids, 3) if bids else None,
        **counts,
    }


def main() -> None:
    jobs = json.loads(DATASET.read_text(encoding="utf-8"))
    distinct = list({(j["target_persona"], j["title"], j["description"]): j for j in jobs}.values())
    report = {
        "experiment": "Bid/skip decision against gold labels",
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "all_jobs": score(jobs),
        "distinct_jobs": score(distinct),
        "limitations": "Synthetic jobs from a few templates; jobs also carry warning_signals "
        "written by the generator, which makes scams easier to spot than in real posts.",
    }
    OUTPUT.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
