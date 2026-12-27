"""Runs the bid graph in background threads and reports progress from saved state."""
import logging
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from langgraph.types import Command

from agent.graphs.bid_graph import build_bid_graph
from agent.llm_client import LLMError
from agent.marketplace_port import MarketplaceError
from agent.nodes.approval import review_payload
from apps.api.store import Store

log = logging.getLogger("gigbid.runner")
WAITING = "waiting_approval"


class Runner:
    def __init__(self, store: Store, checkpointer):
        self.store = store
        self.graph = build_bid_graph(checkpointer)
        # Two at a time keeps the free-tier token rate manageable.
        self.pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="run")

    @staticmethod
    def _config(run_id: str) -> dict[str, Any]:
        return {"configurable": {"thread_id": run_id}}

    def start(self, run_id: str, user_id: str, job: dict[str, Any], persona_id: str) -> None:
        state = {
            "job_id": job["job_id"],
            "job_raw": job,
            "persona_id": persona_id,
            "user_id": user_id,
            "style_rules": [rule["rule"] for rule in self.store.list_rules(user_id)],
        }
        self.pool.submit(self.execute, run_id, state)

    def retry(self, run: dict[str, Any]) -> None:
        """Continue from the last saved step, or start over if nothing was saved."""
        if self.graph.get_state(self._config(run["run_id"])).values:
            self.pool.submit(self.execute, run["run_id"], None)
        else:
            self.start(run["run_id"], run["user_id"], run["job"], run["persona_id"])

    def decide(self, run_id: str, decision: dict[str, Any]) -> None:
        self.execute(run_id, Command(resume=decision))

    def execute(self, run_id: str, graph_input: Any) -> None:
        """Run until the graph ends or waits for a person, then record the outcome."""
        try:
            state = self.graph.invoke(graph_input, self._config(run_id))
        except LLMError as error:
            log.warning("run %s: model error: %s", run_id, error)
            quota = "429" in str(error) and "request too large" not in str(error).lower()
            message = "The daily model quota is used up." if quota else "The model did not respond."
            self.store.finish_run(run_id, "failed", f"{message} You can retry later.")
        except MarketplaceError as error:
            log.warning("run %s: marketplace error: %s", run_id, error)
            self.store.finish_run(run_id, "failed", f"{error}. You can retry.")
        except Exception:
            log.exception("run %s failed", run_id)
            self.store.finish_run(run_id, "failed", "Something went wrong. You can retry.")
        else:
            status = WAITING if state.get("__interrupt__") else state["status"]
            self.store.finish_run(run_id, status)

    def details(self, run_id: str) -> dict[str, Any]:
        """Everything the page shows for a run, read from the graph's own saved state."""
        state = self.graph.get_state(self._config(run_id)).values
        calls = state.get("llm_calls", [])
        result = {
            "trace": state.get("execution_trace", []),
            "llm_calls": calls,
            "totals": {
                "calls": len(calls),
                "tokens": sum(call["input_tokens"] + call["output_tokens"] for call in calls),
                "cost_usd": round(sum(call["cost_usd"] for call in calls), 5),
            },
            "decision": state.get("bid_decision"),
            "ai_quotes": state.get("risk_report", {}).get("ai_quotes", []),
            "submission": state.get("submission_result"),
        }
        if state.get("job_raw"):
            result["review"] = review_payload(state)
        return result
