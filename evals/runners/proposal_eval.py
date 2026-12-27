"""Do the graph's extra steps make better proposals than one prompt?

  python evals/runners/proposal_eval.py write    both systems write for the same 21 test jobs
  python evals/runners/proposal_eval.py judge    Gemini checks all 42 against the full portfolio

Both systems use the same writer model, and the judge never sees which one wrote a proposal.
claims_eval.py measures how well the judge spots errors whose answer is known. Every reply is cached, so after a quota stop the same command continues.
"""
import json
import random
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from agent.config import settings
from agent.handoffs import SingleProposal, Verdict
from agent.llm_client import LLMError, complete
from agent.nodes.analyst import analyst_node
from agent.nodes.common import (
    clean_for_client,
    format_evidence,
    format_profile,
    quote_untrusted,
)
from agent.nodes.critic import critic_node
from agent.nodes.fit_matcher import fit_matcher_node
from agent.nodes.verifier import verifier_node
from agent.nodes.writer import writer_node
from agent.personas import load_persona
from evals.common import (
    DATASETS,
    load_dataset,
    paired_p_value,
    prepare,
    rate_row,
    record_text,
    test_jobs,
    write_result,
)
from rag.retriever import retrieve_evidence

JOBS_PER_PERSONA = 7  # keeps the run inside the free daily quota
PROPOSALS = "proposals.json"


def write_with_graph(job: dict[str, Any]) -> tuple[str, list[dict]]:
    """The graph's own nodes. Risk, decision and price are left out: they do not write."""
    state: dict[str, Any] = {
        "job_raw": job,
        "persona_id": job["target_persona"],
        "critique_history": [],
    }
    calls: list[dict] = []

    def run(node) -> None:
        update = node(state)
        calls.extend(update.pop("llm_calls", []))
        state["critique_history"] = state["critique_history"] + update.pop("critique_history", [])
        state.update(update)

    run(analyst_node)
    run(fit_matcher_node)
    for _ in range(settings()["limits"]["max_revisions"] + 1):
        for node in (writer_node, verifier_node, critic_node):
            run(node)
        if state["critique_history"][-1]["approved"]:
            break
    return state["proposal_draft"]["cover_letter"], calls


def write_with_one_prompt(job: dict[str, Any]) -> tuple[str, list[dict]]:
    query = f"{job['title']}. {job['description']} {' '.join(job['skill_tags'])}"
    evidence = retrieve_evidence(query, job["target_persona"])
    content = "\n\n".join(
        [
            quote_untrusted(job),
            "EVIDENCE\n" + format_profile(load_persona(job["target_persona"])),
            format_evidence(evidence),
        ]
    )
    text, usage = complete("single_writer", content, SingleProposal)
    return clean_for_client(text.cover_letter, evidence), [usage]


SYSTEMS = {"graph": write_with_graph, "single prompt": write_with_one_prompt}


def write() -> int:
    proposals, jobs = [], test_jobs(JOBS_PER_PERSONA)
    for number, job in enumerate(jobs, 1):
        for system, writer in SYSTEMS.items():
            try:
                letter, calls = writer(job)
            except LLMError as error:
                print(f"Stopped at job {number}/{len(jobs)}, {system}: {error}")
                return 1
            proposals.append(
                {
                    "job_id": job["job_id"],
                    "system": system,
                    "cover_letter": letter,
                    "calls": len(calls),
                    "cost_usd": round(sum(call["cost_usd"] for call in calls), 6),
                }
            )
        print(f"job {number}/{len(jobs)}", flush=True)
    random.Random(7).shuffle(proposals)  # IDs then reveal nothing about the system
    for number, proposal in enumerate(proposals, 1):
        proposal["proposal_id"] = f"p{number:02d}"
    (DATASETS / PROPOSALS).write_text(
        json.dumps(proposals, indent=1, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return 0


def judge() -> int:
    jobs = {job["job_id"]: job for job in test_jobs(JOBS_PER_PERSONA)}
    rows = []
    for proposal in load_dataset(PROPOSALS):
        job = jobs[proposal["job_id"]]
        content = "\n\n".join(
            [
                quote_untrusted(job),
                record_text(job["target_persona"]),
                "PROPOSAL TO AUDIT\n" + proposal["cover_letter"],
            ]
        )
        try:
            verdict, _ = complete("judge", content, Verdict, max_tokens=4000)
        except LLMError as error:
            print(f"Stopped after {len(rows)} proposals: {error}")
            return 1
        rows.append({**{k: v for k, v in proposal.items() if k != "cover_letter"}, **verdict.model_dump()})
        print(proposal["proposal_id"], flush=True)

    summary, by_job = [], defaultdict(dict)
    for row in rows:
        by_job[row["job_id"]][row["system"]] = row
    for system in SYSTEMS:
        own = [row for row in rows if row["system"] == system]
        clean = sum(not row["has_unsupported_claim"] for row in own)
        ready = sum(row["ready_to_send"] for row in own)
        summary += [
            rate_row(f"No unsupported claim, {system}", clean, len(own)),
            rate_row(f"Ready to send, {system}", ready, len(own)),
            {
                "label": f"Writing cost per proposal, {system}",
                "value": f"${sum(row['cost_usd'] for row in own) / len(own):.4f}",
                "note": f"{sum(row['calls'] for row in own) / len(own):.1f} model calls",
            },
        ]
    for label, good in (
        ("No unsupported claim", lambda row: not row["has_unsupported_claim"]),
        ("Ready to send", lambda row: row["ready_to_send"]),
    ):
        pairs = [tuple(good(systems[name]) for name in SYSTEMS) for systems in by_job.values()]
        graph, single = pairs.count((True, False)), pairs.count((False, True))
        p_value = paired_p_value(graph, single)
        summary.append(
            {
                "label": f"{label}, jobs where only one system managed it",
                "value": f"graph {graph}, single prompt {single}",
                "note": f"Exact paired test p = {p_value:.2f}. "
                + ("A real difference is likely." if p_value < 0.05 else "Too close to call."),
            }
        )

    write_result(
        "proposal_quality",
        f"Proposals: the graph against one prompt ({len(by_job)} test jobs)",
        summary,
        judge=settings()["llm"]["nodes"]["judge"]["model"],
        limits="A model judged these and no person has checked them. See the planted-error test for "
        "how often this judge is right.",
        proposals=rows,
    )
    return 0


if __name__ == "__main__":
    commands = {"write": write, "judge": judge}
    if len(sys.argv) != 2 or sys.argv[1] not in commands:
        sys.exit(__doc__)
    prepare()
    sys.exit(commands[sys.argv[1]]())
