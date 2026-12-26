from typing import Any

from agent.handoffs import JobAnalysis, JobSpec
from agent.llm_client import complete
from agent.nodes.common import quote_untrusted, traced
from agent.state import BidGraphState


@traced("analyst")
def analyst_node(state: BidGraphState) -> dict[str, Any]:
    """Turn a free-text job post into a JobSpec. Marketplace fields beat extracted ones."""
    job = state["job_raw"]
    analysis, usage = complete("analyst", quote_untrusted(job), JobAnalysis)
    budget = job.get("budget") or {}
    spec = JobSpec(
        job_id=job["job_id"],
        title=job.get("title", ""),
        required_skills=job.get("required_skills") or analysis.required_skills,
        deliverables=analysis.deliverables,
        screening_questions=job.get("screening_questions") or analysis.screening_questions,
        hidden_needs=analysis.hidden_needs,
        budget_min=budget.get("min") or analysis.budget_min,
        budget_max=budget.get("max") or analysis.budget_max,
        duration_days=job.get("duration_days") or analysis.duration_days,
    )
    return {
        "job_spec": spec.model_dump(),
        "llm_calls": [usage],
        "trace": {"skills": spec.required_skills},
    }
