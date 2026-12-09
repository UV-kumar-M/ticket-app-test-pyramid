# Tasks: Test Pyramid Refactor and QA-to-Dev Handoff

**Input**: Design documents from `/specs/003-test-pyramid-refactor/`

**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/`, `quickstart.md`

**Tests**: Required. This feature's deliverables are test coverage, E2E automation, and a QA
handoff record, so the test-writing tasks below are implementation tasks, not optional extras.

**Organization**: Tasks are grouped by user story so each story can be implemented and verified
independently. Story priorities come from `spec.md`.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no incomplete dependencies)
- **[Story]**: `US1`–`US5`, matching `spec.md`
- Every task includes an exact repository-relative file path or artifact path

## Path Conventions

Web application monorepo: `backend/` (FastAPI, pytest) and `frontend/` (React, Playwright). Feature
documents live under `specs/003-test-pyramid-refactor/`. Paths below are relative to the repository
root unless a command changes directory.

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Configure coverage enforcement, artifact hygiene, Playwright reporting, and confirm the
baseline before any story work.

- [X] T001 Configure coverage enforcement in `backend/pyproject.toml`: add `[tool.pytest.ini_options] addopts = "--cov=app --cov-branch --cov-report=term-missing"`, `[tool.coverage.run] source = ["app"]` with `branch = true`, and `[tool.coverage.report] fail_under = 80` with `show_missing = true`; exclude only the `if __name__ == "__main__":` guard. Implements `data-model.md: Coverage Report.Scope`, `data-model.md: Coverage Report.Floor`, and `data-model.md: Coverage Report.Output`.
- [X] T002 [P] Add `.coverage`, `.coverage.*`, `coverage.xml`, and `htmlcov/` to `backend/.gitignore` so generated coverage artifacts are never committed.
- [X] T003 [P] Update `frontend/playwright.config.ts` to `reporter: [['list'], ['html', { outputFolder: 'playwright-report', open: 'never' }]]`, keeping the existing `msedge` project, `workers: 1`, and `webServer` blocks. Implements `data-model.md: Playwright Run Artifact.Report`.
- [X] T004 Sync dependencies and confirm the pre-change baseline after T001–T003: run `uv sync` in `backend/` and `npm install` in `frontend/`, then `uv run python -m pytest -q` and `npm run lint`; confirm the baseline is 110 passing tests and roughly 90% total coverage before editing `backend/app/ai/triage.py`.

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Shared test harnesses used by multiple stories. No user story work starts until this
phase is complete.

**⚠️ CRITICAL**: Complete this phase before starting US1–US5.

- [X] T005 [P] Create `backend/tests/helpers.py` with `auth_headers`, `register_and_login`, `assert_problem`, and deterministic `FakeAIClient`/`FakeCompletions`/response/chunk helpers. The fake must record every `create()` call, return configured responses or raise configured exceptions, yield configured stream chunks, and never perform network I/O. Implements `data-model.md: Deterministic AI Test Double.responses`, `data-model.md: Deterministic AI Test Double.stream_chunks`, `data-model.md: Deterministic AI Test Double.calls`, `data-model.md: Deterministic AI Test Double.Network behavior`, and `data-model.md: Deterministic AI Test Double.Failure modes`.
- [X] T006 [P] Create `frontend/tests/e2e/support.ts` with shared `signIn`, `createTicket`, `searchForTicket`, and pagination-safe lookup helpers for the new specs; do not modify the three existing E2E specs.
- [X] T007 [P] Verify the frozen baseline guard: run `git diff --exit-code -- backend/tests/test_ai.py` and capture the current coverage summary, confirming the file is clean and preserving the numbers for comparison in T020 and T030 before US1 and US4 begin.

**Checkpoint**: Shared fakes, E2E helpers, coverage config, and the frozen-file guard are ready.

---

## Phase 3: User Story 1 — Close backend coverage gaps with deterministic tests (Priority: P1) 🎯 MVP

**Goal**: Cover the named untested branches in `backend/app/ai/` and core routes, enforce an 80%
floor, and make three consecutive runs deterministic with zero real provider calls.

**Independent Test**: From `backend/`, run `uv run python -m pytest -q` with no AI key. All tests
pass, total coverage is at least 80%, the per-module report shows the named gaps are closed, and no
outbound AI request is made. Repeat three times and compare outcomes.

### Implementation for User Story 1

- [X] T008 [P] [US1] Add AI client-factory and PII edge-case tests to `backend/tests/test_ai_edge_cases.py`: missing key → `None`, whitespace-only key → `None`, valid key → client with the fixed Groq base URL/timeout/`max_retries=0`, phone candidates outside 7–15 digits preserved, and empty input returned unchanged. Uses the fake/guard from `backend/tests/helpers.py`.
- [X] T009 [US1] Add triage parsing, retry, and deadline tests to `backend/tests/test_ai_edge_cases.py`: fenced JSON, prose-wrapped JSON, non-object JSON, deadline exhausted before the first attempt, loop exit with no recorded error, one-call success, two-call retry-success, two-call retry-failure, and no-retry fatal error. Depends on T008 because both edit the same file.
- [X] T010 [US1] Add streaming-chat edge-case tests to `backend/tests/test_ai_edge_cases.py`: chunks with empty `choices` are skipped, a stream with no content yields the readable fallback, and a provider error before the first token yields the fallback rather than an interruption notice. Depends on T009 because both edit the same file.
- [X] T011 [P] [US1] Add core edge-case tests to `backend/tests/test_core_edge_cases.py`: `create_access_token` alias/subject-mapping/data/role branches, missing subject/role errors, invalid-role and missing-user 401 paths, wildcard CORS rejection, `UserNotFoundError` handler, unhandled-exception handler, invalid registration email, explicit-null patch rejection, SQLite FK listener, `get_db` close, SLA weekend-boundary loop exit, and `seed.main()` output with a monkeypatched seeder. Implements `data-model.md: Isolated Backend Test Database.Location`, `data-model.md: Isolated Backend Test Database.Schema`, `data-model.md: Isolated Backend Test Database.Foreign keys`, `data-model.md: Isolated Backend Test Database.Lifetime`, `data-model.md: Isolated Backend Test Database.Shared state`, and `data-model.md: Isolated Backend Test Database.Seed data`.
- [X] T012 [US1] Add core-route integration tests to `backend/tests/test_core_edge_cases.py`: duplicate-email pre-check and `IntegrityError` race on register and agent user creation, unexpected-exception middleware returning a generic Problem Details 500, and AI fields defaulting `triage_source` to `ai` when the source is omitted. Depends on T011 because both edit the same file.
- [X] T013 [US1] Run the full backend suite with coverage from `backend/`, close any remaining named gaps from `research.md` R-002, and verify the total is at least 80% with branch data. Run the suite three consecutive times and confirm identical pass/fail and coverage totals. Implements `data-model.md: Coverage Report.Metrics` and `data-model.md: Coverage Report.Determinism`; validates `data-model.md: Coverage Report.Floor` and `data-model.md: Coverage Report.Scope`.

**Checkpoint**: US1 is independently complete: coverage is enforced, named gaps are exercised with
deterministic fakes, and repeated runs match.

---

## Phase 4: User Story 2 — Prove the full ticket lifecycle in Edge (Priority: P2)

**Goal**: Prove employee create → agent `in_progress` → agent `closed`, with reload and list/detail
persistence, on three consecutive Microsoft Edge runs without cleanup.

**Independent Test**: `npx playwright test tests/e2e/ticket-lifecycle.spec.ts --repeat-each=3` from
`frontend/`, followed by three separate invocations. All runs pass and each creates its own uniquely
named ticket.

### Implementation for User Story 2

- [X] T014 [P] [US2] Implement `frontend/tests/e2e/ticket-lifecycle.spec.ts` using `frontend/tests/e2e/support.ts`: sign in as the seeded employee, create a uniquely titled ticket, assert `Open` in detail, sign out, sign in as the seeded agent, search and select the ticket, set `In Progress`, reload and assert persistence, set `Closed`, reload, and verify `Closed` in detail and search/list contexts. Implements `data-model.md: Playwright Run Artifact.Browser`, `data-model.md: Playwright Run Artifact.Data store`, `data-model.md: Playwright Run Artifact.Run marker`, `data-model.md: Playwright Run Artifact.Isolation`, and the rules in `data-model.md: Ticket lifecycle state model`.
- [X] T015 [US2] Run `npx playwright test tests/e2e/ticket-lifecycle.spec.ts --repeat-each=3` and three separate invocations from `frontend/`; fix flakiness without weakening assertions, confirm no manual cleanup is needed, and verify the run appears in `frontend/playwright-report/index.html` with its status. Validates `data-model.md: Playwright Run Artifact.Result fields`.

**Checkpoint**: US2 passes alone and with the existing suite, three runs in a row.

---

## Phase 5: User Story 3 — Prove the AI triage suggestion and apply flow without a live provider (Priority: P2)

**Goal**: Mock `POST /ai/triage` at the browser boundary, prove suggestion display/apply/persistence,
and prove a mocked failure still allows manual ticket creation.

**Independent Test**: `npx playwright test tests/e2e/ai-triage.spec.ts` from `frontend/` with no AI
key. The route mock handles the suggestion, the ticket retains the applied values, and the failure
test shows a readable error while manual creation succeeds.

### Implementation for User Story 3

- [X] T016 [P] [US3] Implement the success scenario in `frontend/tests/e2e/ai-triage.spec.ts`: install a page-scoped `page.route('**/ai/triage', ...)` mock before opening the new-ticket dialog, assert exactly one `POST`, fulfill `{category:'access', priority:'high', suggested_reply:'…', source:'ai'}`, assert the displayed suggestion, click `Apply suggestion`, verify the Category/Priority/Suggested reply fields, create the ticket, and verify the persisted values. Follows `contracts/test-and-e2e.md` §3 and `data-model.md: Playwright Run Artifact.Isolation`.
- [X] T017 [US3] Add the mocked-failure scenario to `frontend/tests/e2e/ai-triage.spec.ts`: fulfill a `502` `application/problem+json` response, assert a readable error and no stuck loading state, then create the ticket manually and verify it succeeds. Depends on T016 because both edit the same file.
- [X] T018 [US3] Run `npx playwright test tests/e2e/ai-triage.spec.ts` and the full `npm run test:e2e` suite from `frontend/`; confirm the mock call count, page-scoped isolation, zero real provider calls, and inclusion of triage plus existing scenarios in `frontend/playwright-report/index.html`. Validates `data-model.md: Playwright Run Artifact.Result fields`.

**Checkpoint**: US3 passes with no AI credentials and does not alter other scenarios.

---

## Phase 6: User Story 4 — Refactor the triage service without changing observable behavior (Priority: P3)

**Goal**: Turn `suggest_triage()` into a short orchestrator with single-responsibility helpers while
keeping the public function, schemas, retry/fallback behavior, and `tests/test_ai.py` unchanged.

**Independent Test**: Run the frozen `backend/tests/test_ai.py` unchanged against the refactored
module, then compare success, malformed, retry, timeout, missing-client, and fallback cases against
`contracts/behavior-freeze.md`.

### Implementation for User Story 4

- [X] T019 [US4] Refactor `backend/app/ai/triage.py` into `_build_user_content`, `_build_messages`, `_request_completion`, `_parse_suggestion`, `_is_retryable`, and `_run_attempt`, leaving `suggest_triage()` as a short orchestrator. Preserve every item in `contracts/behavior-freeze.md` and the helper responsibilities in `data-model.md: Refactor Helper model`. Depends on T013 (the US1 regression net must exist first).
- [X] T020 [US4] Run `uv run python -m pytest -q tests/test_ai.py tests/test_ai_edge_cases.py` from `backend/`, confirm `git diff --exit-code -- tests/test_ai.py` is clean, and verify the provider call matrix for success, retry-success, retry-failure, deadline-exhausted, non-object JSON, timeout, and missing-client cases against `contracts/behavior-freeze.md`.
- [X] T021 [US4] Run the full backend suite and `uv run python -m ruff check .` from `backend/`, then confirm `git diff` shows no changes to `backend/SPEC.md`, `backend/openapi.json`, `backend/prompts/`, `backend/alembic/`, `backend/app/schemas.py`, `backend/app/main.py`, or frontend files.

**Checkpoint**: US4 is behavior-preserving: frozen tests pass unchanged, the full suite is green,
and no contract/schema/prompt/migration change exists.

---

## Phase 7: User Story 5 — Leave a reusable QA-to-dev handoff record (Priority: P3)

**Goal**: Produce `docs/qa-handoff.md` with the agreed defect format, exactly five charters, exactly
three QA Playwright scenarios, an evidence-backed defect log, and a five-line reflection.

**Independent Test**: Inspect `docs/qa-handoff.md` and confirm every required section, count, and
privacy rule from `spec.md` US5 and `data-model.md` is satisfied, with links to coverage/E2E evidence.

### Implementation for User Story 5

- [X] T022 [US5] Create `docs/qa-handoff.md` with purpose/scope/environment, report links, and the defect-report format plus one completed example. Implements `data-model.md: Defect Record.id`, `data-model.md: Defect Record.title`, `data-model.md: Defect Record.environment`, `data-model.md: Defect Record.severity`, `data-model.md: Defect Record.priority`, `data-model.md: Defect Record.preconditions`, `data-model.md: Defect Record.steps`, `data-model.md: Defect Record.expected`, `data-model.md: Defect Record.actual`, `data-model.md: Defect Record.evidence`, `data-model.md: Defect Record.reproducibility`, `data-model.md: Defect Record.suspected_area`, `data-model.md: Defect Record.status`, `data-model.md: Defect Record.owner`, and `data-model.md: Defect Record.linked_test_or_charter`.
- [X] T023 [US5] Add exactly five exploratory charters to `docs/qa-handoff.md` (auth/RBAC boundary, lifecycle/status transitions, AI privacy/fallback, cross-role visibility/search/pagination, SLA/error handling), each with all required fields. Implements `data-model.md: Exploratory Charter.id`, `data-model.md: Exploratory Charter.mission`, `data-model.md: Exploratory Charter.target_area`, `data-model.md: Exploratory Charter.risks_or_heuristics`, `data-model.md: Exploratory Charter.timebox`, `data-model.md: Exploratory Charter.environment_and_data`, and `data-model.md: Exploratory Charter.outcome`.
- [X] T024 [US5] Add exactly three QA Playwright scenarios to `docs/qa-handoff.md` (lifecycle, AI triage success/apply, AI triage failure/manual creation), each with all required fields and links to specs or evidence. Implements `data-model.md: QA Playwright Scenario.id`, `data-model.md: QA Playwright Scenario.objective`, `data-model.md: QA Playwright Scenario.preconditions`, `data-model.md: QA Playwright Scenario.steps`, `data-model.md: QA Playwright Scenario.expected_result`, `data-model.md: QA Playwright Scenario.automation_status`, and `data-model.md: QA Playwright Scenario.spec_link_or_evidence`.
- [X] T025 [US5] Execute the five charters against the running app, record each outcome, and populate the defect log in `docs/qa-handoff.md` with every finding's severity, reproduction, root cause, fix/open risk, regression coverage, and verification status. Fix discovered defects in `backend/` or `frontend/` with a regression test, or record the open risk explicitly; if no defects are found, state that with the evidence reviewed. Links each defect using `data-model.md: Defect Record.linked_test_or_charter` and records final `data-model.md: Defect Record.status`.
- [X] T026 [US5] Add exactly five reflection lines to `docs/qa-handoff.md` covering collaboration, biggest risk, follow-up ownership, next-time improvement, and linked evidence. Implements `data-model.md: Five-line Reflection`; perform a privacy scan confirming no passwords, tokens, secrets, or unmasked personal data.

**Checkpoint**: US5 is independently reviewable and every required count/field is present.

---

## Phase 8: Polish & Cross-Cutting Concerns

**Purpose**: Final quality gate, quickstart validation, artifact hygiene, and PR evidence.

- [X] T027 Run the full quality gate: `uv run python -m pytest` and `uv run python -m ruff check .` in `backend/`; `npm run lint` and `npm run build` in `frontend/`; and `npm run test:e2e` in `frontend/`. All must pass with coverage ≥ 80%.
- [X] T028 [P] Execute every scenario in `specs/003-test-pyramid-refactor/quickstart.md` from a clean shell, including the three-run lifecycle proof and the HTML report check at `frontend/playwright-report/index.html`; fix any documented command that does not reproduce.
- [X] T029 [P] Verify artifact and privacy hygiene: `git status --short` shows no `backend/.coverage`, no `frontend/playwright-report/`, no `.env`, and no generated DB files; scan `docs/qa-handoff.md` and the generated reports for secrets, tokens, passwords, and unmasked PII.
- [X] T030 Create the PR description mapping FR-001–FR-040 and SC-001–SC-012 to concrete evidence in `specs/003-test-pyramid-refactor/` and `docs/qa-handoff.md`, including the coverage summary, lifecycle three-run result, triage E2E result, and frozen-test diff.

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies; T001–T003 can run in parallel, and T004 runs after them to confirm the baseline with coverage enabled.
- **Foundational (Phase 2)**: Depends on Setup; T005–T007 can run in parallel. Blocks all stories.
- **US1 (Phase 3, P1)**: Depends on Foundational. T008 and T011 can start in parallel; T009/T010 are sequential within `test_ai_edge_cases.py`; T012 is sequential after T011; T013 closes the phase.
- **US2 (Phase 4, P2)**: Depends on Foundational and the Playwright reporter in T003. Independent of US1/US3/US5.
- **US3 (Phase 5, P2)**: Depends on Foundational and T003. Independent of US1/US2/US5.
- **US4 (Phase 6, P3)**: Depends on Foundational **and US1 completion (T013)** because the regression net must exist before refactoring.
- **US5 (Phase 7, P3)**: Depends on Foundational; the charter execution in T025 also depends on US2/US3 being runnable (T015/T018) so the documented scenarios have evidence.
- **Polish (Phase 8)**: Depends on all desired stories; T028/T029 can run in parallel after T027; T030 last.

### User Story Completion Order

```text
Setup (T001–T004)
  └─> Foundational (T005–T007)
        ├─> US1 (P1)  ──> US4 (P3)
        ├─> US2 (P2)  ──┐
        ├─> US3 (P2)  ──┤
        └─> US5 (P3, T022–T024)
                        └─> US5 T025–T026 (needs US2/US3 evidence)

