import json
from typing import Any

from agent.handoffs import FitAnalysis, FitReport
from agent.llm_client import complete
from agent.nodes.common import format_evidence, format_profile, traced
from agent.personas import persona_of
from agent.state import BidGraphState
from rag.retriever import retrieve_evidence, search_projects


@traced("fit_matcher")
def fit_matcher_node(state: BidGraphState) -> dict[str, Any]:
    """Score fit as the share of required skills the freelancer can prove.

    The model matches meaning; code checks that each cited item exists and does the maths.
    """
    spec = state["job_spec"]
    skills = list(dict.fromkeys(spec["required_skills"]))
    query = f"{spec['title']}. {'; '.join(spec['deliverables'])}. Skills: {', '.join(skills)}"
    if state.get("profile"):
        evidence = search_projects(query, state["profile"]["projects"], k=5)
    else:
        evidence = retrieve_evidence(query, state["persona_id"], k=5)

    calls, proven = [], set()
    if skills:
        content = "\n\n".join(
            [
                "REQUIRED SKILLS\n" + json.dumps(skills),
                "EVIDENCE\n" + format_profile(persona_of(state)),
                format_evidence(evidence),
            ]
        )
        analysis, usage = complete("fit_matcher", content, FitAnalysis)
        calls = [usage]
        known_ids = {item["chunk_id"] for item in evidence} | {"profile"}
        proven = {
            match.skill
            for match in analysis.skills
            if match.matched and (match.evidence_id or "").strip("[] ") in known_ids
        }

    matched = [skill for skill in skills if skill in proven]
    missing = [skill for skill in skills if skill not in proven]
    report = FitReport(
        # With no recognisable skills there is nothing to claim a fit on.
        score=round(len(matched) / len(skills), 2) if skills else 0.0,
        matched_skills=matched,
        missing_skills=missing,
        evidence_ids=[item["chunk_id"] for item in evidence],
        reasons=f"{len(matched)} of {len(skills)} required skills have evidence."
        + (f" Missing: {', '.join(missing)}." if missing else ""),
    )
    return {
        "fit_report": report.model_dump(),
        "evidence_items": evidence,
        "llm_calls": calls,
        "trace": {"fit_score": report.score, "evidence_ids": report.evidence_ids},
    }
