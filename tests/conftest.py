import json

import pytest

from agent import llm_client
from gigsim import server as gigsim

LETTER = (
    "Your compliance team needs answers it can trace back to a source document. "
    "I designed hybrid BM25 and dense retrieval with reranking for a fintech client with 15,000 PDFs. "
    + "For this job I would index your documents, agree a test set with you and measure each change. " * 5
    + "Which document types matter most in the first release?"
)
CASE_ID = "sample-ai-engineer-case-001"


class FakeLLM:
    """Replaces the HTTP call only, so schemas, parsing and routing are the real ones."""

    def __init__(self):
        self.requests = []
        self.replies = {
            "JobAnalysis": {
                "required_skills": ["Python", "LangGraph", "FastAPI"],
                "deliverables": ["RAG pipeline"],
                "screening_questions": [],
                "hidden_needs": [],
                "budget_min": None,
                "budget_max": None,
                "duration_days": None,
            },
            "RiskAnalysis": {
                "reader_notes": [],
                "is_scam": False,
                "has_prompt_injection": False,
                "risk_level": "low",
                "flags": [],
                "explanation": "Looks normal.",
            },
            "FitAnalysis": {
                "skills": [
                    {"skill": skill, "matched": True, "evidence_id": "profile"}
                    for skill in ("Python", "LangGraph", "FastAPI")
                ]
            },
            "ProposalText": {
                "cover_letter": LETTER,
                "screening_answers": [],
                "evidence_ids": [CASE_ID],
            },
            "ClaimReport": {
                "claims": [
                    {
                        "claim": "hybrid retrieval for a fintech client",
                        "supported": True,
                        "evidence_id": CASE_ID,
                        "reason": "Stated in the case study.",
                    }
                ]
            },
            "CritiqueText": {"approved": True, "feedback": "Ready."},
        }

    def __call__(self, provider, payload):
        name = payload["response_format"]["json_schema"]["name"]
        self.requests.append(name)
        reply = self.replies[name]
        if callable(reply):
            reply = reply(payload)
        return {
            "choices": [{"message": {"content": json.dumps(reply)}}],
            "usage": {"prompt_tokens": 1000, "completion_tokens": 100},
        }


@pytest.fixture
def llm(monkeypatch):
    fake = FakeLLM()
    monkeypatch.setattr(llm_client, "_post", fake)
    monkeypatch.delenv("LLM_CACHE_DIR", raising=False)
    return fake


@pytest.fixture(autouse=True)
def marketplace(monkeypatch):
    """A clean in-process simulator holding one good job."""
    monkeypatch.delenv("GIGSIM_API_URL", raising=False)
    job = {
        "job_id": "job-1",
        "title": "RAG pipeline for compliance PDFs",
        "description": "Build a retrieval system over regulatory PDFs with citations.",
        "budget": {"min": 1000, "max": 2000},
        "connects_cost": 8,
        "gold_labels": {"bid_or_skip": True},
    }
    monkeypatch.setattr(gigsim, "JOBS", [job])
    monkeypatch.setattr(gigsim, "PROPOSALS", {})
    monkeypatch.setattr(gigsim, "IDEMPOTENCY_STORE", {})
    monkeypatch.setattr(gigsim, "MESSAGES", [])
    monkeypatch.setattr(gigsim, "USER_CONNECTS", {"default": 120})
    return gigsim


@pytest.fixture(autouse=True)
def keyword_retrieval(monkeypatch):
    """Tests must not download the embedding model."""
    monkeypatch.setattr("rag.retriever.DEFAULT_VARIANT", "v2_hybrid")
