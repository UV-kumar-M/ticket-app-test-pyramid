"""Focused AI edge-case tests covering previously untested branches.

All provider interactions use deterministic fakes; no test requires an API key,
a network connection, or a real timeout.
"""

from __future__ import annotations

import asyncio
import json
import os
from typing import Any

os.environ.setdefault("SECRET_KEY", "test-only-secret-key-at-least-32-bytes-long")

import httpx
import pytest
from openai import (
    APIConnectionError,
    APITimeoutError,
    InternalServerError,
    RateLimitError,
)
from pydantic import SecretStr

import app.ai.chat as chat_module
import app.ai.client as ai_client
from app.ai import client as client_module
from app.ai import pii, triage
from app.schemas import ChatMessage, ChatRequest, TriageRequest
from tests.helpers import FakeAIClient, chunk, response


def _provider_error(kind: str) -> Exception:
    request = httpx.Request("POST", "https://example.invalid/v1/chat/completions")
    if kind == "timeout":
        return APITimeoutError(request=request)
    if kind == "connection":
        return APIConnectionError(request=request)
    if kind == "rate_limit":
        return RateLimitError(
            "rate limit",
            response=httpx.Response(429, request=request),
            body=None,
        )
    if kind == "server":
        return InternalServerError(
            "server error",
            response=httpx.Response(500, request=request),
            body=None,
        )
    raise AssertionError(f"unknown error kind: {kind}")


def _run(coro):
    return asyncio.run(coro)


class _FakeTime:
    def __init__(self, values: list[float], *, last: float | None = None) -> None:
        self._values = iter(values)
        self._last = last if last is not None else values[-1]

    def monotonic(self) -> float:
        try:
            self._last = next(self._values)
        except StopIteration:
            pass
        return self._last

    def __index__(self) -> int:
        return 0


def _suggest_with_fake(fake: FakeAIClient):
    return _run(triage.suggest_triage(TriageRequest(title="Laptop issue", description="Screen flickers")))


# ---------------------------------------------------------------------------
# T008 - client factory and PII edges
# ---------------------------------------------------------------------------


def test_get_ai_client_returns_none_without_a_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(client_module.settings, "groq_api_key", None)
    assert ai_client.get_ai_client() is None


def test_get_ai_client_returns_none_for_whitespace_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(client_module.settings, "groq_api_key", SecretStr("   \n\t  "))
    assert ai_client.get_ai_client() is None


def test_get_ai_client_builds_groq_client_without_retries(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(client_module.settings, "groq_api_key", SecretStr(" test-key "))
    monkeypatch.setattr(client_module.settings, "ai_timeout_seconds", 7.5)
    built: dict[str, Any] = {}

    class _FakeAsyncOpenAI:
        def __init__(self, **kwargs: Any) -> None:
            built.update(kwargs)

    monkeypatch.setattr(client_module, "AsyncOpenAI", _FakeAsyncOpenAI)

    result = ai_client.get_ai_client()

    assert isinstance(result, _FakeAsyncOpenAI)
    assert built == {
        "api_key": "test-key",
        "base_url": "https://api.groq.com/openai/v1",
        "timeout": 7.5,
        "max_retries": 0,
    }
    assert ai_client.GROQ_BASE_URL == "https://api.groq.com/openai/v1"


@pytest.mark.parametrize("candidate", ["123456", "1234567890123456"])
def test_mask_pii_preserves_phone_candidates_outside_valid_digit_range(candidate: str) -> None:
    assert pii.mask_pii(candidate) == candidate
    assert "[PHONE]" not in pii.mask_pii(candidate)


def test_mask_pii_returns_empty_input_unchanged() -> None:
    assert pii.mask_pii("") == ""


# ---------------------------------------------------------------------------
# T009 - triage parsing, retry, and deadline tests
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "content",
    [
        '```json\n{"category":"it","priority":"low","suggested_reply":"Restart it."}\n```',
        'Here you go: {"category":"it","priority":"low","suggested_reply":"Restart it."} Thanks!',
    ],
)
def test_extract_json_handles_fences_and_prose(content: str) -> None:
    data = triage._extract_json(content)
    assert data == {"category": "it", "priority": "low", "suggested_reply": "Restart it."}


@pytest.mark.parametrize("content", ["[]", "[1, 2, 3]", '"a string"'])
def test_extract_json_rejects_non_object_json(content: str) -> None:
    with pytest.raises(TypeError, match="Triage output must be a JSON object"):
        triage._extract_json(content)


def test_extract_json_rejects_malformed_content_without_json_object() -> None:
    with pytest.raises(json.JSONDecodeError):
        triage._extract_json("not json at all")


