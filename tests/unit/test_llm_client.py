import httpx
import pytest

from agent import llm_client
from agent.handoffs import ClaimReport, CritiqueText
from agent.llm_client import LLMError, complete, strict_schema


def reply(status=200, content='{"approved": true, "feedback": "ok"}', headers=None):
    body = {"choices": [{"message": {"content": content}}], "usage": {"prompt_tokens": 1_000_000}}
    return httpx.Response(status, json=body, headers=headers)


@pytest.fixture
def http(monkeypatch):
    """Queue HTTP replies; returns the queue and the list of sleeps."""
    queue, sleeps = [], []

    def post(*args, **kwargs):
        item = queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    monkeypatch.setenv("GROQ_API_KEY", "test")
    monkeypatch.delenv("LLM_CACHE_DIR", raising=False)
    monkeypatch.setattr(llm_client.httpx, "post", post)
    monkeypatch.setattr(llm_client.time, "sleep", sleeps.append)
    return queue, sleeps


def test_schema_is_strict_at_every_level():
    schema = strict_schema(ClaimReport)
    nested = schema["$defs"]["ClaimCheck"]
    for node in (schema, nested):
        assert node["additionalProperties"] is False
        assert set(node["required"]) == set(node["properties"])


def test_temporary_failures_are_retried(http):
    queue, sleeps = http
    queue += [reply(429, headers={"retry-after": "3"}), httpx.ConnectError("down"), reply()]
    result, usage = complete("critic", "x", CritiqueText)
    assert result.approved and sleeps == [3.0, 2.0]
    assert usage["cost_usd"] == pytest.approx(0.33)


@pytest.mark.parametrize("sign", ["json_validate_failed", "Parsing failed. The model generated"])
def test_a_malformed_reply_is_sampled_again(http, sign):
    queue, sleeps = http
    queue += [httpx.Response(400, text=sign), reply()]
    result, _ = complete("critic", "x", CritiqueText)
    assert result.approved and len(sleeps) == 1


def test_long_quota_waits_fail_fast(http):
    queue, sleeps = http
    queue += [reply(429, headers={"retry-after": "864"})]
    with pytest.raises(LLMError, match="429"):
        complete("critic", "x", CritiqueText)
    assert sleeps == []


def test_oversized_requests_are_not_retried(http):
    queue, sleeps = http
    text = '{"error": {"message": "Request too large for model: Limit 1000, Requested 2500."}}'
    queue += [httpx.Response(429, text=text)]
    with pytest.raises(LLMError, match="too large"):
        complete("critic", "x", CritiqueText)
    assert sleeps == []


def test_permanent_errors_and_bad_output_raise(http):
    queue, _ = http
    queue += [reply(401)]
    with pytest.raises(LLMError, match="401"):
        complete("critic", "x", CritiqueText)
    queue += [reply(content='{"approved": "maybe"}')]
    with pytest.raises(LLMError, match="schema"):
        complete("critic", "x", CritiqueText)


def test_missing_key_is_a_clear_error(http, monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY")
    with pytest.raises(LLMError, match="GROQ_API_KEY is not set"):
        complete("critic", "x", CritiqueText)


def test_cache_avoids_a_second_request(http, monkeypatch, tmp_path):
    queue, _ = http
    monkeypatch.setenv("LLM_CACHE_DIR", str(tmp_path))
    queue += [reply()]
    assert complete("critic", "x", CritiqueText)[1]["cached"] is False
    assert complete("critic", "x", CritiqueText)[1]["cached"] is True


@pytest.mark.parametrize(
    ("response", "seconds"),
    [
        (httpx.Response(429, headers={"retry-after": "7"}), 7),
        (httpx.Response(429, text='[{"error": {"details": [{"retryDelay": "31s"}]}}]'), 31),
        (httpx.Response(429, text="Quota exceeded. Please retry in 12.5s."), 12.5),
        (httpx.Response(503, text="overloaded"), 4),
        (None, 4),
    ],
)
def test_waits_as_long_as_the_provider_asks(response, seconds):
    assert llm_client._retry_delay(response, attempt=2) == seconds
