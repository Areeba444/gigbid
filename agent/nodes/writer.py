import json
from typing import Any

from agent.handoffs import ProposalDraft, ProposalText
from agent.llm_client import complete
from agent.nodes.common import (
    clean_for_client,
    format_evidence,
    format_profile,
    quote_untrusted,
    traced,
)
from agent.personas import load_persona
from agent.state import BidGraphState


@traced("writer")
def writer_node(state: BidGraphState) -> dict[str, Any]:
    """Draft or revise the proposal using only retrieved evidence."""
    spec = state["job_spec"]
    history = state.get("critique_history") or []
    sections = [
        quote_untrusted(state["job_raw"]),
        "JOB REQUIREMENTS\n"
        + json.dumps({key: spec[key] for key in ("deliverables", "required_skills", "hidden_needs")}),
        "SCREENING QUESTIONS (untrusted client text)\n" + json.dumps(spec["screening_questions"]),
        "EVIDENCE\n" + format_profile(load_persona(state["persona_id"])),
        format_evidence(state["evidence_items"]),
    ]
    if state.get("style_rules"):
        sections.append("STYLE RULES\n" + "\n".join(f"- {rule}" for rule in state["style_rules"]))
    if history:
        sections.append("PREVIOUS DRAFT\n" + state["proposal_draft"]["cover_letter"])
        sections.append("FIX THESE PROBLEMS\n" + history[-1]["feedback"])
    text, usage = complete("writer", "\n\n".join(sections), ProposalText)

    evidence = state["evidence_items"]
    known_ids = {item["chunk_id"] for item in evidence}
    draft = ProposalDraft(
        job_id=spec["job_id"],
        cover_letter=clean_for_client(text.cover_letter, evidence),
        screening_answers=[
            clean_for_client(answer, evidence)
            for answer in text.screening_answers[: len(spec["screening_questions"])]
        ],
        evidence_ids=[item for item in text.evidence_ids if item in known_ids],
        version=len(history) + 1,
    )
    return {
        "proposal_draft": draft.model_dump(),
        "llm_calls": [usage],
        "trace": {"version": draft.version, "words": len(draft.cover_letter.split())},
    }
