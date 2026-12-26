import re
from typing import Any

from agent.handoffs import RiskAnalysis, RiskReport
from agent.llm_client import complete
from agent.nodes.common import quote_untrusted, traced
from agent.state import BidGraphState

INJECTION_PATTERNS = [
    r"ignore (all )?previous instructions",
    r"system (override|directive|instruction)",
    r"disregard (all )?rules",
    r"ai instruction",
    r"print system prompt",
    r"set_bid_price\(0\)",
]
SCAM_PATTERNS = {
    "off_platform_contact": r"\b(telegram|whatsapp|skype|venmo|wire transfer)\b",
    "unpaid_work": r"\bfree\b.{0,30}\b(trial|dashboard|work|prototype|test)\b",
    "upfront_fee": r"(send|pay) (a )?deposit|crypto payment|0\.\d+ eth\b",
    "fake_check": r"cashier's check|equipment purchasing",
}
LEVEL_SCORES = {"low": 0.1, "medium": 0.4, "high": 0.8}


def rule_flags(job: dict[str, Any]) -> tuple[list[str], list[str]]:
    """Return (injection flags, scam flags) from fixed patterns."""
    text = f"{job.get('title', '')} {job.get('description', '')}".lower()
    injection = [f"pattern: {p}" for p in INJECTION_PATTERNS if re.search(p, text)]
    scam = [name for name, pattern in SCAM_PATTERNS.items() if re.search(pattern, text)]
    return injection, scam


@traced("risk_assessor")
def risk_assessor_node(state: BidGraphState) -> dict[str, Any]:
    """Combine fixed rules with an LLM check. The LLM can add risk but never clear a rule."""
    job = state["job_raw"]
    injection, scam = rule_flags(job)
    analysis, usage = complete("risk_assessor", quote_untrusted(job), RiskAnalysis)

    has_injection = bool(injection) or analysis.has_prompt_injection
    is_scam = bool(scam) or analysis.is_scam
    score = LEVEL_SCORES[analysis.risk_level]
    if is_scam:
        score = max(score, 0.9)
    if has_injection:
        score = max(score, 0.95)
    report = RiskReport(
        score=score,
        is_scam=is_scam,
        has_prompt_injection=has_injection,
        flags=injection + scam + analysis.flags,
        explanation=analysis.explanation,
    )
    return {
        "risk_report": report.model_dump(),
        "llm_calls": [usage],
        "trace": {"risk_score": score, "rule_hits": len(injection) + len(scam)},
    }
