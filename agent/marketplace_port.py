"""The only route from agent code to a marketplace.

Only the GigSim simulator is supported. A live marketplace would be another class with
these same methods.
"""
import asyncio
import os
from typing import Any, Dict, List, Optional, Protocol
from urllib.parse import quote

import requests


class MarketplacePort(Protocol):
    def search_jobs(self, query: Optional[str] = None, limit: int = 20, min_budget: Optional[float] = None) -> List[Dict[str, Any]]: ...
    def get_job(self, job_id: str) -> Dict[str, Any]: ...
    def add_job(self, job: Dict[str, Any]) -> None: ...
    def get_client_history(self, client_id: str) -> Dict[str, Any]: ...
    def get_connects_balance(self, user_id: str = "default") -> Dict[str, Any]: ...
    def submit_proposal(self, job_id: str, bid_amount_usd: float, cover_letter: str, screening_answers: List[str], idempotency_key: str, user_id: str = "default", approval_signature: str = "") -> Dict[str, Any]: ...
    def send_message(self, job_id: str, content: str, user_id: str = "default") -> Dict[str, Any]: ...


class MarketplaceError(RuntimeError):
    """The marketplace refused the request or could not be reached."""


class GigSimHttpAdapter:
    """Talks to a GigSim service. Errors are raised, never hidden behind a fallback."""

    def __init__(self, base_url: str):
        self.base_url = base_url.rstrip("/")

    def _request(self, method: str, path: str, **kwargs: Any) -> Dict[str, Any]:
        try:
            response = requests.request(method, f"{self.base_url}{path}", timeout=5, **kwargs)
        except requests.RequestException as error:
            raise MarketplaceError(f"GigSim is unreachable at {self.base_url}") from error
        if response.status_code != 200:
            raise MarketplaceError(f"GigSim returned {response.status_code}: {response.text[:200]}")
        return response.json()

    def search_jobs(self, query: Optional[str] = None, limit: int = 20, min_budget: Optional[float] = None) -> List[Dict[str, Any]]:
        params = {"query": query, "limit": limit, "min_budget": min_budget}
        return self._request("GET", "/jobs", params=params)["jobs"]

    def get_job(self, job_id: str) -> Dict[str, Any]:
        return self._request("GET", f"/jobs/{quote(job_id, safe='')}")

    def add_job(self, job: Dict[str, Any]) -> None:
        self._request("POST", "/jobs", json=job)

    def get_client_history(self, client_id: str) -> Dict[str, Any]:
        return self._request("GET", f"/clients/{quote(client_id, safe='')}")

    def get_connects_balance(self, user_id: str = "default") -> Dict[str, Any]:
        return self._request("GET", "/connects", params={"user_id": user_id})

    def submit_proposal(self, approval_signature: str = "", **proposal: Any) -> Dict[str, Any]:
        return self._request("POST", "/proposals", json=proposal)

    def send_message(self, job_id: str, content: str, user_id: str = "default") -> Dict[str, Any]:
        return self._request("POST", "/messages", json={"job_id": job_id, "content": content, "user_id": user_id})


class GigSimLocalAdapter:
    """Runs GigSim inside this process, for demos and tests with no second service."""

    def _call(self, function: str, *args: Any, **kwargs: Any) -> Dict[str, Any]:
        from fastapi import HTTPException

        from gigsim import server

        try:
            return getattr(server, function)(*args, **kwargs)
        except HTTPException as error:
            raise MarketplaceError(str(error.detail)) from error

    def search_jobs(self, query: Optional[str] = None, limit: int = 20, min_budget: Optional[float] = None) -> List[Dict[str, Any]]:
        return self._call("search_jobs", query=query, limit=limit, offset=0, min_budget=min_budget)["jobs"]

    def get_job(self, job_id: str) -> Dict[str, Any]:
        return self._call("get_job", job_id)

    def add_job(self, job: Dict[str, Any]) -> None:
        self._call("add_job", job)

    def get_client_history(self, client_id: str) -> Dict[str, Any]:
        return self._call("get_client", client_id)

    def get_connects_balance(self, user_id: str = "default") -> Dict[str, Any]:
        return self._call("get_connects", user_id)

    def submit_proposal(self, approval_signature: str = "", **proposal: Any) -> Dict[str, Any]:
        from gigsim.server import ProposalSubmission

        return self._call("submit_proposal", ProposalSubmission(**proposal))

    def send_message(self, job_id: str, content: str, user_id: str = "default") -> Dict[str, Any]:
        from gigsim.server import MessageSend

        return self._call("send_message", MessageSend(job_id=job_id, content=content, user_id=user_id))


class McpAdapter:
    """Reaches the marketplace through its MCP server instead of plain HTTP."""

    def __init__(self, server: Any):
        self.server = server  # a URL, or a server object in tests

    def _call(self, tool: str, **arguments: Any) -> Any:
        async def call() -> Any:
            from mcp import Client

            async with Client(self.server) as client:
                return await client.call_tool(tool, arguments)

        try:
            result = asyncio.run(call())  # graph nodes run in worker threads with no event loop
        except Exception as error:
            raise MarketplaceError("The marketplace MCP server is unreachable") from error
        if result.is_error:
            raise MarketplaceError(" ".join(getattr(part, "text", "") for part in result.content))
        return result.structured_content

    def search_jobs(self, query: Optional[str] = None, limit: int = 20, min_budget: Optional[float] = None) -> List[Dict[str, Any]]:
        return self._call("search_jobs", query=query, limit=limit, min_budget=min_budget)["result"]

    def get_job(self, job_id: str) -> Dict[str, Any]:
        return self._call("get_job", job_id=job_id)

    def add_job(self, job: Dict[str, Any]) -> None:
        raise MarketplaceError("Posting jobs is not available over MCP")

    def get_client_history(self, client_id: str) -> Dict[str, Any]:
        return self._call("get_client_history", client_id=client_id)

    def get_connects_balance(self, user_id: str = "default") -> Dict[str, Any]:
        return self._call("get_connects_balance", user_id=user_id)

    def submit_proposal(self, **proposal: Any) -> Dict[str, Any]:
        return self._call("submit_proposal", **proposal)

    def send_message(self, job_id: str, content: str, user_id: str = "default") -> Dict[str, Any]:
        raise MarketplaceError("Messaging is not available over MCP")


def get_marketplace_port() -> MarketplacePort:
    """Pick the MCP server, the GigSim service, or the in-process simulator, in that order."""
    if mcp_url := os.getenv("MARKETPLACE_MCP_URL"):
        return McpAdapter(mcp_url)
    if base_url := os.getenv("GIGSIM_API_URL"):
        return GigSimHttpAdapter(base_url)
    return GigSimLocalAdapter()
