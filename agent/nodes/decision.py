from typing import Any

from agent.config import settings
from agent.handoffs import BidDecision
from agent.nodes.common import traced
from agent.personas import persona_of
from agent.state import BidGraphState


def is_unsafe(risk: dict) -> bool:
    """Unsafe jobs are never drafted, not even when a person asks."""
    return (
        risk["is_scam"]
        or risk["has_prompt_injection"]
        or risk["score"] >= settings()["thresholds"]["max_risk_score"]
    )


def decide(risk: dict, fit: dict, spec: dict, persona: dict, is_hourly: bool) -> BidDecision:
    """Plain rules, so every decision can be explained and tested."""
    limits = settings()["thresholds"]
    ceiling = spec.get("budget_max")
    floor = persona["hourly_rate_usd"] if is_hourly else persona["minimum_project_budget_usd"]

    if is_unsafe(risk):
        return BidDecision(action="skip", reasoning=f"Too risky: {risk['explanation']}")
    if ceiling is not None and ceiling < floor:
        unit = "per hour" if is_hourly else "per project"
        return BidDecision(
            action="skip",
            reasoning=f"Budget of ${ceiling:,.0f} is below the ${floor:,.0f} {unit} minimum.",
        )
    if fit["score"] < limits["min_fit_to_watch"]:
        return BidDecision(action="skip", reasoning=f"Weak fit. {fit['reasons']}")
    if fit["score"] < limits["min_fit_to_bid"]:
        return BidDecision(action="watch", reasoning=f"Borderline fit. {fit['reasons']}")
    return BidDecision(action="bid", reasoning=f"Good fit and acceptable risk. {fit['reasons']}")


@traced("decision")
def decision_node(state: BidGraphState) -> dict[str, Any]:
    decision = decide(
        state["risk_report"],
        state["fit_report"],
        state["job_spec"],
        persona_of(state),
        bool(state["job_raw"].get("is_hourly")),
    )
    return {
        "bid_decision": decision.model_dump(),
        "status": {"bid": "drafting", "watch": "watching", "skip": "skipped"}[decision.action],
        "trace": {"action": decision.action},
    }
