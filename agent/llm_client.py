"""One entry point for LLM calls: `complete()` returns a validated Pydantic object.

Every call is schema-constrained, validated, retried on temporary failures and metered.
"""
import hashlib
import json
import os
import re
import time
from pathlib import Path
from typing import Any, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from agent.config import load_prompt, settings

Output = TypeVar("Output", bound=BaseModel)
MAX_WAIT_SECONDS = 60
# Strict structured outputs reject these JSON Schema keywords; Pydantic still enforces them.
UNSUPPORTED_KEYWORDS = {"title", "default", "minimum", "maximum", "minLength", "maxLength"}


class LLMError(RuntimeError):
    """The model could not be reached or did not return a usable answer."""


def strict_schema(model: type[BaseModel]) -> dict[str, Any]:
    """Convert a Pydantic model to the JSON Schema subset strict mode accepts."""

    def clean(node: Any) -> Any:
        if isinstance(node, list):
            return [clean(item) for item in node]
        if not isinstance(node, dict):
            return node
        result = {}
        for key, value in node.items():
            if key in ("properties", "$defs"):  # keys here are names, not keywords
                result[key] = {name: clean(child) for name, child in value.items()}
            elif key not in UNSUPPORTED_KEYWORDS:
                result[key] = clean(value)
        if "properties" in result:
            result["required"] = list(result["properties"])
            result["additionalProperties"] = False
        return result

    return clean(model.model_json_schema())


def _retry_delay(response: httpx.Response | None, attempt: int) -> float:
    """Wait as long as the provider asks: Groq uses a header, Gemini puts it in the body."""
    if response is None:
        return 2.0**attempt
    in_body = re.search(r'"retryDelay":\s*"([\d.]+)s"|retry in ([\d.]+)s', response.text)
    asked = response.headers.get("retry-after") or (in_body and (in_body[1] or in_body[2]))
    try:
        return float(asked) if asked else 2.0**attempt
    except ValueError:
        return 2.0**attempt


def _post(provider: dict[str, str], payload: dict[str, Any]) -> dict[str, Any]:
    api_key = os.getenv(provider["api_key_env"])
    if not api_key:
        raise LLMError(f"{provider['api_key_env']} is not set.")
    config = settings()["llm"]
    problem = "no attempt made"
    for attempt in range(config["max_retries"] + 1):
        response = None
        try:
            response = httpx.post(
                f"{provider['base_url']}/chat/completions",
                headers={"Authorization": f"Bearer {api_key}"},
                json=payload,
                timeout=config["timeout_seconds"],
            )
            if response.status_code == 200:
                return response.json()
            problem = f"HTTP {response.status_code}: {response.text[:300]}"
            # A request above the per-minute limit also gets a 429, but waiting never helps.
            too_large = "request too large" in response.text.lower()
            # Groq answers 400 when a sampled reply breaks the schema or cannot be parsed.
            bad_sample = any(
                sign in response.text for sign in ("json_validate_failed", "Parsing failed")
            )
            retryable = (
                (response.status_code == 429 and not too_large)
                or response.status_code >= 500
                or bad_sample
            )
            if not retryable:
                break
        except httpx.TransportError as error:
            problem = f"{type(error).__name__}: {error}"
        delay = _retry_delay(response, attempt)
        if delay > MAX_WAIT_SECONDS:  # e.g. the daily quota is used up
            break
        if attempt < config["max_retries"]:
            time.sleep(delay)
    raise LLMError(problem)


def _cache_path(payload: dict[str, Any]) -> Path | None:
    """Evals set LLM_CACHE_DIR so reruns are free and repeatable. The app does not."""
    directory = os.getenv("LLM_CACHE_DIR")
    if not directory:
        return None
    key = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()[:24]
    return Path(directory) / f"{key}.json"


def complete(
    node: str,
    user_content: str,
    output: type[Output],
    *,
    prompt: str | None = None,
    max_tokens: int = 2500,
) -> tuple[Output, dict[str, Any]]:
    """Run the model configured for `node`; return its parsed output and a usage record."""
    config = settings()["llm"]
    choice = config["nodes"][node]
    payload = {
        "model": choice["model"],
        "messages": [
            {"role": "system", "content": load_prompt(prompt or node)},
            {"role": "user", "content": user_content},
        ],
        "temperature": 0.2,
        "max_tokens": max_tokens,
        "response_format": {
            "type": "json_schema",
            "json_schema": {
                "name": output.__name__,
                "strict": True,
                "schema": strict_schema(output),
            },
        },
    }
    cache = _cache_path(payload)
    if cache and cache.exists():
        record = json.loads(cache.read_text(encoding="utf-8"))
        cached = True
    else:
        start = time.perf_counter()
        body = _post(config["providers"][choice["provider"]], payload)
        usage = body.get("usage", {})
        record = {
            "content": body["choices"][0]["message"].get("content") or "",
            "input_tokens": usage.get("prompt_tokens", 0),
            "output_tokens": usage.get("completion_tokens", 0),
            "latency_ms": round((time.perf_counter() - start) * 1000),
        }
        cached = False

    try:
        parsed = output.model_validate_json(record["content"])
    except ValidationError as error:
        raise LLMError(f"{node} returned output that does not match its schema: {error}") from error

    if cache and not cached:
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(record), encoding="utf-8")

    price_in, price_out = config["prices"].get(choice["model"], (0.0, 0.0))
    cost = (record["input_tokens"] * price_in + record["output_tokens"] * price_out) / 1_000_000
    return parsed, {
        "node": node,
        "model": choice["model"],
        "input_tokens": record["input_tokens"],
        "output_tokens": record["output_tokens"],
        "latency_ms": record["latency_ms"],
        "cost_usd": round(cost, 6),
        "cached": cached,
    }
