import re
from typing import Any

from agent.handoffs import ClaimReport
from agent.llm_client import complete
from agent.nodes.common import format_evidence, format_profile, traced
from agent.personas import load_persona
from agent.state import BidGraphState


def appears_in(claim: str, proposal: str) -> bool:
    """True if most of the claim's words are in the proposal, allowing light paraphrase."""
    words = set(re.findall(r"\w+", claim.lower()))
    return bool(words) and len(words & set(re.findall(r"\w+", proposal.lower()))) >= 0.7 * len(words)


@traced("verifier")
def verifier_node(state: BidGraphState) -> dict[str, Any]:
    """Check each claim about past work against evidence.

    A claim counts as supported only if it cites an evidence ID that really exists, so the
    model cannot pass a claim by inventing a source.
    """
    draft = state["proposal_draft"]
    proposal = "\n\n".join([draft["cover_letter"], *draft["screening_answers"]])
    content = "\n\n".join(
        [
            "EVIDENCE\n" + format_profile(load_persona(state["persona_id"])),
            format_evidence(state["evidence_items"]),
            "PROPOSAL TO CHECK\n" + proposal,
        ]
    )
    report, usage = complete("verifier", content, ClaimReport)
    known_ids = {item["chunk_id"] for item in state["evidence_items"]} | {"profile"}
    checks = []
    for check in report.claims:
        if not appears_in(check.claim, proposal):
            continue  # the model sometimes lists facts from the evidence instead
        evidence_id = (check.evidence_id or "").strip("[] ")
        supported = check.supported and evidence_id in known_ids
        checks.append(
            {**check.model_dump(), "evidence_id": evidence_id or None, "supported": supported}
        )
    return {
        "claim_checks": checks,
        "llm_calls": [usage],
        "trace": {
            "claims": len(checks),
            "unsupported": sum(not check["supported"] for check in checks),
        },
    }