US1, US2, US3, US4, US5 ──> Polish (T027–T030)
```

US1 is the MVP and the prerequisite for US4. US2, US3, and the document sections of US5 can proceed
in parallel once the foundation is ready; US5's charter execution and defect log (T025) are finalized
after US2/US3 evidence exists.

### Parallel Opportunities

- **Setup**: T001, T002, T003 are parallel (different files); T004 runs after them to verify the
  baseline with coverage enabled.
- **Foundational**: T005 (`backend/tests/helpers.py`), T006 (`frontend/tests/e2e/support.ts`), T007
  (read-only guard) — all parallel.
- **US1**: T008 (`test_ai_edge_cases.py`) and T011 (`test_core_edge_cases.py`) are parallel across
  files; T009/T010 and T012 are sequential because they extend the same files.
- **US2 / US3**: T014 (`ticket-lifecycle.spec.ts`) and T016 (`ai-triage.spec.ts`) are parallel.
- **US5**: T022–T026 edit one document, so they are sequential; T025 can run while US4 is in review.
- **Polish**: T028 and T029 are parallel after T027.

---

## Parallel Example: User Story 1

```powershell
# Two different test files can be authored at the same time:
Task: "Add AI client/PII edge cases in backend/tests/test_ai_edge_cases.py"
Task: "Add auth/config/DB/handler edge cases in backend/tests/test_core_edge_cases.py"
```

## Parallel Example: User Stories 2 and 3

```powershell
# Independent browser journeys, different spec files:
Task: "Implement frontend/tests/e2e/ticket-lifecycle.spec.ts"
Task: "Implement frontend/tests/e2e/ai-triage.spec.ts"
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Complete Phase 1 (coverage/reporting config and baseline).
2. Complete Phase 2 (shared fakes and E2E helpers).
3. Complete Phase 3 (US1): named-gap tests, ≥ 80% enforcement, three-run determinism.
4. **STOP and VALIDATE** US1 independently with `uv run python -m pytest` from `backend/`.
5. This is the MVP because every later story relies on a trustworthy, deterministic regression net.

