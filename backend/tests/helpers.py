"""Shared deterministic helpers for the new backend edge-case suites.

These helpers are deliberately self-contained: the fake provider never performs
network I/O, and the auth helpers work against a caller-supplied ``TestClient``
whose ``get_db`` dependency is bound to an isolated ``tmp_path`` database.
"""

from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient

PROBLEM_MEDIA_TYPE = "application/problem+json"
TEST_PASSWORD = "test-only-password-2026"


def auth_headers(token: str) -> dict[str, str]:
    """Build a Bearer authorization header."""
    return {"Authorization": f"Bearer {token}"}


def register_and_login(
    client: TestClient,
    *,
    email: str,
    name: str = "Test User",
    password: str = TEST_PASSWORD,
) -> dict[str, Any]:
    """Register an employee and return the user, token, and auth headers."""
    registration = client.post(
        "/auth/register",
        json={"name": name, "email": email, "password": password},
    )
    assert registration.status_code == 201, registration.text

    login = client.post(
        "/auth/token",
        data={"username": email, "password": password},
    )
    assert login.status_code == 200, login.text

    token = login.json()["access_token"]
    return {
        "user": registration.json(),
        "token": token,
        "headers": auth_headers(token),
    }


def assert_problem(
    response: Any,
    *,
    status_code: int,
    instance: str,
) -> dict[str, Any]:
    """Assert an RFC 9457 Problem Details response and return its body."""
    assert response.status_code == status_code, response.text
    assert response.headers["content-type"].startswith(PROBLEM_MEDIA_TYPE)
    body = response.json()
    assert body["status"] == status_code
    assert body["instance"] == instance
    return body


class FakeCompletions:
    """In-memory stand-in for ``client.chat.completions``."""

    def __init__(
        self,
        *,
        responses: list[Any] | None = None,
        stream_chunks: list[Any] | None = None,
    ) -> None:
        self.responses = list(responses or [])
        self.stream_chunks = list(stream_chunks or [])
        self.calls: list[dict[str, Any]] = []

    async def create(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        if kwargs.get("stream"):
            async def _generate():
                for item in self.stream_chunks:
                    if isinstance(item, Exception):
                        raise item
                    yield item

            return _generate()
        if not self.responses:
            raise AssertionError("No fake response configured")
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


class FakeChat:
    def __init__(self, completions: FakeCompletions) -> None:
        self.completions = completions


class FakeAIClient:
    """Deterministic provider double with call recording and no I/O."""

    def __init__(
        self,
        *,
        responses: list[Any] | None = None,
        stream_chunks: list[Any] | None = None,
    ) -> None:
        self.chat = FakeChat(
            FakeCompletions(responses=responses, stream_chunks=stream_chunks)
        )

    @property
    def calls(self) -> list[dict[str, Any]]:
        return self.chat.completions.calls


class Message:
    def __init__(self, content: str) -> None:
        self.content = content


class Choice:
    def __init__(self, content: str) -> None:
        self.message = Message(content)


class CompletionResponse:
    def __init__(
        self,
        content: str,
        *,
        prompt_tokens: int = 10,
        completion_tokens: int = 5,
    ) -> None:
        self.choices = [Choice(content)]
        self.usage = type(
            "Usage",
            (),
            {
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
            },
        )()


class Delta:
    def __init__(self, content: str | None) -> None:
        self.content = content


class StreamChoice:
    def __init__(self, content: str | None) -> None:
        self.delta = Delta(content)


class StreamChunk:
    def __init__(self, content: str | None) -> None:
        self.choices = [StreamChoice(content)]


def response(content: str, **kwargs: Any) -> CompletionResponse:
    """Build a non-streaming completion response."""
    return CompletionResponse(content, **kwargs)


def chunk(content: str | None) -> StreamChunk:
    """Build a streaming completion chunk."""
    return StreamChunk(content)