def test_suggest_triage_exhausted_deadline_makes_no_provider_call(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = FakeAIClient(responses=[response('{"category":"it","priority":"low","suggested_reply":"ok"}')])
    monkeypatch.setattr(triage.ai_client, "get_ai_client", lambda: fake)
    # deadline = 100.0 + 12.0; remaining probe = 113.0 -> exhausted.
    monkeypatch.setattr(triage, "time", _FakeTime([100.0, 113.0], last=113.0))

    result = _suggest_with_fake(fake)

    assert result.source.value == "manual triage"
    assert fake.calls == []


def test_suggest_triage_loop_exit_without_error_does_not_log(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    fake = FakeAIClient()
    monkeypatch.setattr(triage.ai_client, "get_ai_client", lambda: fake)
    # Deadline = 100.0 + 12.0; remaining probe = 113.0 -> loop breaks with no error.
    monkeypatch.setattr(triage, "time", _FakeTime([100.0, 113.0], last=113.0))
    caplog.clear()
    with caplog.at_level("INFO", logger="app.ai.triage"):
        result = _suggest_with_fake(fake)

    assert result.source.value == "manual triage"
    assert fake.calls == []
    assert "AI triage fallback used" not in caplog.text


def test_suggest_triage_succeeds_in_one_call(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeAIClient(
        responses=[response(json.dumps({"category": "it", "priority": "low", "suggested_reply": "Restart the device."}))]
    )
    monkeypatch.setattr(triage.ai_client, "get_ai_client", lambda: fake)

    result = _suggest_with_fake(fake)

    assert result.category.value == "it"
    assert result.source.value == "ai"
    assert len(fake.calls) == 1


def test_suggest_triage_retries_once_then_succeeds(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeAIClient(
        responses=[
            RuntimeError("transient"),
            response(json.dumps({"category": "access", "priority": "high", "suggested_reply": "Reset MFA."})),
        ]
    )
    monkeypatch.setattr(triage.ai_client, "get_ai_client", lambda: fake)

    result = _suggest_with_fake(fake)

    assert result.category.value == "access"
    assert result.source.value == "ai"
    assert len(fake.calls) == 2


def test_suggest_triage_retries_once_then_falls_back(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeAIClient(responses=[RuntimeError("first"), RuntimeError("second")])
    monkeypatch.setattr(triage.ai_client, "get_ai_client", lambda: fake)

    result = _suggest_with_fake(fake)

    assert result.source.value == "manual triage"
    assert len(fake.calls) == 2


@pytest.mark.parametrize(
    "error",
    [
        _provider_error("connection"),
        _provider_error("timeout"),
        _provider_error("rate_limit"),
        _provider_error("server"),
        ValueError("invalid"),
        json.JSONDecodeError("bad json", "bad", 0),
    ],
)
def test_suggest_triage_retries_configured_error_types(
    monkeypatch: pytest.MonkeyPatch, error: Exception
) -> None:
    fake = FakeAIClient(
        responses=[
            error,
            response(json.dumps({"category": "hr", "priority": "medium", "suggested_reply": "Check benefits."})),
        ]
    )
    monkeypatch.setattr(triage.ai_client, "get_ai_client", lambda: fake)

    result = _suggest_with_fake(fake)

    assert result.source.value == "ai"
    assert len(fake.calls) == 2


def test_suggest_triage_does_not_retry_fatal_type_error(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeAIClient(responses=[response("[1, 2]")])
    monkeypatch.setattr(triage.ai_client, "get_ai_client", lambda: fake)

    result = _suggest_with_fake(fake)

    assert result.source.value == "manual triage"
    assert len(fake.calls) == 1


def test_suggest_triage_provider_call_shape_is_preserved(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeAIClient(responses=[response(json.dumps({"category": "it", "priority": "low", "suggested_reply": "ok"}))])
    monkeypatch.setattr(triage.ai_client, "get_ai_client", lambda: fake)
    monkeypatch.setattr(triage.settings, "groq_model", "test-model")

    _suggest_with_fake(fake)

    call = fake.calls[0]
    assert call["model"] == "test-model"
    assert [message["role"] for message in call["messages"]] == ["system", "user"]
    assert call["messages"][1]["content"] == "Title: Laptop issue\nDescription: Screen flickers"
    assert call["response_format"] == {"type": "json_object"}
    assert call["temperature"] == 0


# ---------------------------------------------------------------------------
# T010 - streaming chat edge cases
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "bad_chunk",
    [
        type("NoChoices", (), {"choices": []})(),
        type("NoDelta", (), {"choices": [type("Choice", (), {"delta": None})()]})(),
    ],
)
def test_stream_chat_skips_chunks_without_content(monkeypatch: pytest.MonkeyPatch, bad_chunk: Any) -> None:
    fake = FakeAIClient(stream_chunks=[bad_chunk, chunk("Hello"), chunk(None)])
    monkeypatch.setattr(chat_module.ai_client, "get_ai_client", lambda: fake)

    parts = _run(_collect_stream(ChatRequest(messages=[ChatMessage(role="user", content="hello")])))

    assert parts == ["Hello"]
    assert len(fake.calls) == 1


def test_stream_chat_no_content_yields_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeAIClient(stream_chunks=[chunk(None)])
    monkeypatch.setattr(chat_module.ai_client, "get_ai_client", lambda: fake)

    parts = _run(_collect_stream(ChatRequest(messages=[ChatMessage(role="user", content="hello")])))

    assert parts == [chat_module.FALLBACK_MESSAGE]


def test_stream_chat_provider_error_before_token_yields_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = FakeAIClient(stream_chunks=[RuntimeError("boom")])
    monkeypatch.setattr(chat_module.ai_client, "get_ai_client", lambda: fake)

    parts = _run(_collect_stream(ChatRequest(messages=[ChatMessage(role="user", content="hello")])))

    assert parts == [chat_module.FALLBACK_MESSAGE]
    assert "interrupted" not in parts[0].lower()


async def _collect_stream(payload: ChatRequest) -> list[str]:
    return [part async for part in chat_module.stream_chat(payload)]
