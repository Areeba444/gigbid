from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph

from agent.config import settings
from agent.nodes.analyst import analyst_node
from agent.nodes.approval import approval_gate_node, submission_node
from agent.nodes.compliance import compliance_node
from agent.nodes.critic import critic_node
from agent.nodes.decision import decision_node
from agent.nodes.fit_matcher import fit_matcher_node
from agent.nodes.pricing import pricing_node
from agent.nodes.risk_assessor import risk_assessor_node
from agent.nodes.scout import scout_node
from agent.nodes.verifier import verifier_node
from agent.nodes.writer import writer_node
from agent.state import BidGraphState


def route_after_decision(state: BidGraphState) -> str:
    return "pricing" if state["bid_decision"]["action"] == "bid" else END


def route_after_critic(state: BidGraphState) -> str:
    """Revise at most `max_revisions` times, then let the person see the open problems."""
    history = state["critique_history"]
    if history[-1]["approved"] or len(history) > settings()["limits"]["max_revisions"]:
        return "compliance"
    return "writer"


def route_after_approval(state: BidGraphState) -> str:
    return {"approved": "submission", "edited": "compliance"}.get(state["approval_status"], END)


def build_bid_graph(checkpointer=None):
    """Assemble the bid graph.

    Risk assessment runs in parallel with analysis and matching; matching waits for the
    analyst because real job posts have no structured skill list.
    """
    builder = StateGraph(BidGraphState)
    for name, node in {
        "scout": scout_node,
        "analyst": analyst_node,
        "risk_assessor": risk_assessor_node,
        "fit_matcher": fit_matcher_node,
        "decision": decision_node,
        "pricing": pricing_node,
        "writer": writer_node,
        "verifier": verifier_node,
        "critic": critic_node,
        "compliance": compliance_node,
        "approval_gate": approval_gate_node,
        "submission": submission_node,
    }.items():
        builder.add_node(name, node)

    builder.add_edge(START, "scout")
    builder.add_edge("scout", "analyst")
    builder.add_edge("scout", "risk_assessor")
    builder.add_edge("analyst", "fit_matcher")
    builder.add_edge(["risk_assessor", "fit_matcher"], "decision")  # wait for both
    builder.add_conditional_edges("decision", route_after_decision, ["pricing", END])
    builder.add_edge("pricing", "writer")
    builder.add_edge("writer", "verifier")
    builder.add_edge("verifier", "critic")
    builder.add_conditional_edges("critic", route_after_critic, ["writer", "compliance"])
    builder.add_edge("compliance", "approval_gate")
    builder.add_conditional_edges(
        "approval_gate", route_after_approval, ["submission", "compliance", END]
    )
    builder.add_edge("submission", END)
    return builder.compile(checkpointer=checkpointer or MemorySaver())
