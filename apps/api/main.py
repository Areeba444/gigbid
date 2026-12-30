"""GigBid web API: guest sessions, agent runs with live progress, and human approval."""
import asyncio
import json
import logging
import os
import re
import secrets
import sys
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any, Literal

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:  # allows `python apps/api/main.py`
    sys.path.insert(0, str(ROOT))

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, StringConstraints

from agent.checkpoints import sqlite_checkpointer
from agent.config import load_env_file, settings
from agent.cv_reader import read_cv
from agent.llm_client import LLMError
from agent.marketplace_port import MarketplaceError, get_marketplace_port
from agent.personas import OWN, PERSONAS_DIR, Profile, load_persona
from apps.api.runner import WAITING, Runner
from apps.api.store import QuotaExceeded, Store
from rag.retriever import warm_up

COOKIE = "gigbid_session"
SESSION_SECONDS = 30 * 86_400
PUBLIC_DIR = ROOT / "apps" / "web" / "public"
PUBLIC_JOB_FIELDS = (
    "job_id", "title", "description", "skill_tags", "is_hourly", "budget", "connects_cost", "category",
)  # fmt: skip
SECURITY_HEADERS = {
    "Content-Security-Policy": "default-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}
log = logging.getLogger("gigbid.api")


@asynccontextmanager
async def lifespan(app: FastAPI):
    logging.basicConfig(level=logging.INFO)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    load_env_file()
    data_dir = Path(os.getenv("DATA_DIR") or ROOT / "data")
    app.state.store = Store(data_dir / "app.sqlite")
    app.state.store.fail_interrupted_runs()
    checkpointer = sqlite_checkpointer(data_dir / "graph.sqlite")
    app.state.runner = Runner(app.state.store, checkpointer)
    app.state.runner.forget_expired(SESSION_SECONDS)
    personas = [path.name for path in PERSONAS_DIR.iterdir() if path.is_dir()]
    app.state.runner.pool.submit(warm_up, personas)
    yield
    app.state.runner.pool.shutdown(wait=True, cancel_futures=True)
    checkpointer.conn.close()


app = FastAPI(title="GigBid", lifespan=lifespan)


@app.middleware("http")
async def log_and_secure(request: Request, call_next):
    start = time.perf_counter()
    response = await call_next(request)
    if not request.url.path.startswith(("/docs", "/openapi")):  # the docs page loads a CDN script
        response.headers.update(SECURITY_HEADERS)
    log.info(
        "%s %s %s %.0fms",
        request.method, request.url.path, response.status_code, (time.perf_counter() - start) * 1000,
    )  # fmt: skip
    return response


# --- Sessions ---------------------------------------------------------------------------


def current_session(request: Request) -> dict[str, Any]:
    session = request.app.state.store.find_session(request.cookies.get(COOKIE, ""))
    if not session:
        raise HTTPException(401, "Your session has ended. Reload the page.")
    return session


Session = Annotated[dict[str, Any], Depends(current_session)]
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=200)]
PersonaId = Literal["sample-ai-engineer", "sample-web-dev", "sample-data-analyst", "own"]
DEFAULT_PERSONA = "sample-ai-engineer"


def persona_summaries(own: dict[str, Any] | None) -> list[dict[str, Any]]:
    """The samples, led by the visitor's own profile if there is one."""
    fields = ("display_name", "headline", "skills", "hourly_rate_usd", "minimum_project_budget_usd")
    people = {path.name: load_persona(path.name) for path in sorted(PERSONAS_DIR.iterdir()) if path.is_dir()}
    if own:
        people = {OWN: own, **people}
    return [
        {"persona_id": persona_id, **{field: person[field] for field in fields}}
        for persona_id, person in people.items()
    ]


