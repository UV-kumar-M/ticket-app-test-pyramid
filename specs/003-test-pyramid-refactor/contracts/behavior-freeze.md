# Contract: Frozen AI Triage Behavior

**Feature**: `003-test-pyramid-refactor` | **Date**: 2026-12-09

This contract freezes the observable behavior of `backend/app/ai/triage.py` before and after the
refactor. Any change to an item below is a contract violation, not a refactor.

## Public surface

```python
async def suggest_triage(payload: TriageRequest) -> TriageResponse: ...
def manual_fallback() -> TriageResponse: ...
```

- `suggest_triage` keeps its name, parameter type, return type, and async nature.
- `manual_fallback` keeps its name and return values.
- `FALLBACK_REPLY` text and `_TRANSIENT_ERRORS` membership are unchanged.

## Fallback response

```json
{
  "category": "general",
  "priority": "medium",
  "suggested_reply": "Thanks for contacting support. A team member will review your request and follow up with you shortly.",
  "source": "manual triage"
}
```

## Provider call shape

When a provider client exists, each attempt calls exactly:

```python
await asyncio.wait_for(
    client.chat.completions.create(
        model=settings.groq_model,
        messages=[
            {"role": "system", "content": load_prompt("triage_v1.txt")},
            {"role": "user", "content": f"Title: {mask_pii(payload.title)}\nDescription: {mask_pii(payload.description)}"},
        ],
        response_format={"type": "json_object"},
        temperature=0,
    ),
    timeout=remaining,
)
```

- Prompt version is `triage_v1`.
- System message precedes the user message.
- `Title:` and `Description:` labels, newline, masking placeholders, and field order are unchanged.
- No other provider options are added or removed.
- Raw email addresses and phone numbers must never appear in the outbound messages.

## Timing and attempt matrix

- Overall deadline: `time.monotonic() + settings.ai_timeout_seconds` (default 12s).
- Maximum attempts: **2**.
- Before each attempt, compute `remaining = deadline - time.monotonic()`; if `remaining <= 0`, stop
  without calling the provider.
- `asyncio.wait_for` receives `remaining` as its timeout.

| Scenario | Provider calls | Result |
| --- | --- | --- |
| No client (missing/blank key) | 0 | `manual_fallback()` |
| Deadline exhausted before first attempt | 0 | `manual_fallback()`; no error log because no error was recorded |
| First attempt succeeds | 1 | AI response (`source="ai"`) |
| First attempt retryable, second succeeds | 2 | AI response |
| First attempt retryable, second retryable | 2 | `manual_fallback()` |
| First attempt retryable, no budget for retry | 1 | `manual_fallback()` |
| Non-retryable unexpected exception | 1 | `manual_fallback()` |

## Retry classification

Retryable on the first attempt when budget remains:

`pydantic.ValidationError`, `ValueError`, `json.JSONDecodeError`, `APITimeoutError`,
`APIConnectionError`, `RateLimitError`, `InternalServerError`, `RuntimeError`.

Fatal on the first attempt (no retry):

Any other `Exception`, including the `TypeError` raised when provider content parses to a non-object
JSON value.

## Parsing behavior

1. Trim whitespace.
2. If the text starts with a triple-backtick fence, drop the opening fence line and a closing
   fence line, then trim.
3. Try `json.loads`.
4. On `JSONDecodeError`, take the substring from the first `{` through the last `}` and parse it; if
   either brace is missing or the ordering is invalid, re-raise the original error.
5. If the parsed value is not an object, raise `TypeError("Triage output must be a JSON object")`.
6. Validate with `TriageLLMOutput` (`category`, `priority`, `suggested_reply`; whitespace-only reply
   rejected).
7. Map to `TriageResponse(category=..., priority=..., suggested_reply=..., source="ai")`.

## Logging

- On fallback after at least one recorded error:
  `logger.info("AI triage fallback used: %s", type(last_error).__name__)`.
- No prompt, ticket content, PII, provider payload, or API key is logged.
- No log line is emitted when the client is missing or the loop exits with no error.

## Test double contract

Tests substitute `app.ai.client.get_ai_client` with a fake exposing
`fake.chat.completions.create(**kwargs)`:

- `async def create(**kwargs)` records kwargs in `calls`.
- Non-streaming: pop the next configured item; return it or raise it.
- Streaming (`stream=True`): return an async iterator over configured chunks; an exception item is
  raised at that point.
- The fake never performs network I/O and never reads `GROQ_API_KEY`.

## Frozen test file

`backend/tests/test_ai.py` must be byte-for-byte unchanged. Verification:

```powershell
git diff --exit-code -- backend/tests/test_ai.py
```

The exit code must be `0`. Editing, skipping, weakening, or reformatting that file violates the
feature contract.
