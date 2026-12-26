import json
import time

import pytest
from fastapi.testclient import TestClient

from apps.api import main


@pytest.fixture
def open_app(monkeypatch, tmp_path, marketplace):
    """Start the app on a temporary database; call it again to simulate a restart."""
    monkeypatch.setattr(main, "load_env_file", lambda: None)
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    marketplace.JOBS[0]["category"] = "ai-engineer"
    return lambda: TestClient(main.app)


@pytest.fixture
def client(open_app, llm):
    with open_app() as client:
        client.post("/api/session")
        yield client


def wait(client, run_id):
    for _ in range(100):
        run = client.get(f"/api/runs/{run_id}").json()
        if run["status"] != "running":
            return run
        time.sleep(0.05)
    raise AssertionError("run did not finish")


def start(client, body=None):
    response = client.post("/api/runs", json=body or {"job_id": "job-1"})
    assert response.status_code == 202, response.text
    return response.json()["run_id"]


def test_requests_without_a_session_are_refused(open_app):
    with open_app() as client:
        assert client.get("/api/jobs").status_code == 401
        client.cookies.set(main.COOKIE, "guess")
        assert client.get("/api/runs").status_code == 401


def test_jobs_never_expose_labels(client):
    (job,) = client.get("/api/jobs").json()
    assert set(job) == set(main.PUBLIC_JOB_FIELDS)


def test_full_run_then_approval(client, marketplace):
    run = wait(client, start(client))
    assert run["status"] == "waiting_approval"
    assert run["totals"]["calls"] == 6
    assert marketplace.PROPOSALS == {}

    url = f"/api/runs/{run['run_id']}/decision"
    assert client.post(url, json={"action": "approve"}).json()["status"] == "submitted"
    assert client.post(url, json={"action": "approve"}).status_code == 409
    assert len(marketplace.PROPOSALS) == 1


def test_event_stream_replays_every_step(client):
    run_id = start(client)
    wait(client, run_id)
    lines = client.get(f"/api/runs/{run_id}/events").text.splitlines()
    steps = [json.loads(line[6:]) for line in lines if line.startswith("data: {\"node\"")]
    assert [step["node"] for step in steps][-1] == "compliance"
    assert "event: done" in lines


def test_visitors_cannot_see_or_decide_each_others_runs(client, open_app, marketplace):
    run_id = wait(client, start(client))["run_id"]
    client.cookies.clear()
    client.post("/api/session")
    assert client.get("/api/runs").json() == []
    assert client.get(f"/api/runs/{run_id}").status_code == 404
    decision = client.post(f"/api/runs/{run_id}/decision", json={"action": "approve"})
    assert decision.status_code == 404
    assert marketplace.PROPOSALS == {}


def test_pending_approval_survives_a_server_restart(open_app, llm, marketplace):
    with open_app() as client:
        client.post("/api/session")
        run_id = wait(client, start(client))["run_id"]
        token = client.cookies[main.COOKIE]
    with open_app() as client:
        client.cookies.set(main.COOKIE, token)
        assert client.get(f"/api/runs/{run_id}").json()["status"] == "waiting_approval"
        url = f"/api/runs/{run_id}/decision"
        assert client.post(url, json={"action": "approve"}).json()["status"] == "submitted"


def test_failed_run_resumes_without_repeating_finished_steps(client, llm):
    from agent.llm_client import LLMError

    good_reply = llm.replies["ProposalText"]

    def unavailable(payload):
        raise LLMError("HTTP 429: quota")

    llm.replies["ProposalText"] = unavailable
    run = wait(client, start(client))
    assert run["status"] == "failed" and "quota" in run["error"]

    llm.replies["ProposalText"] = good_reply
    assert client.post(f"/api/runs/{run['run_id']}/retry").status_code == 202
    assert wait(client, run["run_id"])["status"] == "waiting_approval"
    assert llm.requests.count("JobAnalysis") == 1


def test_failed_submission_can_be_retried_without_paying_twice(client, marketplace, monkeypatch):
    from agent.marketplace_port import GigSimLocalAdapter, MarketplaceError

    submit = GigSimLocalAdapter.submit_proposal

    def lose_the_reply(self, **proposal):
        submit(self, **proposal)  # the marketplace accepted it, but the answer never arrived
        raise MarketplaceError("The marketplace did not answer")

    run_id = wait(client, start(client))["run_id"]
    balance = dict(marketplace.USER_CONNECTS)
    with monkeypatch.context() as patch:
        patch.setattr(GigSimLocalAdapter, "submit_proposal", lose_the_reply)
        run = client.post(f"/api/runs/{run_id}/decision", json={"action": "approve"}).json()
        assert run["status"] == "failed"
        spent = dict(marketplace.USER_CONNECTS)
        assert spent != balance

    assert client.post(f"/api/runs/{run_id}/retry").status_code == 202
    assert wait(client, run_id)["status"] == "submitted"
    assert marketplace.USER_CONNECTS == spent
    assert len(marketplace.PROPOSALS) == 1


def test_daily_limit(client, monkeypatch):
    monkeypatch.setitem(main.settings()["limits"], "runs_per_session_per_day", 1)
    wait(client, start(client))
    assert client.post("/api/runs", json={"job_id": "job-1"}).status_code == 429


def test_pasted_job_can_be_submitted(client, marketplace):
    job = {"title": "Search for PDFs", "description": "Build search over our PDF archive. " * 3}
    run = wait(client, start(client, {"pasted_job": job}))
    url = f"/api/runs/{run['run_id']}/decision"
    assert client.post(url, json={"action": "approve"}).json()["status"] == "submitted"


@pytest.mark.parametrize(
    "body", [{}, {"pasted_job": {"title": "x", "description": "y"}}, {"job_id": "missing"}]
)
def test_bad_run_requests_are_refused(client, body):
    assert client.post("/api/runs", json=body).status_code in (404, 422)


def test_style_rules_reach_the_writer(client, llm):
    client.post("/api/style-rules", json={"rule": "Keep sentences short"})
    seen = []
    reply = llm.replies["ProposalText"]
    llm.replies["ProposalText"] = lambda payload: seen.append(payload) or reply
    wait(client, start(client))
    assert "Keep sentences short" in seen[0]["messages"][1]["content"]
    (rule,) = client.get("/api/style-rules").json()
    assert client.delete(f"/api/style-rules/{rule['rule_id']}").status_code == 204


def test_page_forbids_inline_and_third_party_scripts(client):
    policy = client.get("/").headers["content-security-policy"]
    assert "default-src 'self'" in policy and "unsafe-inline" not in policy