@app.post("/api/session")
def open_session(request: Request, response: Response):
    """Return this visitor's session, creating a private guest session on the first visit."""
    store = request.app.state.store
    session = store.find_session(request.cookies.get(COOKIE, ""))
    if not session:
        request.app.state.runner.forget_expired(SESSION_SECONDS)
        token = secrets.token_urlsafe(32)
        session = store.create_session(token, DEFAULT_PERSONA)
        response.set_cookie(
            COOKIE,
            token,
            max_age=SESSION_SECONDS,
            httponly=True,
            samesite="lax",
            secure=os.getenv("ENVIRONMENT") == "production",
        )
    return {"persona_id": session["persona_id"], "personas": persona_summaries(store.get_profile(session["user_id"]))}


@app.delete("/api/session", status_code=204)
def delete_my_data(session: Session, request: Request, response: Response):
    """Erase everything this visitor saved."""
    if request.app.state.store.is_busy(session["user_id"]):
        raise HTTPException(409, "A proposal is still being written. Try again when it has finished.")
    request.app.state.runner.forget(session["user_id"])
    response.delete_cookie(COOKIE)


class PersonaChoice(BaseModel):
    persona_id: PersonaId


@app.put("/api/persona")
def choose_persona(choice: PersonaChoice, session: Session, request: Request):
    store = request.app.state.store
    if choice.persona_id == OWN and not store.get_profile(session["user_id"]):
        raise HTTPException(409, "Add your profile first.")
    store.set_persona(session["user_id"], choice.persona_id)
    return {"persona_id": choice.persona_id}


# --- The visitor's own profile ------------------------------------------------------------


@app.get("/api/profile")
def get_profile(session: Session, request: Request):
    return {"profile": request.app.state.store.get_profile(session["user_id"])}


@app.put("/api/profile")
def save_profile(profile: Profile, session: Session, request: Request):
    request.app.state.store.save_profile(session["user_id"], profile.model_dump(), OWN)
    return {"profile": profile}


@app.delete("/api/profile", status_code=204)
def delete_profile(session: Session, request: Request):
    request.app.state.store.delete_profile(session["user_id"], DEFAULT_PERSONA)


class Cv(BaseModel):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=100, max_length=10_000)]


@app.post("/api/profile/from-cv")
def profile_from_cv(cv: Cv, session: Session, request: Request):
    """Suggest profile fields. Nothing is saved until the person checks and saves them."""
    limits = settings()["limits"]
    try:
        request.app.state.store.count_cv_read(
            session["user_id"], limits["cv_reads_per_session_per_day"], limits["cv_reads_per_day"]
        )
    except QuotaExceeded:
        raise HTTPException(429, "Today's CV limit is reached. You can still type your details in.") from None
    try:
        return read_cv(cv.text)
    except LLMError as error:
        log.warning("CV reader: %s", type(error).__name__)  # the message could quote the CV
        raise HTTPException(503, "The model could not read it. Try again later, or type your details in.") from None


# --- Jobs and runs ----------------------------------------------------------------------


def public_job(job: dict[str, Any]) -> dict[str, Any]:
    """Allow-list fields so labels or internal notes can never leak to the page."""
    return {field: job.get(field) for field in PUBLIC_JOB_FIELDS}


def closest_first(jobs: list[dict[str, Any]], skills: list[str]) -> list[dict[str, Any]]:
    """Put jobs that name more of these skills first. It costs no model call."""
    patterns = [re.compile(rf"(?<!\w){re.escape(skill)}(?!\w)", re.IGNORECASE) for skill in skills]

    def named(job: dict[str, Any]) -> int:
        text = " ".join([job["title"], job["description"], *(job.get("skill_tags") or [])])
        return sum(bool(pattern.search(text)) for pattern in patterns)

    return sorted(jobs, key=named, reverse=True)


