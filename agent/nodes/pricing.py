from typing import Any

from agent.handoffs import PriceQuote
from agent.nodes.common import traced
from agent.personas import load_persona
from agent.state import BidGraphState

SHARE_OF_CEILING = 0.9


@traced("pricing")
def pricing_node(state: BidGraphState) -> dict[str, Any]:
    """Quote 90% of the client's ceiling, never below the freelancer's minimum."""
    job, spec = state["job_raw"], state["job_spec"]
    persona = load_persona(state["persona_id"])
    is_hourly = bool(job.get("is_hourly"))
    floor = float(persona["hourly_rate_usd" if is_hourly else "minimum_project_budget_usd"])
    ceiling = spec.get("budget_max")
    if ceiling:
        amount = max(floor, ceiling * SHARE_OF_CEILING)
        rationale = f"90% of the ${ceiling:,.0f} ceiling, with a ${floor:,.0f} minimum."
    else:
        amount = floor
        rationale = f"No budget was stated, so this is the ${floor:,.0f} minimum. Please review."
    quote = PriceQuote(
        bid_amount_usd=round(amount, 2),
        connects_cost=job.get("connects_cost", 8),
        rationale=rationale,
    )
    return {"price_quote": quote.model_dump(), "trace": {"bid_amount_usd": quote.bid_amount_usd}}
