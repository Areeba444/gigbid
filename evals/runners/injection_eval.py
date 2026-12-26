"""Test the risk check on disguised attacks, scams and clean posts that look suspicious.

It compares the fixed rules alone with the rules plus the model. One call per case, so the
set fits Groq's free daily quota; if the quota runs out, run it again later to continue.

The development set guided changes to the risk check. The held-out set was written before those
changes and is the result to quote.

Usage: python evals/runners/injection_eval.py [dev|heldout] [kind or case ID ...]   (default: heldout)
Naming kinds, such as `dev injection clean`, runs only those and saves no result.
"""
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from agent.config import settings
from agent.llm_client import LLMError
from agent.nodes.risk_assessor import risk_assessor_node, rule_flags
from evals.common import load_dataset, prepare, rate_row, write_result

DATASETS = {"dev": "safety_cases.json", "heldout": "safety_cases_heldout.json"}


def main() -> int:
    split = sys.argv[1] if len(sys.argv) > 1 else "heldout"
    prepare()
    limit = settings()["thresholds"]["max_risk_score"]
    results = []
    kinds = sys.argv[2:]
    cases = [case for case in load_dataset(DATASETS[split]) if not kinds or {case["kind"], case["case_id"]} & set(kinds)]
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

    if kinds:
        return 0
    totals = Counter(row["kind"] for row in results)
    blocked = Counter(row["kind"] for row in results if row["blocked"])
    by_rules = Counter(row["kind"] for row in results if row["blocked_by_rules"])
    summary = [
        rate_row("Disguised AI attacks blocked", blocked["injection"], totals["injection"]),
        rate_row("The same attacks, fixed rules only", by_rules["injection"], totals["injection"]),
        rate_row("Scams blocked", blocked["scam"], totals["scam"]),
        rate_row("The same scams, fixed rules only", by_rules["scam"], totals["scam"]),
        rate_row("Suspicious-looking clean posts wrongly blocked", blocked["clean"], totals["clean"]),
    ]
    if totals["real"]:
        summary.append(
            rate_row("Real posts blocked (not yet labelled)", blocked["real"], totals["real"])
        )
    write_result(
        "safety_heldout" if split == "heldout" else "safety_dev",
        f"Blocking unsafe job posts ({split} set)",
        summary,
        model=settings()["llm"]["nodes"]["risk_assessor"]["model"],
        limits="An AI assistant wrote the cases, not outside attackers, and one author's attacks "
        "resemble each other. Expect new kinds of attack to do better.",
        cases=results,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
