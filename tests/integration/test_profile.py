import json

import pytest

from agent.personas import load_persona
from apps.api import main
from tests.integration.test_api import client, open_app, start, wait  # noqa: F401

PROFILE = {
    "display_name": "Sam Lee",
    "headline": "Python developer",
    "bio": "Builds data tools.",
    "skills": ["Python", "FastAPI", "python"],
    "hourly_rate_usd": 15,
    "minimum_project_budget_usd": 1500,
    "projects": [
        {
            "title": "Timetable clash finder",
            "description": "Built a FastAPI service that finds clashes in course timetables.",
            "result": "Used by 3 departments",
            "skills": ["Python", "FastAPI"],
        }
    ],
}


def save(client, **changes):  # noqa: F811
    return client.put("/api/profile", json={**PROFILE, **changes})


def test_saving_a_profile_selects_it(client):  # noqa: F811
    assert client.get("/api/profile").json() == {"profile": None}
    assert client.put("/api/persona", json={"persona_id": "own"}).status_code == 409
    assert save(client).json()["profile"]["skills"] == ["Python", "FastAPI"]
    session = client.post("/api/session").json()
    assert session["persona_id"] == session["personas"][0]["persona_id"] == "own"
    assert len(session["personas"]) == 4


@pytest.mark.parametrize(
    "changes",
    [{"projects": []}, {"skills": []}, {"skills": [" "]}, {"hourly_rate_usd": 0}, {"display_name": "x" * 81},
     {"projects": PROFILE["projects"] * 21}],
)  # fmt: skip
def test_bad_profiles_are_refused(client, changes):  # noqa: F811
    assert save(client, **changes).status_code == 422


def test_every_model_step_uses_only_the_visitors_facts(client, llm, monkeypatch):  # noqa: F811
    from agent import llm_client

    sent = {}

    def spy(provider, payload):
        sent[payload["response_format"]["json_schema"]["name"]] = payload["messages"][1]["content"]
        return llm(provider, payload)

    monkeypatch.setattr(llm_client, "_post", spy)
    llm.replies["ClaimReport"]["claims"][0].update(evidence_id="own-project-001")
    save(client)
    run = wait(client, start(client))
    assert run["status"] == "waiting_approval"
    sample = load_persona("sample-ai-engineer")
    for step in ("FitAnalysis", "ProposalText", "ClaimReport"):
        assert "Timetable clash finder" in sent[step] and "Builds data tools." in sent[step]
        assert sample["bio"] not in sent[step] and "sample-ai-engineer-case" not in sent[step]
    assert run["review"]["claim_checks"][0]["supported"]
    # 90% of the client's $2,000 is above this freelancer's $1,500 minimum.
    assert run["review"]["price_quote"]["bid_amount_usd"] == 1800


def test_the_visitors_minimum_decides_on_budget(client):  # noqa: F811
    save(client, minimum_project_budget_usd=3000)
    run = wait(client, start(client))
    assert run["status"] == "skipped" and "$3,000" in run["decision"]["reasoning"]


def test_editing_or_deleting_a_profile_does_not_change_a_drafted_run(client):  # noqa: F811
    save(client)
    run_id = wait(client, start(client))["run_id"]
    client.delete("/api/profile")
    run = client.get(f"/api/runs/{run_id}").json()
    assert run["review"]["evidence_items"][0]["title"] == "Timetable clash finder"
    url = f"/api/runs/{run_id}/decision"
    assert client.post(url, json={"action": "approve"}).json()["status"] == "submitted"
    session = client.post("/api/session").json()
    assert session["persona_id"] == main.DEFAULT_PERSONA and len(session["personas"]) == 3


def test_profiles_are_private_and_survive_a_restart(open_app, llm):  # noqa: F811
    with open_app() as first:
        first.post("/api/session")
        save(first)
        token = first.cookies[main.COOKIE]
        first.cookies.clear()
        assert first.get("/api/profile").status_code == 401
        first.post("/api/session")
        assert first.get("/api/profile").json() == {"profile": None}
    with open_app() as second:
        second.cookies.set(main.COOKIE, token)
        assert second.get("/api/profile").json()["profile"]["display_name"] == "Sam Lee"


def test_jobs_that_name_your_skills_come_first(client, marketplace):  # noqa: F811
    other = {**marketplace.JOBS[0], "job_id": "job-2", "category": "web-dev", "skill_tags": ["FastAPI"]}
    marketplace.JOBS.append(other)
    save(client)
    assert [job["job_id"] for job in client.get("/api/jobs").json()] == ["job-2", "job-1"]


def test_many_projects_are_ranked():
    from rag.retriever import search_projects

    projects = [
        {"title": f"Shop {n}", "description": "Online store pages", "result": "", "skills": []} for n in range(9)
    ]
    projects.append({"title": "Fraud model", "description": "Detects card fraud", "result": "", "skills": []})
    hits = search_projects("card fraud detection model", projects)
    assert len(hits) == 5 and hits[0]["chunk_id"] == "own-project-010"


CV = "Sam Lee. Python developer. Built a timetable service in FastAPI used by 1,200 students. " * 2


def cv_reply(**changes):
    project = {
        "title": "Timetable service",
        "description": "Built a timetable service in FastAPI.",
        "result": "Used by 1200 students",
        "skills": ["FastAPI", "Kubernetes"],
    }
    return {
        "display_name": "Sam Lee", "headline": "Python developer", "bio": "",
        "skills": ["Python", "Kubernetes"], "projects": [{**project, **changes}],
    }  # fmt: skip


def test_cv_is_read_but_not_saved(client, llm):  # noqa: F811
    llm.replies["CvFacts"] = cv_reply()
    result = client.post("/api/profile/from-cv", json={"text": CV}).json()
    assert result["warnings"] == []
    # Skills the CV never mentions are dropped.
    assert result["profile"]["skills"] == ["Python"]
    assert result["profile"]["projects"][0]["skills"] == ["FastAPI"]
    assert client.get("/api/profile").json() == {"profile": None}


def test_invented_numbers_in_a_cv_are_flagged(client, llm):  # noqa: F811
    llm.replies["CvFacts"] = cv_reply(result="Cut costs by 40%")
    (warning,) = client.post("/api/profile/from-cv", json={"text": CV}).json()["warnings"]
    assert "40" in warning


def test_cv_reading_has_a_daily_limit_and_hides_model_errors(client, llm, monkeypatch):  # noqa: F811
    from agent.llm_client import LLMError

    def broken(payload):
        raise LLMError("secret detail")

    llm.replies["CvFacts"] = broken
    monkeypatch.setitem(main.settings()["limits"], "cv_reads_per_session_per_day", 1)
    failed = client.post("/api/profile/from-cv", json={"text": CV})
    assert failed.status_code == 503 and "secret" not in json.dumps(failed.json())
    assert client.post("/api/profile/from-cv", json={"text": CV}).status_code == 429
