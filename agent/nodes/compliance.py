import re
from typing import Any

from agent.handoffs import ComplianceVerdict
from agent.nodes.common import traced
from agent.state import BidGraphState

REDACTIONS = {
    "email address": r"[\w.+-]+@[\w-]+\.[\w.-]+",
    "phone number": r"(?<!\w)(?:\+?\d{1,3}[-.\s]?)?\(?\d{3}\)?[-.\s]\d{3}[-.\s]?\d{4}\b",
    "messaging handle": r"(?i)\b(?:telegram|whatsapp|skype)\b[:\s]+@?[\w.+-]*\d[\w.+-]*|(?<!\w)@\w{4,}",
}
GUARANTEE = r"(?i)\b(?:100%\s+)?guaranteed?\b"


def redact(text: str) -> tuple[str, list[str]]:
    """Remove contact details; return the clean text and what was found."""
    found = []
    for name, pattern in REDACTIONS.items():
        text, count = re.subn(pattern, "[removed]", text)
        if count:
            found.append(f"Removed {name}")
    return text, found


@traced("compliance")
def compliance_node(state: BidGraphState) -> dict[str, Any]:
    """Enforce marketplace policy on every field that would be sent, by rule."""
    draft = dict(state["proposal_draft"])
    draft["cover_letter"], violations = redact(draft["cover_letter"])
    answers = []
    for answer in draft["screening_answers"]:
        clean, found = redact(answer)
        answers.append(clean)
        violations += found
    draft["screening_answers"] = answers
    if re.search(GUARANTEE, " ".join([draft["cover_letter"], *answers])):
        violations.append("Contains a guarantee: please reword before approving")
    verdict = ComplianceVerdict(compliant=not violations, violations=violations)
    return {
        "proposal_draft": draft,
        "compliance_verdict": verdict.model_dump(),
        "trace": {"violations": len(violations)},
    }
