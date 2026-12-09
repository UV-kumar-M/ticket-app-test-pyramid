# Implementation Plan: Test Pyramid Refactor and QA-to-Dev Handoff

**Branch**: `003-test-pyramid-refactor` | **Date**: 2026-12-09 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/003-test-pyramid-refactor/spec.md`

## Summary

Close the remaining backend coverage gaps and make the suite enforce an 80% floor, add two
Microsoft Edge Playwright journeys (full ticket lifecycle and AI triage apply/fallback with a
network-level mock), refactor `backend/app/ai/triage.py` into small single-responsibility helpers
without changing observable behavior or the existing `test_ai.py`, and deliver
`docs/qa-handoff.md` with the defect format, five exploratory charters, three QA scenarios, the
defect log, and a five-line reflection.

The baseline is already measured: **110 tests pass, 90% total line+branch coverage** (847
statements, 61 missed, 138 branches, 27 partial). The work is therefore gap-closing and
enforcement, not a first-time coverage effort. No production API, schema, prompt, migration, or UI
behavior changes are planned. The only production code touched is `app/ai/triage.py`, and its
public function and side effects are frozen by contract.

## Technical Context

**Language/Version**: Python 3.14+ (backend); TypeScript ~6.0 / React 19 (frontend)

**Primary Dependencies**: pytest, pytest-cov 7.x, FastAPI `TestClient`/httpx, `openai` SDK types,
Playwright 1.65 (`@playwright/test`), Microsoft Edge channel. Existing FastAPI/SQLAlchemy/Pydantic
stack is unchanged; **no new runtime dependency** is introduced.

**Storage**: Per-test SQLite database under pytest `tmp_path`; Playwright uses disposable
`backend/e2e_tickets.db` created by the existing `webServer` command. `backend/tickets.db` is never
opened by tests. No schema or migration change.

**Testing**: pytest with branch coverage (`pytest-cov`), Playwright on `msedge` with the `list` and
`html` reporters, plus the existing `ruff`, `bandit`, `pip-audit`, frontend `lint`, and `build`
gates.

**Target Platform**: Windows/PowerShell local development; Microsoft Edge channel; Linux-compatible
backend.

**Project Type**: Web application monorepo (`backend/` + `frontend/`).

**Performance Goals**: Full backend suite (including coverage) completes in under 120 seconds on
the development machine; the lifecycle spec completes in under 60 seconds per run; the full Edge
suite completes in under 5 minutes; three consecutive lifecycle runs finish without manual cleanup.

**Constraints**: `tests/test_ai.py` remains byte-for-byte unchanged; no test may call a real AI
provider or require an AI key; no sleeps or real timeouts; no `create_all()` in application code;
no wildcard CORS; no secrets in code or docs; no production behavior or contract change; existing
E2E intent and seeded credentials are preserved; all artifacts are generated on the feature branch
and delivered via PR.

**Scale/Scope**: One refactored module (`app/ai/triage.py`), roughly two new backend test modules
(AI edge cases and core-route edge cases), two new Playwright specs, one QA handoff document,
coverage/Playwright configuration, and no application schema changes.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Gate | Status |
| --- | --- | --- |
| I. Spec-Driven Delivery | Approved spec exists under `specs/003-test-pyramid-refactor/`; plan precedes tasks and implementation; scope matches the spec | PASS |
| II. Backend Standards | Python 3.14+/FastAPI/Pydantic v2/SQLAlchemy 2.0; no schema change or `create_all()`; RFC 9457 handlers untouched; `ruff` remains a gate | PASS |
| III. Frontend Standards | React 19 + TS strict + Vite; E2E uses Playwright against the Microsoft Edge channel; no ad-hoc `fetch` is introduced | PASS |
| IV. Security & Access Control | Tests use test-only secrets and deterministic doubles; no real provider call; no secrets or unmasked PII in code, reports, or `docs/qa-handoff.md`; RBAC/ownership behavior remains covered | PASS |
| V. Quality Gates & Merge Discipline | Backend tests/coverage, `ruff`, frontend lint/build, and all E2E scenarios must pass; work is delivered on a feature branch and PR | PASS |

No violations. Complexity Tracking is intentionally empty.

## Project Structure

### Documentation (this feature)

```text
specs/003-test-pyramid-refactor/
├── plan.md              # This file (/speckit.plan output)
├── research.md          # Phase 0 output
├── data-model.md        # Phase 1 output
├── quickstart.md        # Phase 1 output
├── contracts/
│   ├── behavior-freeze.md   # Frozen triage behavior + test double contract
│   └── test-and-e2e.md      # Coverage command, E2E lifecycle, and triage mock contracts
├── checklists/
│   └── requirements.md  # Spec quality checklist
└── tasks.md             # Phase 2 output (/speckit.tasks - NOT created here)
```

### Source Code (repository root)

```text
backend/
├── app/
│   └── ai/
│       └── triage.py            # Refactor only: orchestration + small helpers
├── tests/
│   ├── test_ai.py               # FROZEN: byte-for-byte unchanged
│   ├── helpers.py               # NEW: shared fake-client/auth helpers for new edge-case modules
│   ├── test_ai_edge_cases.py    # NEW: client factory, masking, fences, retry/deadline, chat edge cases
│   ├── test_core_edge_cases.py  # NEW: auth alias/error paths, handlers, DB dependency, seed main, SLA loop
│   └── test_api.py              # Existing integration/AuthZ tests (unchanged)
├── pyproject.toml               # pytest addopts + coverage run/report configuration
├── .gitignore                   # NEW entries: .coverage, coverage.xml, htmlcov/
└── .coveragerc                  # NOT used; configuration lives in pyproject.toml

