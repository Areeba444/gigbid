from typing import Any

from agent.marketplace_port import get_marketplace_port
from agent.nodes.common import traced
from agent.state import BidGraphState


@traced("scout")
def scout_node(state: BidGraphState) -> dict[str, Any]:
    """Load the job, unless the caller already supplied it."""
    job = state.get("job_raw") or get_marketplace_port().get_job(state["job_id"])
    # Labels exist only for evaluation. No node may see them.
    job = {key: value for key, value in job.items() if key != "gold_labels"}
    return {"job_raw": job, "job_id": job["job_id"], "status": "running"}
