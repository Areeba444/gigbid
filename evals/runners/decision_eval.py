"""Compare the graph's bid decision with one prompt on the same jobs and the same model.

The graph uses three model calls plus fixed rules; the baseline gets the same job, profile and
retrieved projects in a single call. Labels were made by hand without seeing any model output.
"watch" counts as not bidding, and jobs labelled "unsure" are left out.

Usage: python evals/runners/decision_eval.py [dev|test]   (default: test)
"""
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from agent.config import settings
from agent.handoffs import SingleAgentDecision
from agent.llm_client import LLMError, complete
from agent.nodes.analyst import analyst_node
from agent.nodes.common import format_evidence, format_profile, quote_untrusted
from agent.nodes.decision import decision_node
from agent.nodes.fit_matcher import fit_matcher_node
from agent.nodes.risk_assessor import risk_assessor_node
from agent.personas import load_persona
from evals.common import (
    labelled_jobs,
    paired_p_value,
    prepare,
    rate_row,
    write_result,
)
from rag.retriever import retrieve_evidence


def run_graph(job: dict[str, Any]) -> tuple[bool, list[dict]]:
    state: dict[str, Any] = {"job_raw": job, "persona_id": job["target_persona"]}
    calls = []
    for node in (analyst_node, risk_assessor_node, fit_matcher_node, decision_node):
        update = node(state)
        calls += update.get("llm_calls", [])
        state.update(update)
    return state["bid_decision"]["action"] == "bid", calls


def run_single(job: dict[str, Any]) -> tuple[bool, list[dict]]:
    persona = load_persona(job["target_persona"])
    query = f"{job['title']}. {job['description']} {' '.join(job['skill_tags'])}"
    unit = "per hour" if job["is_hourly"] else "for the project"
    minimum = (
        f"FREELANCER'S MINIMUM: ${persona['hourly_rate_usd']} per hour or "
        f"${persona['minimum_project_budget_usd']} per project"
    )
    content = "\n\n".join(
        [
            quote_untrusted(job),
            f"BUDGET: ${job['budget']['max']} {unit}",
            minimum,
            format_profile(persona),
            "PAST PROJECTS\n" + format_evidence(retrieve_evidence(query, job["target_persona"])),
        ]
    )
    decision, usage = complete("single_agent", content, SingleAgentDecision)
    return decision.action == "bid", [usage]


SYSTEMS = {"graph": run_graph, "single prompt": run_single}


def main() -> int:
    split = sys.argv[1] if len(sys.argv) > 1 else "test"
    prepare()
    jobs = [job for job in labelled_jobs(split) if job["label"]["decision"] != "unsure"]
    rows = []
    for job in jobs:
        visible = {key: value for key, value in job.items() if key not in ("label", "split")}
        row = {"job_id": job["job_id"], "gold_bid": job["label"]["decision"] == "bid"}
        for name, system in SYSTEMS.items():
            try:
                bid, calls = system(visible)
            except LLMError as error:
                print(f"Stopped after {len(rows)}/{len(jobs)} jobs. Run again to continue: {error}")
                return 1
            row[name] = {
                "bid": bid,
                "calls": len(calls),
                "cost_usd": round(sum(call["cost_usd"] for call in calls), 6),
                "model_ms": sum(call["latency_ms"] for call in calls),
            }
        rows.append(row)
        print(row, flush=True)

    summary = []
    for name in SYSTEMS:
        correct = sum(row[name]["bid"] == row["gold_bid"] for row in rows)
        bids = [row for row in rows if row[name]["bid"]]
        wanted = [row for row in rows if row["gold_bid"]]
        summary += [
            rate_row(f"Correct decisions, {name}", correct, len(rows)),
            rate_row(f"Bids that were right, {name}", sum(r["gold_bid"] for r in bids), len(bids)),
            rate_row(f"Good jobs found, {name}", sum(r[name]["bid"] for r in wanted), len(wanted)),
            {
                "label": f"Model cost per job, {name}",
                "value": f"${sum(row[name]['cost_usd'] for row in rows) / len(rows):.5f}",
                "note": f"{sum(row[name]['calls'] for row in rows) / len(rows):.1f} calls, "
                f"{sum(row[name]['model_ms'] for row in rows) / len(rows) / 1000:.1f} s of model time",
            },
        ]
    outcomes = [tuple(row[name]["bid"] == row["gold_bid"] for name in SYSTEMS) for row in rows]
    only_graph, only_single = outcomes.count((True, False)), outcomes.count((False, True))
    p_value = paired_p_value(only_graph, only_single)
    summary.append(
        {
            "label": "Jobs only one system got right",
            "value": f"graph {only_graph}, single prompt {only_single}",
            "note": f"Exact paired test p = {p_value:.2f}. "
            + ("A real difference is likely." if p_value < 0.05 else "Too close to call."),
        }
    )
    write_result(
        "decision_comparison" if split == "test" else f"decision_comparison_{split}",
        f"Bid or skip: the graph against one prompt ({split} jobs)",
        summary,
        model=settings()["llm"]["nodes"]["single_agent"]["model"],
        limits="One person made the labels, so they carry that person's judgement.",
        jobs=rows,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
