"""Helpers shared by graph nodes."""
import functools
import re
import time
from collections.abc import Callable
from typing import Any

from agent.state import BidGraphState

NodeFunction = Callable[[BidGraphState], dict[str, Any]]


def traced(name: str) -> Callable[[NodeFunction], NodeFunction]:
    """Record how long a node took. A node may add details under the key `trace`."""

    def decorate(function: NodeFunction) -> NodeFunction:
        @functools.wraps(function)
        def wrapper(state: BidGraphState) -> dict[str, Any]:
            started_at, start = time.time(), time.perf_counter()
            update = dict(function(state))
            entry = {
                "node": name,
                "started_at": started_at,
                "latency_ms": round((time.perf_counter() - start) * 1000, 1),
                **update.pop("trace", {}),
            }
            return {**update, "execution_trace": [entry]}

        return wrapper

    return decorate


def quote_untrusted(job: dict[str, Any]) -> str:
    """Wrap client-written text in markers it cannot close or forge."""
    text = f"Title: {job.get('title', '')}\nDescription: {job.get('description', '')}"
    if job.get("skill_tags"):
        text += f"\nClient's skill tags: {', '.join(job['skill_tags'])}"
    text = text.replace("<<<", "").replace(">>>", "")
    return f"<<<UNTRUSTED_JOB_DATA>>>\n{text}\n<<<END_UNTRUSTED_JOB_DATA>>>"


def format_evidence(items: list[dict[str, Any]]) -> str:
    return "\n\n".join(f"[{item['chunk_id']}]\n{item['text']}" for item in items)


def clean_for_client(text: str, evidence: list[dict[str, Any]]) -> str:
    """Drop internal evidence IDs a model left in the text, and its look-alike hyphens and spaces."""
    text = re.sub("[\u2010\u2011]", "-", text)
    text = re.sub("[\u00a0\u202f]", " ", text)
    text = re.sub(r"(?<=\d) +%", "%", text)
    known = sorted((item["chunk_id"] for item in evidence), key=len, reverse=True)
    if known:
        one = f"(?:{'|'.join(map(re.escape, known))})(?![\\w-])"
        text = re.sub(rf"\s*[\[(]\s*{one}(?:[\s,;&]+(?:and\s+)?{one})*\s*[\])]", "", text)
        text = re.sub(rf"\s*(?<![\w-]){one}", "", text)
    return text.strip()


def format_profile(persona: dict[str, Any]) -> str:
    return f"[profile]\n{persona['headline']}. {persona['bio']} Skills: {', '.join(persona['skills'])}"
