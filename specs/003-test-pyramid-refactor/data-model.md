# Phase 1 Data Model: Test Pyramid Refactor and QA-to-Dev Handoff

**Feature**: `003-test-pyramid-refactor` | **Date**: 2026-12-09

## Persisted data impact

**No changes.** This feature adds no tables, columns, indexes, migrations, or ORM fields. The
application schema, `backend/SPEC.md`, `backend/openapi.json`, prompts, and API contracts are
unchanged. `backend/tickets.db` is never opened by the new tests.

The entities below describe test fixtures, generated artifacts, and the QA handoff document. They are
not database models.

## Test data entities

### Isolated Backend Test Database

| Property | Rule |
| --- | --- |
| Location | `tmp_path` per test/module, e.g. `tmp_path / "ai_edge.db"` |
| Schema | Created by `Base.metadata.create_all()` inside the test fixture only (never app code) |
| Foreign keys | `PRAGMA foreign_keys=ON` via the test engine event |
| Lifetime | Created and disposed per test fixture; deleted with `tmp_path` |
| Shared state | None; no test reads or writes `backend/tickets.db` |
| Seed data | Registered through the API inside each test; no shared seeded rows |

### Deterministic AI Test Double

| Field | Type | Rule |
| --- | --- | --- |
| `responses` | ordered list | Returned or raised one per non-streaming call |
| `stream_chunks` | ordered list | Yielded for streaming calls; an exception item raises mid-stream |
| `calls` | list of request kwargs | Records every provider call for message/PII/count assertions |
| Network behavior | none | Never performs I/O and never requires an API key |
| Failure modes | configured | Success, malformed content, validation-invalid content, transient error, timeout |

### Coverage Report

| Field | Rule |
| --- | --- |
| Scope | `backend/app/` only; test files, migrations, prompts, evaluation fixtures excluded |
| Metrics | Statements, missed lines, branches, partial branches, total percentage |
| Floor | 80% aggregate line+branch coverage; run fails below it |
| Output | Terminal `term-missing` report; optional machine-readable artifact |
| Determinism | Same revision/environment produces identical pass/fail and coverage totals across three runs |

### Playwright Run Artifact

| Field | Rule |
| --- | --- |
| Browser | Microsoft Edge channel (`msedge`) on Windows |
| Data store | Disposable `backend/e2e_tickets.db`, recreated by the existing webServer command |
| Run marker | Unique ticket title per test run (`E2E lifecycle <timestamp>-<suffix>`) |
| Report | `frontend/playwright-report/index.html`, gitignored |
| Result fields | Scenario name, project, status, duration, error/trace on failure |
| Isolation | No manual cleanup; no deletion of seeded data; no reliance on prior-run rows |

## Ticket lifecycle state model (unchanged behavior, now E2E-verified)

```text
open --(agent)--> in_progress --(agent)--> closed
  |                    |
  +--(agent)-----------+--> resolved --(agent)--> closed
```

Rules exercised by the E2E scenario:

| Actor | Allowed | Forbidden |
| --- | --- | --- |
| Employee | Create own ticket; read/comment on own ticket; edit own ticket fields except status | Change status, delete tickets, list other users' tickets, manage users |
| Agent | List/read all tickets; change status; delete; manage users | — |

The lifecycle scenario uses only `open → in_progress → closed`. `resolved` remains a valid
transition but is outside the scenario scope.

## Refactor helper model (`backend/app/ai/triage.py`)

| Helper | Input | Output | Side effects |
| --- | --- | --- | --- |
| `manual_fallback` | none | `TriageResponse` | none |
| `_build_user_content` | `TriageRequest` | masked user string | none |
| `_build_messages` | system prompt, user content | provider message list | none |
| `_request_completion` | client, messages, timeout | raw content string | one provider call |
| `_parse_suggestion` | raw content | `TriageResponse` | none |
| `_is_retryable` | exception | bool | none |
| `_run_attempt` | client, messages, remaining budget | success/retryable/fatal outcome | one provider call on attempt |
| `suggest_triage` | `TriageRequest` | `TriageResponse` | 0–2 provider calls; fallback log on exhaust |

Validation rules for the refactor are captured as a freeze contract in
[contracts/behavior-freeze.md](./contracts/behavior-freeze.md).

## QA handoff document entities

### Defect Record

| Field | Required | Rule |
| --- | --- | --- |
| `id` | yes | Stable identifier (e.g. `DEF-001`) |
| `title` | yes | One-line observable symptom |
| `environment` | yes | Build/revision, browser, OS, data set |
| `severity` | yes | `blocker \| critical \| major \| minor \| trivial` |
| `priority` | yes | `P1 \| P2 \| P3 \| P4` |
| `preconditions` | yes | Role, account, data state |
| `steps` | yes | Numbered, reproducible |
| `expected` / `actual` | yes | Distinct, observable outcomes |
| `evidence` | yes | Screenshot, trace, log excerpt, or spec link; no secrets/PII |
| `reproducibility` | yes | Always / intermittent with rate / once |
| `suspected_area` | yes | Module or journey |
| `status` | yes | `open \| fixed \| verified \| deferred` |
| `owner` | yes | Role or person, no credentials |
| `linked_test_or_charter` | yes | Regression test or charter id |

### Exploratory Charter

| Field | Required | Rule |
| --- | --- | --- |
| `id` | yes | `CH-01` … `CH-05`; exactly five |
| `mission` | yes | One-sentence testing goal |
| `target_area` | yes | Screen/module/journey |
| `risks_or_heuristics` | yes | At least two risks or heuristics |
| `timebox` | yes | Explicit duration |
| `environment_and_data` | yes | Browser, accounts, data setup |
| `outcome` | yes | Findings, defects, or follow-ups |

### QA Playwright Scenario

| Field | Required | Rule |
| --- | --- | --- |
| `id` | yes | `QA-E2E-01` … `QA-E2E-03`; exactly three |
| `objective` | yes | User risk being proven |
| `preconditions` | yes | Accounts, seed state, route mocks |
| `steps` | yes | Numbered user-visible actions |
| `expected_result` | yes | Observable assertion |
| `automation_status` | yes | `automated \| manual evidence` |
| `spec_link_or_evidence` | yes | Path to spec or captured evidence |

### Five-line Reflection

Exactly five non-empty lines covering: (1) what worked in the QA/developer handoff, (2) the biggest
risk, (3) ownership of follow-up, (4) what to change next time, and (5) confirmation that evidence
and reports are linked. No secrets, tokens, passwords, or unmasked personal data.