frontend/
├── playwright.config.ts         # reporters: list + html; Edge project unchanged
├── tests/e2e/
│   ├── auth-scope.spec.ts       # Existing (unchanged)
│   ├── sla-ticket.spec.ts       # Existing (unchanged)
│   ├── sla-summary.spec.ts      # Existing (unchanged)
│   ├── ticket-lifecycle.spec.ts # NEW: employee create -> agent in_progress -> closed
│   ├── ai-triage.spec.ts        # NEW: route-mocked suggestion/apply + mocked failure
│   └── support.ts               # NEW: shared sign-in/create/search helpers for new specs
└── playwright-report/           # Generated HTML report (already gitignored)

docs/
└── qa-handoff.md                # NEW: defect format, 5 charters, 3 QA scenarios, defect log, reflection
```

**Structure Decision**: The existing monorepo layout is preserved. New backend tests live beside
the current suite but in separate files so `test_ai.py` stays frozen and reviewable. New E2E specs
reuse a small shared helper module local to `tests/e2e/`; the three existing specs are not edited.
The QA artifact lives in the existing `docs/` folder next to `architecture.md`.

## Design Highlights

### Coverage enforcement

- Add `[tool.pytest.ini_options] addopts` so `uv run python -m pytest` always measures coverage with
  `--cov=app --cov-branch --cov-report=term-missing`; CI and local runs use the same command.
- Add `[tool.coverage.run]` with `source = ["app"]`, `branch = true`, and an exclude for the
  `if __name__ == "__main__":` guard; add `[tool.coverage.report] fail_under = 80` and
  `show_missing = true`.
- `pytest-cov>=7.1.0` is already in the dev dependency group; no runtime dependency change.
- Add `.coverage`, `coverage.xml`, and `htmlcov/` to `backend/.gitignore` so generated artifacts are
  never committed.
- Baseline per-module gaps to close are recorded in [research.md](./research.md) (R-002) and drive
  the new unit/integration tests.

### Test placement (pyramid balance)

- Pure logic and provider-boundary branches: focused unit tests (`app/ai/client.py`, `pii.py`,
  `triage.py`, `chat.py`, `auth.py` claim helpers, `sla.py`, `schemas.py`, `exceptions.py`).
- HTTP behavior and RBAC: integration tests through `TestClient` (duplicate email paths, unhandled
  exception middleware, triage-source default, DB dependency lifecycle).
- User journeys: only the two new Playwright specs; no unit scenario is duplicated in the browser.

### Triage refactor

`triage.py` keeps `manual_fallback()` and `suggest_triage()` public. The main function becomes a
short orchestrator; helpers own one responsibility each:

- `_build_user_content(payload)` — mask title/description and format the outbound user message.
- `_build_messages(system_prompt, user_content)` — construct the exact provider message list.
- `_request_completion(client, messages, timeout)` — one `asyncio.wait_for` provider call and
  content extraction.
- `_parse_suggestion(content)` — fence stripping, JSON extraction, schema validation, response
  mapping.
- `_run_attempt(...)` / `_is_retryable(exc)` — one attempt and retry classification.
- `suggest_triage()` — client guard, deadline, at most two attempts, fallback, and log intent.

Frozen invariants: function name/signature/return type, masked outbound content, prompt version,
message order, `response_format={"type":"json_object"}`, `temperature=0`, timeout budget, one retry,
fallback values and source, provider call count/order, and logging only the exception class name.

### E2E lifecycle

`ticket-lifecycle.spec.ts` uses the seeded employee (`ada@example.com`) and agent
(`grace@example.com`) accounts. Each run creates a unique title (`E2E lifecycle <timestamp>-<rand>`),
asserts the open state in detail, signs out, signs in as agent, finds the ticket via the `Search`
field, changes `Ticket status` to `In Progress`, asserts the badge and reload persistence, then
changes it to `Closed`, and asserts both detail and list/search contexts plus a reload. No database
cleanup, no dependency on total ticket counts, and no seeded-data deletion.

### E2E triage mock

`ai-triage.spec.ts` installs `page.route('**/ai/triage', ...)` before opening the form, fulfills a
deterministic JSON body, asserts the request method/path and call count, applies the suggestion,
checks the Category/Priority/Suggested reply fields, creates the ticket, and verifies the created
detail. A second test fulfills a problem+json failure and verifies a readable error while manual
creation still succeeds. Because the Playwright backend env has no `GROQ_API_KEY`, a missed route
cannot reach a real provider; it would return the manual fallback instead.

### Playwright reporting

`reporter` becomes `[['list'], ['html', { outputFolder: 'playwright-report', open: 'never' }]]`.
`frontend/playwright-report/` is already ignored at the repository root, so the report is generated
but not committed.

### QA handoff

`docs/qa-handoff.md` is written from executed evidence, not aspiration: charters record actual
outcomes, the three QA Playwright scenarios map to the two new specs plus one existing/auth-adjacent
scenario, the defect log records every finding with severity/repro/root cause/fix/regression/status
(or an explicit "no defects found" statement), and the reflection is exactly five lines. The
document references the coverage and Playwright reports and contains no secrets or PII.

## Post-Design Constitution Re-Check

| Gate | Re-check |
| --- | --- |
| Backend standards | PASS — only test code, configuration, and a behavior-preserving refactor; no schema, migration, route, prompt, or error-contract change |
| Frontend standards | PASS — existing typed API boundary untouched; Playwright remains on the Edge channel; no ad-hoc `fetch` |
| Security | PASS — deterministic doubles, test-only secret, no provider calls, no secret/PII in docs or reports, RBAC coverage retained |
| Quality gates | PASS — coverage floor enforced at 80% with branch data; `test_ai.py` frozen; existing E2E intent preserved; lint/build gates unchanged |
| Spec-driven | PASS — research, data model, contracts, and quickstart are generated before tasks/implementation |

## Complexity Tracking

> No constitution violations were required to deliver this feature.

| Violation | Why Needed | Simpler Alternative Rejected Because |
|-----------|------------|-------------------------------------|
| _(none)_ | — | — |

## Phase Handoff

- **Phase 0**: [research.md](./research.md) records the coverage, determinism, refactor, E2E
  isolation, mocking, reporting, and handoff decisions with alternatives.
- **Phase 1**: [data-model.md](./data-model.md),
  [contracts/behavior-freeze.md](./contracts/behavior-freeze.md),
  [contracts/test-and-e2e.md](./contracts/test-and-e2e.md), and [quickstart.md](./quickstart.md).
- **Phase 2**: `/speckit.tasks` derives ordered, independently testable tasks from these artifacts.
