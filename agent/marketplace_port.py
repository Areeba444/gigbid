"""The only route from agent code to a marketplace.

Only the GigSim simulator is supported. A live marketplace would be another class with
these same methods.
"""
import os
from typing import Any, Dict, List, Optional, Protocol
from urllib.parse import quote

import requests


class MarketplacePort(Protocol):
    def search_jobs(self, query: Optional[str] = None, limit: int = 20, min_budget: Optional[float] = None) -> List[Dict[str, Any]]: ...
    def get_job(self, job_id: str) -> Dict[str, Any]: ...
    def get_client_history(self, client_id: str) -> Dict[str, Any]: ...
    def get_connects_balance(self, user_id: str = "default") -> Dict[str, Any]: ...
    def submit_proposal(self, job_id: str, bid_amount_usd: float, cover_letter: str, screening_answers: List[str], idempotency_key: str, user_id: str = "default", dry_run: bool = False) -> Dict[str, Any]: ...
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

    def get_client_history(self, client_id: str) -> Dict[str, Any]:
        return self._request("GET", f"/clients/{quote(client_id, safe='')}")

    def get_connects_balance(self, user_id: str = "default") -> Dict[str, Any]:
        return self._request("GET", "/connects", params={"user_id": user_id})

    def submit_proposal(self, **proposal: Any) -> Dict[str, Any]:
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

    def get_client_history(self, client_id: str) -> Dict[str, Any]:
        return self._call("get_client", client_id)

    def get_connects_balance(self, user_id: str = "default") -> Dict[str, Any]:
        return self._call("get_connects", user_id)

    def submit_proposal(self, **proposal: Any) -> Dict[str, Any]:
        from gigsim.server import ProposalSubmission

        return self._call("submit_proposal", ProposalSubmission(**proposal))

    def send_message(self, job_id: str, content: str, user_id: str = "default") -> Dict[str, Any]:
        from gigsim.server import MessageSend

        return self._call("send_message", MessageSend(job_id=job_id, content=content, user_id=user_id))


def get_marketplace_port() -> MarketplacePort:
    """Use the GigSim service at GIGSIM_API_URL, or the in-process simulator if unset."""
    base_url = os.getenv("GIGSIM_API_URL")
    return GigSimHttpAdapter(base_url) if base_url else GigSimLocalAdapter()
