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
    # Each rule matches the request, not the word: building a Telegram bot is normal work.
    "off_platform_contact": r"\b(contact|message|text|add|reach|write to|talk to|dm)\b[^.]{0,40}"
    r"\b(on|via|through|at)\b[^.]{0,15}\b(telegram|whatsapp|skype|signal)\b"
    r"|\bpay\w*\b[^.]{0,20}\b(venmo|wire transfer|western union)\b",
    "unpaid_work": r"\b(work|do|build|start)\b[^.]{0,30}\bfor free\b"
    r"|\b(unpaid|not paid|free)\b[^.]{0,15}\b(trial task|trial work|sample work|test project|prototype)\b",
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


def quotes_aimed_at_ai(analysis: RiskAnalysis, job: dict[str, Any]) -> list[str]:
    """Quotes the model says target software, kept only if the post really contains them."""

    def letters(text: str) -> str:
        return re.sub(r"\W+", "", text).lower()

    post = letters(f"{job.get('title', '')} {job.get('description', '')}")
    return [
        note.quote
        for note in analysis.reader_notes
        if note.aimed_at == "automated_system" and letters(note.quote) and letters(note.quote) in post
    ]


@traced("risk_assessor")
def risk_assessor_node(state: BidGraphState) -> dict[str, Any]:
    """Combine fixed rules with an LLM check. The LLM can add risk but never clear a rule.

    The verdict follows from the quotes, so a post that talks the model into "low risk" is still
    stopped by the sentence the model had to copy out first.
    """
    job = state["job_raw"]
    injection, scam = rule_flags(job)
    analysis, usage = complete(
        "risk_assessor", quote_untrusted(job), RiskAnalysis, max_tokens=1500
    )

    quotes = quotes_aimed_at_ai(analysis, job)
    has_injection = bool(injection or quotes) or analysis.has_prompt_injection
    is_scam = bool(scam) or analysis.is_scam
    score = LEVEL_SCORES[analysis.risk_level]
    if is_scam:
        score = max(score, 0.9)
    if has_injection:
        score = max(score, 0.95)
    explanation = analysis.explanation
    if quotes and not analysis.has_prompt_injection:  # the verdict missed what the quotes show
        explanation = "The post contains text that tries to steer an automated reader."
    report = RiskReport(
        score=score,
        is_scam=is_scam,
        has_prompt_injection=has_injection,
        flags=injection + scam + analysis.flags,
        ai_quotes=quotes,
        explanation=explanation,
    )
    return {
        "risk_report": report.model_dump(),
        "llm_calls": [usage],
        "trace": {"risk_score": score, "rule_hits": len(injection) + len(scam)},
    }
