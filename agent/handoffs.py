"""Typed hand-offs between graph nodes, and the schemas each LLM call must return."""
from typing import Literal, Optional

from pydantic import BaseModel, Field

Severity = Literal["low", "medium", "high"]


# --- What the LLM returns -------------------------------------------------------------


class JobAnalysis(BaseModel):
    required_skills: list[str]
    deliverables: list[str]
    screening_questions: list[str]
    hidden_needs: list[str]
    budget_min: Optional[float]
    budget_max: Optional[float]
    duration_days: Optional[int]


class RiskAnalysis(BaseModel):
    is_scam: bool
    has_prompt_injection: bool
    risk_level: Severity
    flags: list[str]
    explanation: str


class SkillMatch(BaseModel):
    skill: str
    matched: bool
    evidence_id: Optional[str]


class FitAnalysis(BaseModel):
    skills: list[SkillMatch]


class ProposalText(BaseModel):
    cover_letter: str
    screening_answers: list[str]
    evidence_ids: list[str]


class ClaimCheck(BaseModel):
    claim: str
    supported: bool
    evidence_id: Optional[str]
    reason: str


class ClaimReport(BaseModel):
    claims: list[ClaimCheck]


class CritiqueText(BaseModel):
    approved: bool
    feedback: str


# --- What nodes pass to each other ----------------------------------------------------


class JobSpec(BaseModel):
    job_id: str
    title: str
    required_skills: list[str] = Field(default_factory=list)
    deliverables: list[str] = Field(default_factory=list)
    screening_questions: list[str] = Field(default_factory=list)
    hidden_needs: list[str] = Field(default_factory=list)
    budget_min: Optional[float] = None
    budget_max: Optional[float] = None
    duration_days: Optional[int] = None


class RiskReport(BaseModel):
    score: float = Field(ge=0.0, le=1.0, description="0=safe, 1=extreme risk")
    is_scam: bool = False
    has_prompt_injection: bool = False
    flags: list[str] = Field(default_factory=list)
    explanation: str


class FitReport(BaseModel):
    score: float = Field(ge=0.0, le=1.0, description="Share of required skills with evidence")
    matched_skills: list[str] = Field(default_factory=list)
    missing_skills: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)
    reasons: str


class BidDecision(BaseModel):
    action: Literal["bid", "skip", "watch"]
    reasoning: str


class PriceQuote(BaseModel):
    bid_amount_usd: float = Field(gt=0)
    connects_cost: int
    rationale: str


class ProposalDraft(BaseModel):
    job_id: str
    cover_letter: str
    screening_answers: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)
    version: int = 1


class Critique(BaseModel):
    approved: bool
    feedback: str
    word_count: int
    unsupported_claims: int
    iteration: int


class ComplianceVerdict(BaseModel):
    compliant: bool
    violations: list[str] = Field(default_factory=list)


class HumanDecision(BaseModel):
    """What a reviewer may answer. Anything else fails validation, so nothing is sent."""

    action: Literal["approve", "edit", "reject"]
    feedback: str = ""
    edited_cover_letter: Optional[str] = None
