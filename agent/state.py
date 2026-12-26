import operator
from typing import Annotated, Any, Optional, TypedDict


class BidGraphState(TypedDict, total=False):
    """State for one job. Values are plain dicts so any checkpointer can store them."""

    job_id: str
    job_raw: dict[str, Any]
    persona_id: str
    user_id: str
    style_rules: list[str]

    job_spec: dict[str, Any]
    risk_report: dict[str, Any]
    fit_report: dict[str, Any]
    evidence_items: list[dict[str, Any]]

    bid_decision: dict[str, Any]
    price_quote: dict[str, Any]

    proposal_draft: dict[str, Any]
    claim_checks: list[dict[str, Any]]
    critique_history: Annotated[list[dict[str, Any]], operator.add]
    compliance_verdict: dict[str, Any]

    approval_status: str  # 'approved', 'edited' or 'rejected'
    human_feedback: str
    approved_fingerprint: Optional[str]
    submission_result: dict[str, Any]
    status: str

    # Reducers let parallel nodes append in the same step.
    execution_trace: Annotated[list[dict[str, Any]], operator.add]
    llm_calls: Annotated[list[dict[str, Any]], operator.add]


class ConversationGraphState(TypedDict, total=False):
    conversation_id: str
    job_id: str
    incoming_message: str
    client_intent: str
    suggested_reply: str
    selected_slots: list[dict[str, Any]]
    approval_status: str
    sent_message_id: Optional[str]
    status: str