@app.get("/api/jobs")
def list_jobs(session: Session, request: Request):
    try:
        jobs = get_marketplace_port().search_jobs(limit=100)
    except MarketplaceError as error:
        raise HTTPException(503, "The marketplace is not reachable.") from error
    if session["persona_id"] == OWN:
        profile = request.app.state.store.get_profile(session["user_id"])
        return [public_job(job) for job in closest_first(jobs, profile["skills"])]
    category = session["persona_id"].removeprefix("sample-")
    matching = [job for job in jobs if job.get("category") == category]
    return [public_job(job) for job in closest_first(matching, load_persona(session["persona_id"])["skills"])]


class PastedJob(BaseModel):
    title: ShortText
    description: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=40, max_length=6000)
    ]
    budget_usd: float | None = Field(default=None, gt=0, le=1_000_000)
    is_hourly: bool = False


class NewRun(BaseModel):
    job_id: str | None = None
    pasted_job: PastedJob | None = None


def resolve_job(request: NewRun) -> dict[str, Any]:
    if request.pasted_job:
        pasted = request.pasted_job
        return {
            "job_id": f"pasted-{uuid.uuid4().hex[:12]}",
            "title": pasted.title,
            "description": pasted.description,
            "is_hourly": pasted.is_hourly,
            "budget": {"min": pasted.budget_usd, "max": pasted.budget_usd},
            "connects_cost": 8,
            "category": "pasted",
        }
    if not request.job_id:
        raise HTTPException(422, "Send either job_id or pasted_job.")
    return get_marketplace_port().get_job(request.job_id)


@app.post("/api/runs", status_code=202)
def start_run(new_run: NewRun, session: Session, request: Request):
    store, runner, limits = request.app.state.store, request.app.state.runner, settings()["limits"]
    try:
        job = public_job(resolve_job(new_run))
    except MarketplaceError as error:
        raise HTTPException(404, "That job is not available.") from error
    try:
        run_id = store.create_run(
            session["user_id"],
            job,
            session["persona_id"],
            limits["runs_per_session_per_day"],
            limits["runs_per_day"],
        )
    except QuotaExceeded:
        raise HTTPException(429, "Today's run limit is reached. Come back tomorrow, or open the recorded example on the Jobs page.") from None
    runner.start(run_id, session["user_id"], job, session["persona_id"])
    return {"run_id": run_id}


def owned_run(run_id: str, session: Session, request: Request) -> dict[str, Any]:
    run = request.app.state.store.get_run(run_id, session["user_id"])
    if not run:
        raise HTTPException(404, "Run not found.")
    return run


OwnedRun = Annotated[dict[str, Any], Depends(owned_run)]


def run_view(run: dict[str, Any], runner: Runner) -> dict[str, Any]:
    public = {key: run[key] for key in ("run_id", "job", "persona_id", "status", "error", "created_at")}
    return {**public, **runner.details(run["run_id"])}


@app.get("/api/runs")
def list_runs(session: Session, request: Request):
    runs = request.app.state.store.list_runs(session["user_id"])
    return [
        {**{key: run[key] for key in ("run_id", "status", "created_at")}, "title": run["job"]["title"],
         "job_id": run["job"]["job_id"]}
        for run in runs
    ]  # fmt: skip


@app.get("/api/runs/{run_id}")
def get_run(run: OwnedRun, request: Request):
    return run_view(run, request.app.state.runner)


@app.get("/api/runs/{run_id}/events")
async def stream_run(run: OwnedRun, session: Session, request: Request):
    """Stream finished steps. It reads saved state, so a page can reconnect at any time."""
    store, runner = request.app.state.store, request.app.state.runner

    async def events():
        sent = 0
        while not await request.is_disconnected():
            # Read the status before the details, so the last steps are never missed.
            current = await asyncio.to_thread(store.get_run, run["run_id"], session["user_id"])
            trace = (await asyncio.to_thread(runner.details, run["run_id"]))["trace"]
            for step in trace[sent:]:
                yield f"event: step\ndata: {json.dumps(step)}\n\n"
            sent = len(trace)
            if current["status"] != "running":
                yield f"event: done\ndata: {json.dumps({'status': current['status']})}\n\n"
                return
            await asyncio.sleep(0.5)

    return StreamingResponse(
        events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"}
    )


