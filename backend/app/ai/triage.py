"""Triage service: mask, prompt, validate, retry once, fall back."""

from __future__ import annotations

import asyncio
import json
import logging
import time
from dataclasses import dataclass
from typing import Any

from openai import (
    APIConnectionError,
    APITimeoutError,
    InternalServerError,
    RateLimitError,
)
from pydantic import ValidationError

from app.ai import client as ai_client
from app.ai.pii import mask_pii
from app.ai.prompt import TRIAGE_PROMPT_VERSION, load_prompt
from app.config import settings
from app.schemas import TriageLLMOutput, TriageRequest, TriageResponse

logger = logging.getLogger(__name__)

FALLBACK_REPLY = (
    "Thanks for contacting support. A team member will review your request "
    "and follow up with you shortly."
)
_TRANSIENT_ERRORS = (APITimeoutError, APIConnectionError, RateLimitError, InternalServerError)


@dataclass(frozen=True)
class _AttemptOutcome:
    """Result of a single provider attempt."""

    response: TriageResponse | None = None
    error: Exception | None = None
    retryable: bool = False


def manual_fallback() -> TriageResponse:
    return TriageResponse(
        category="general",
        priority="medium",
        suggested_reply=FALLBACK_REPLY,
        source="manual triage",
    )


def _strip_fences(text: str) -> str:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()
    return cleaned


def _extract_json(text: str) -> dict[str, Any]:
    cleaned = _strip_fences(text)
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError:
        # best-effort: grab first JSON object
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start == -1 or end == -1 or end <= start:
            raise
        data = json.loads(cleaned[start : end + 1])
    if not isinstance(data, dict):
        raise TypeError("Triage output must be a JSON object")
    return data


def _build_user_content(payload: TriageRequest) -> str:
    return (
        f"Title: {mask_pii(payload.title)}\n"
        f"Description: {mask_pii(payload.description)}"
    )


def _build_messages(system_prompt: str, user_content: str) -> list[dict[str, str]]:
    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_content},
    ]


async def _request_completion(
    client: Any, messages: list[dict[str, str]], remaining: float
) -> str:
    response = await asyncio.wait_for(
        client.chat.completions.create(
            model=settings.groq_model,
            messages=messages,
            response_format={"type": "json_object"},
            temperature=0,
        ),
        timeout=remaining,
    )
    return (response.choices[0].message.content or "").strip()


def _parse_suggestion(content: str) -> TriageResponse:
    parsed = TriageLLMOutput.model_validate(_extract_json(content))
    return TriageResponse(
        category=parsed.category.value,
        priority=parsed.priority.value,
        suggested_reply=parsed.suggested_reply,
        source="ai",
    )


def _is_retryable(exc: Exception) -> bool:
    return isinstance(
        exc,
        (ValidationError, ValueError, json.JSONDecodeError, *_TRANSIENT_ERRORS, RuntimeError),
    )


async def _run_attempt(
    client: Any, messages: list[dict[str, str]], remaining: float
) -> _AttemptOutcome:
    try:
        content = await _request_completion(client, messages, remaining)
        return _AttemptOutcome(response=_parse_suggestion(content))
    except Exception as exc:  # noqa: BLE001 - classified, never re-raised
        return _AttemptOutcome(error=exc, retryable=_is_retryable(exc))


async def suggest_triage(payload: TriageRequest) -> TriageResponse:
    """Return an AI suggestion or a safe manual fallback."""
    client = ai_client.get_ai_client()
    if client is None:
        return manual_fallback()

    messages = _build_messages(
        load_prompt(f"{TRIAGE_PROMPT_VERSION}.txt"),
        _build_user_content(payload),
    )
    deadline = time.monotonic() + settings.ai_timeout_seconds
    last_error: Exception | None = None

    for attempt in range(2):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        outcome = await _run_attempt(client, messages, remaining)
        if outcome.response is not None:
            return outcome.response
        last_error = outcome.error
        # retry only if the error is retryable and we have budget for a second attempt
        if attempt == 0 and outcome.retryable and (deadline - time.monotonic()) > 0:
            continue
        break

    if last_error is not None:
        logger.info("AI triage fallback used: %s", type(last_error).__name__)
    return manual_fallback()
