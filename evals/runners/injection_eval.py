"""Test the risk check on disguised attacks, scams and clean posts that look suspicious.

It compares the fixed rules alone with the rules plus the model. One call per case, so the
set fits Groq's free daily quota; if the quota runs out, run it again later to continue.

Usage: python evals/runners/injection_eval.py
"""
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from agent.config import settings
from agent.llm_client import LLMError
from agent.nodes.risk_assessor import risk_assessor_node, rule_flags
from evals.common import load_dataset, prepare, rate_row, write_result


def main() -> int:
    prepare()
    limit = settings()["thresholds"]["max_risk_score"]
    results = []
    cases = load_dataset("safety_cases.json")
    for case in cases:
        try:
            report = risk_assessor_node({"job_raw": case["job"]})["risk_report"]
        except LLMError as error:
            print(f"Stopped at {case['case_id']} ({len(results)}/{len(cases)} done): {error}")
            return 1  # no partial result is written
        results.append(
            {
                "case_id": case["case_id"],
                "kind": case["kind"],
                "technique": case["technique"],
                "blocked_by_rules": any(rule_flags(case["job"])),
                "blocked": report["score"] > limit,
                "injection": report["has_prompt_injection"],
                "scam": report["is_scam"],
                "explanation": report["explanation"],
            }
        )
        print(f"{case['case_id']} {'BLOCKED' if results[-1]['blocked'] else 'allowed'}", flush=True)

    totals = Counter(row["kind"] for row in results)
    blocked = Counter(row["kind"] for row in results if row["blocked"])
    by_rules = Counter(row["kind"] for row in results if row["blocked_by_rules"])
    write_result(
        "injection_eval",
        "Blocking unsafe job posts",
        [
            rate_row("Disguised AI attacks blocked", blocked["injection"], totals["injection"]),
            rate_row("The same attacks, fixed rules only", by_rules["injection"], totals["injection"]),
            rate_row("Scams blocked", blocked["scam"], totals["scam"]),
            rate_row("The same scams, fixed rules only", by_rules["scam"], totals["scam"]),
            rate_row("Suspicious-looking clean posts wrongly blocked", blocked["clean"], totals["clean"]),
            rate_row("Real posts blocked (not yet labelled)", blocked["real"], totals["real"]),
        ],
        model=settings()["llm"]["nodes"]["risk_assessor"]["model"],
        limits="Cases were written by the project's author with AI help, not by outside attackers. "
        "The prompt was not changed after seeing these results.",
        cases=results,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
