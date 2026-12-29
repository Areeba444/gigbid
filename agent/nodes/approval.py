from typing import Any

from langgraph.types import interrupt

from agent.approvals import proposal_fingerprint, sign_approval
from agent.handoffs import HumanDecision
from agent.marketplace_port import get_marketplace_port
from agent.nodes.common import traced
from agent.state import BidGraphState


def fingerprint(state: BidGraphState) -> str:
    draft = state["proposal_draft"]
    return proposal_fingerprint(
        state["job_id"],
        draft["cover_letter"],
        draft["screening_answers"],
        state["price_quote"]["bid_amount_usd"],
    )


def review_payload(state: BidGraphState) -> dict[str, Any]:
    keys = (
        "job_id",
        "proposal_draft",
        "price_quote",
        "evidence_items",
        "claim_checks",
        "risk_report",
        "fit_report",
        "compliance_verdict",
    )
    return {
        **{key: state.get(key) for key in keys},
        "title": state["job_raw"].get("title", ""),
        "critique": (state.get("critique_history") or [None])[-1],
    }


@traced("approval_gate")
def approval_gate_node(state: BidGraphState) -> dict[str, Any]:
    """Pause until a person decides. An edit is re-checked and shown to them again."""
    decision = HumanDecision.model_validate(interrupt(review_payload(state)))
    base = {"human_feedback": decision.feedback, "trace": {"human_action": decision.action}}

    if decision.action == "reject":
        return {**base, "approval_status": "rejected", "status": "rejected"}
    if decision.action == "edit":
        text = (decision.edited_cover_letter or "").strip()
        draft = {**state["proposal_draft"], **({"cover_letter": text} if text else {})}
        # The claim checks described the old text, so they no longer apply.
        return {**base, "approval_status": "edited", "proposal_draft": draft, "claim_checks": []}
    return {
        **base,
        "approval_status": "approved",
        "approved_fingerprint": fingerprint(state),
        "status": "submitting",
    }


@traced("submission")
def submission_node(state: BidGraphState) -> dict[str, Any]:
    """Submit once, and only the exact content a person approved."""
    approved = state.get("approved_fingerprint")
    if state.get("approval_status") != "approved" or approved != fingerprint(state):
        raise PermissionError("Refusing to submit: this exact proposal was not approved.")
    if state["job_raw"].get("category") == "pasted":
        # A real job from another site. The person sends it there, so nothing is simulated.
        return {
            "submission_result": {"status": "ready_to_copy"},
            "status": "approved",
            "trace": {"result": "ready_to_copy"},
        }
    draft, user_id = state["proposal_draft"], state.get("user_id", "default")
    # A marketplace error stops the run here, so a retry resumes at this step. The same approval
    # always produces the same key, so that retry cannot pay twice.
    result = get_marketplace_port().submit_proposal(
        job_id=state["job_id"],
        bid_amount_usd=state["price_quote"]["bid_amount_usd"],
        cover_letter=draft["cover_letter"],
        screening_answers=draft["screening_answers"],
        idempotency_key=f"submit-{user_id}-{approved[:32]}",
        user_id=user_id,
        approval_signature=sign_approval(approved),
    )
    return {
        "submission_result": result,
        "status": "submitted",
        "trace": {"result": result.get("status", "unknown")},
    }
