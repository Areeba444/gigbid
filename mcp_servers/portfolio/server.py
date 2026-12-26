"""Portfolio MCP server: read-only access to a freelancer's past projects.

Run over stdio, for example from Claude Desktop:  python mcp_servers/portfolio/server.py
"""
import json
import sys
from pathlib import Path
from typing import Annotated, Any, Literal

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from agent.personas import load_persona
from rag.retriever import get_retriever, retrieve_evidence

READ_ONLY = ToolAnnotations(read_only_hint=True, idempotent_hint=True, open_world_hint=False)
PersonaId = Literal["sample-ai-engineer", "sample-web-dev", "sample-data-analyst"]

server = MCPServer(
    "gigbid-portfolio",
    instructions="Search a freelancer's past projects for evidence. All people and projects are fictional.",
)


def find_case_study(case_id: str) -> dict[str, Any]:
    persona_id = case_id.rsplit("-case-", 1)[0]
    try:
        chunks = get_retriever("v2_hybrid", persona_id, evidence_only=True).chunks
    except KeyError:
        chunks = []
    for chunk in chunks:
        if chunk.chunk_id == case_id:
            return chunk.to_dict()
    raise ToolError(f"No case study has the ID {case_id!r}")


@server.tool(annotations=READ_ONLY)
def search_evidence(
    requirement: Annotated[str, Field(min_length=2, description="A skill or client need")],
    persona_id: PersonaId = "sample-ai-engineer",
    k: Annotated[int, Field(ge=1, le=10)] = 5,
) -> list[dict[str, Any]]:
    """Find past projects that show the freelancer can meet a requirement, best match first."""
    return retrieve_evidence(requirement, persona_id, k=k)


@server.tool(annotations=READ_ONLY)
def get_case_study(case_id: str) -> dict[str, Any]:
    """Get one past project by the ID that search_evidence returned."""
    return find_case_study(case_id)


@server.tool(annotations=READ_ONLY)
def get_profile(persona_id: PersonaId = "sample-ai-engineer") -> dict[str, Any]:
    """Get the freelancer's headline, skills and minimum prices."""
    return load_persona(persona_id)


@server.resource("portfolio://case/{case_id}", mime_type="application/json")
def case_study_resource(case_id: str) -> str:
    """One past project as JSON."""
    return json.dumps(find_case_study(case_id), ensure_ascii=False)


@server.prompt()
def answer_screening_question(question: str) -> str:
    """Answer a client's screening question using only real evidence."""
    return (
        "Use search_evidence, then answer this client question in under 80 words. State only "
        f"facts the evidence shows, and say so if there is none.\n\nQuestion: {question}"
    )


if __name__ == "__main__":
    server.run()
