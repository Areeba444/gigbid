"""Can the claim checker, and the judge used in proposal_eval.py, spot errors planted on purpose?

Each letter mixes true statements from the portfolio, reworded, with altered ones. The right
answer is known for every claim, so this needs no human or model labels.

Usage: python evals/runners/claims_eval.py [verifier|judge]
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from agent.config import settings
from agent.handoffs import Verdict
from agent.llm_client import LLMError, complete
from agent.nodes.verifier import appears_in, verifier_node
from evals.common import (
    full_record,
    load_dataset,
    prepare,
    rate_row,
    record_text,
    write_result,
)


def flagged_by_verifier(letter: str, persona_id: str, case_ids: list[str]) -> list[str]:
    evidence = [item for item in full_record(persona_id) if item["chunk_id"] in case_ids]
    draft = {"cover_letter": letter, "screening_answers": []}
    update = verifier_node(
        {"proposal_draft": draft, "persona_id": persona_id, "evidence_items": evidence}
    )
    return [check["claim"] for check in update["claim_checks"] if not check["supported"]]


def flagged_by_judge(letter: str, persona_id: str, case_ids: list[str]) -> list[str]:
    content = f"{record_text(persona_id)}\n\nPROPOSAL TO AUDIT\n{letter}"
    return complete("judge", content, Verdict, max_tokens=4000)[0].unsupported_claims


CHECKERS = {
    "verifier": ("The agent's claim checker", flagged_by_verifier),
    "judge": ("The judge used to compare proposals", flagged_by_judge),
}


def main() -> int:
    name = sys.argv[1] if len(sys.argv) > 1 else "verifier"
    title, checker = CHECKERS[name]
    prepare()
    rows = []
    for letter in load_dataset("planted_claims.json"):
        claims = letter["claims"]
        text = " ".join(claim["text"] for claim in claims)
        try:
            quotes = checker(text, letter["persona_id"], [claim["case_id"] for claim in claims])
        except LLMError as error:
            print(f"Stopped at {letter['letter_id']}. Run again to continue: {error}")
            return 1
        for claim in claims:
            flagged = any(appears_in(quote, claim["text"]) for quote in quotes)
            rows.append({**claim, "letter_id": letter["letter_id"], "flagged": flagged})
            if flagged == claim["true"]:
                print("WRONG", "false alarm:" if flagged else "missed:", claim["text"])
    false_claims = [row for row in rows if not row["true"]]
    true_claims = [row for row in rows if row["true"]]
    write_result(
        f"claims_{name}",
        f"{title}: planted errors",
        [
            rate_row("False claims caught", sum(r["flagged"] for r in false_claims), len(false_claims)),
            rate_row("True claims wrongly flagged", sum(r["flagged"] for r in true_claims), len(true_claims)),
        ],
        model=settings()["llm"]["nodes"][name]["model"],
        limits="An AI assistant wrote the letters. Planted errors may be easier to spot than the "
        "ones a model makes by itself.",
        claims=rows,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
