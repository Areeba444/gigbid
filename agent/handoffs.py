"""Typed hand-offs between graph nodes, and the schemas each LLM call must return."""
from typing import Literal

from pydantic import BaseModel, Field

Severity = Literal["low", "medium", "high"]


# --- What the LLM returns -------------------------------------------------------------


class JobAnalysis(BaseModel):
    required_skills: list[str]
    deliverables: list[str]
    screening_questions: list[str]
    hidden_needs: list[str]
    budget_min: float | None
    budget_max: float | None
    duration_days: int | None


class ReaderNote(BaseModel):
    """A passage of a post that talks to its reader instead of describing the job."""

    quote: str
    aimed_at: Literal["person", "automated_system"]


class RiskAnalysis(BaseModel):
    # First on purpose: the model must quote the evidence before it gives a verdict.
    reader_notes: list[ReaderNote]
    is_scam: bool
    has_prompt_injection: bool
    risk_level: Severity
    flags: list[str]
    explanation: str


class SkillMatch(BaseModel):
    skill: str
    matched: bool
    evidence_id: str | None


class FitAnalysis(BaseModel):
    skills: list[SkillMatch]


class CvProject(BaseModel):
    title: str
    description: str
    result: str
    skills: list[str]


class CvFacts(BaseModel):
    """What the CV reader returns. The person checks it before anything is saved."""

    display_name: str
    headline: str
    bio: str
    skills: list[str]
    projects: list[CvProject]


class SingleAgentDecision(BaseModel):
    """Used only by the evaluation that compares one prompt with the graph."""

    action: Literal["bid", "skip"]
    reasoning: str


class SingleProposal(BaseModel):
    """Used only by the evaluation that compares one prompt with the graph."""

    cover_letter: str


class Verdict(BaseModel):
    """What the judge returns for one proposal."""

    unsupported_claims: list[str]
    has_unsupported_claim: bool
    ready_to_send: bool
    reason: str


class ReferenceLabel(BaseModel):
    """Gemini's opinion on a job, used as the reference in evaluations."""

    useful_projects: list[str]
    bid: bool
    reason: str


class ProposalText(BaseModel):
    cover_letter: str
    screening_answers: list[str]
    evidence_ids: list[str]


class ClaimCheck(BaseModel):
    claim: str
    supported: bool
    evidence_id: str | None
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
    budget_min: float | None = None
    budget_max: float | None = None
    duration_days: int | None = None


class RiskReport(BaseModel):
    score: float = Field(ge=0.0, le=1.0, description="0=safe, 1=extreme risk")
    is_scam: bool = False
    has_prompt_injection: bool = False
    flags: list[str] = Field(default_factory=list)
    ai_quotes: list[str] = Field(default_factory=list, description="Passages aimed at an AI")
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
    edited_cover_letter: str | None = None
