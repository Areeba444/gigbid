from typing import Any

from agent.config import settings
from agent.handoffs import Critique, CritiqueText
from agent.llm_client import complete
from agent.nodes.common import quote_untrusted, traced
from agent.state import BidGraphState


@traced("critic")
def critic_node(state: BidGraphState) -> dict[str, Any]:
    """Apply hard checks first; ask the LLM about quality only once those pass."""
    letter = state["proposal_draft"]["cover_letter"]
    words = len(letter.split())
    shortest, longest = settings()["limits"]["cover_letter_words"]
    unsupported = [check for check in state["claim_checks"] if not check["supported"]]

    problems = [
        f'Remove or correct this unsupported claim: "{check["claim"]}" ({check["reason"]})'
        for check in unsupported
    ]
    if not shortest <= words <= longest:
        problems.append(f"The letter has {words} words; keep it between {shortest} and {longest}.")

    calls = []
    if problems:
        approved, feedback = False, "\n".join(problems)
    else:
        content = f"{quote_untrusted(state['job_raw'])}\n\nPROPOSAL\n{letter}"
        text, usage = complete("critic", content, CritiqueText)
        approved, feedback = text.approved, text.feedback
        calls = [usage]

    critique = Critique(
        approved=approved,
        feedback=feedback,
        word_count=words,
        unsupported_claims=len(unsupported),
        iteration=len(state.get("critique_history") or []) + 1,
    )
    return {
        "critique_history": [critique.model_dump()],
        "llm_calls": calls,
        "trace": {"approved": approved, "iteration": critique.iteration},
    }