@app.post("/api/runs/{run_id}/retry", status_code=202)
def retry_run(run: OwnedRun, session: Session, request: Request):
    if not request.app.state.store.claim_run(run["run_id"], session["user_id"], "failed"):
        raise HTTPException(409, "Only a failed run can be retried.")
    request.app.state.runner.retry(run)
    return {"run_id": run["run_id"]}


@app.post("/api/runs/{run_id}/draft", status_code=202)
def draft_anyway(run: OwnedRun, session: Session, request: Request):
    """Draft a job the agent turned down. Unsafe jobs stay blocked."""
    store, runner = request.app.state.store, request.app.state.runner
    if run["status"] not in ("skipped", "watching") or not runner.can_overrule(run["run_id"]):
        raise HTTPException(409, "This job cannot be drafted.")
    if not store.claim_run(run["run_id"], session["user_id"], run["status"]):
        raise HTTPException(409, "This job is already being drafted.")
    runner.overrule(run["run_id"])
    return {"run_id": run["run_id"]}


class Decision(BaseModel):
    action: Literal["approve", "edit", "reject"]
    feedback: Annotated[str, StringConstraints(max_length=1000)] = ""
    edited_cover_letter: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=6000)] | None = None


@app.post("/api/runs/{run_id}/decision")
def decide(decision: Decision, run: OwnedRun, session: Session, request: Request):
    if decision.action == "edit" and not decision.edited_cover_letter:
        raise HTTPException(422, "An edit needs the new text.")
    store, runner = request.app.state.store, request.app.state.runner
    if not store.claim_run(run["run_id"], session["user_id"], WAITING):
        raise HTTPException(409, "This run is not waiting for a decision.")
    runner.decide(run["run_id"], decision.model_dump())
    return run_view(store.get_run(run["run_id"], session["user_id"]), runner)


# --- Style rules and results --------------------------------------------------------------


class StyleRule(BaseModel):
    rule: ShortText


@app.get("/api/style-rules")
def list_rules(session: Session, request: Request):
    return request.app.state.store.list_rules(session["user_id"])


@app.post("/api/style-rules", status_code=201)
def add_rule(rule: StyleRule, session: Session, request: Request):
    store = request.app.state.store
    if len(store.list_rules(session["user_id"])) >= 10:
        raise HTTPException(409, "You can keep up to 10 rules.")
    store.add_rule(session["user_id"], rule.rule)
    return store.list_rules(session["user_id"])


@app.delete("/api/style-rules/{rule_id}", status_code=204)
def delete_rule(rule_id: str, session: Session, request: Request):
    if not request.app.state.store.delete_rule(session["user_id"], rule_id):
        raise HTTPException(404, "Rule not found.")


# What a reader wants to know first. Files not named here come last.
RESULT_ORDER = (
    "safety_heldout", "claims_verifier", "cv_reader", "proposal_quality", "decision_comparison",
    "retrieval_comparison", "claims_judge", "safety_dev_before",
)  # fmt: skip


@app.get("/api/results")
def evaluation_results():
    """Committed evaluation files, served as they are. Metrics are never written in code."""
    results = {}
    files = (ROOT / "evals" / "results").glob("*.json")
    order = {name: position for position, name in enumerate(RESULT_ORDER)}
    for path in sorted(files, key=lambda path: (order.get(path.stem, len(order)), path.stem)):
        content = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(content, dict) and "summary" in content:
            results[path.stem] = {
                "title": content["experiment"],
                "summary": content["summary"],
                "limits": content.get("limits", ""),
                "measured_at": content["measured_at"],
            }
    return results


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/")
def index():
    return FileResponse(PUBLIC_DIR / "index.html")


app.mount("/static", StaticFiles(directory=PUBLIC_DIR), name="static")

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=int(os.getenv("PORT", "8000")))
