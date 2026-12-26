"""Exercise both servers through a real MCP client."""
import asyncio
import json
import sys
from pathlib import Path

import pytest
from langgraph.types import Command
from mcp import Client
from mcp.client.stdio import StdioServerParameters

from agent import marketplace_port
from agent.graphs.bid_graph import build_bid_graph
from mcp_servers.marketplace.server import server as marketplace_server
from mcp_servers.portfolio.server import server as portfolio_server

ROOT = Path(__file__).resolve().parents[2]
SNAPSHOT = Path(__file__).with_name("tool_schemas.json")
PROPOSAL = {
    "job_id": "job-1",
    "bid_amount_usd": 1800,
    "cover_letter": "A letter nobody has approved yet.",
    "screening_answers": [],
    "idempotency_key": "key-12345",
}


def call(server, tool, **arguments):
    async def run():
        async with Client(server) as client:
            return await client.call_tool(tool, arguments)

    return asyncio.run(run())


def schemas(server):
    async def run():
        async with Client(server) as client:
            return (await client.list_tools()).tools

    return {
        tool.name: {
            "input": tool.input_schema,
            "read_only": tool.annotations.read_only_hint,
        }
        for tool in asyncio.run(run())
    }


def test_tool_schemas_have_not_changed_by_accident():
    """If a change is intended, delete the snapshot file and run this test twice."""
    current = {"portfolio": schemas(portfolio_server), "marketplace": schemas(marketplace_server)}
    if not SNAPSHOT.exists():
        SNAPSHOT.write_text(json.dumps(current, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        pytest.fail("Snapshot created. Review it and run the test again.")
    assert current == json.loads(SNAPSHOT.read_text(encoding="utf-8"))


def test_portfolio_search_and_lookup():
    hits = call(portfolio_server, "search_evidence", requirement="legal contract search", k=3)
    items = hits.structured_content["result"]
    assert len(items) == 3
    found = call(portfolio_server, "get_case_study", case_id=items[0]["chunk_id"])
    assert found.structured_content["title"] == items[0]["title"]
    assert call(portfolio_server, "get_case_study", case_id="../../.env").is_error


def test_portfolio_works_over_stdio():
    script = str(ROOT / "mcp_servers" / "portfolio" / "server.py")
    parameters = StdioServerParameters(command=sys.executable, args=[script])
    assert call(parameters, "get_profile").structured_content["display_name"] == "Alex Morgan"


@pytest.mark.parametrize("signature", ["", "approved", "0" * 64])
def test_submission_without_a_real_approval_is_refused(marketplace, signature):
    result = call(marketplace_server, "submit_proposal", **PROPOSAL, approval_signature=signature)
    assert result.is_error
    assert "no valid human approval" in result.content[0].text
    assert marketplace.PROPOSALS == {}


def test_marketplace_errors_reach_the_client(marketplace):
    result = call(marketplace_server, "get_job", job_id="missing")
    assert result.is_error
    assert "not found" in result.content[0].text.lower()


def test_the_agent_can_submit_through_mcp_after_approval(llm, marketplace, monkeypatch):
    adapter = marketplace_port.McpAdapter(marketplace_server)
    for module in ("scout", "approval"):
        monkeypatch.setattr(f"agent.nodes.{module}.get_marketplace_port", lambda: adapter)
    graph, config = build_bid_graph(), {"configurable": {"thread_id": "mcp"}}
    graph.invoke({"job_id": "job-1", "persona_id": "sample-ai-engineer"}, config)
    state = graph.invoke(Command(resume={"action": "approve"}), config)
    assert state["status"] == "submitted", state["submission_result"]
    assert len(marketplace.PROPOSALS) == 1