### Incremental Delivery

1. Setup + Foundational → shared harness ready.
2. US1 → deterministic coverage net and enforced floor (MVP).
3. US2 → lifecycle journey on Edge, three-run proof.
4. US3 → triage journey with a network mock and failure path.
5. US4 → behavior-preserving triage refactor, protected by US1 and the frozen `test_ai.py`.
6. US5 → QA handoff document backed by executed charters and the three browser scenarios.
7. Polish → full gate, quickstart reproduction, artifact/privacy check, PR evidence.

### Parallel Team Strategy

- One developer completes Setup + Foundational.
- After the foundation: developer A takes US1, developer B takes US2, developer C takes US3, and a QA
  practitioner starts the US5 document and charters.
- US4 starts only after US1 lands; US5's defect log is finalized after US2/US3 evidence exists.
- One owner runs the Polish gate to avoid concurrent edits to reports and `docs/qa-handoff.md`.

---

## Notes

- `backend/tests/test_ai.py` is frozen and must never be edited to accommodate the refactor.
- All AI tests use deterministic doubles; no test may require `GROQ_API_KEY`, sleep, or hit the
  network.
- The lifecycle and triage specs must remain page-scoped and independent; no manual DB cleanup.
- Generated coverage files and the HTML report are artifacts, not commits.
- Commit after each logical task group and open the PR only after the Polish gate passes.
