# Feature Specification: Test Pyramid Refactor and QA-to-Dev Handoff

**Feature Branch**: `003-test-pyramid-refactor`

**Created**: 2026-12-09

**Status**: Draft

**Input**: User description: "Create a feature specification for 003-test-pyramid-refactor on the Support Ticket App:

Backend Test Coverage (>= 80%): Add pytest-cov and unit/integration tests covering any untested branches in backend/app/ai/ and core routes while keeping all LLM calls 100% mocked and deterministic.

Playwright E2E Flows (Microsoft Edge channel): Add an E2E spec for the full create -> update -> close ticket lifecycle (employee creates, agent updates to in_progress and closed, verified across 3 consecutive runs) and an E2E spec for the AI triage suggestion & apply flow (POST /ai/triage mocked via page.route), alongside existing SLA/auth E2E specs, with HTML report generation.

Safe AI-Assisted Refactor (backend/app/ai/triage.py): Refactor suggest_triage() into small, single-responsibility helper functions to reduce cyclomatic complexity and function length while keeping public behavior, schemas, and all existing tests/test_ai.py assertions identical and green without modifying existing tests.

QA-to-Dev Handoff Artifact (docs/qa-handoff.md): Document the agreed defect-report format, 5 exploratory test charters, 3 QA Playwright test scenarios, any defects found and fixed, and a 5-line cross-functional handoff reflection."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Close backend coverage gaps with deterministic tests (Priority: P1)

A maintainer runs the backend test suite with coverage reporting in an environment that has no external AI credentials and no network access to the AI provider. The suite exercises the remaining untested branches in the AI services and core ticket routes, meets the agreed coverage floor, and produces the same result every time.

**Why this priority**: The refactor and the E2E work both depend on a trustworthy regression net. If coverage is incomplete or AI tests depend on a live provider, every later change becomes risky and non-repeatable.

**Independent Test**: Run the backend suite with coverage in an offline environment with no AI key configured. Confirm that every test passes, that overall application coverage is at least 80%, that the report is generated, and that no outbound AI request is attempted.

**Acceptance Scenarios**:

1. **Given** an environment with no AI provider credentials and no live provider connection, **When** the backend suite runs, **Then** every test passes and no external AI request is attempted.
2. **Given** the backend suite runs with coverage reporting, **When** the run finishes, **Then** overall application coverage is at least 80% and the report identifies line and branch gaps by module.
3. **Given** the coverage report is compared with the pre-change report, **When** the new tests are reviewed, **Then** every previously uncovered branch in the AI service modules and core route handling is exercised by at least one deterministic test.
4. **Given** the improved suite runs three times in a row, **When** the results are compared, **Then** pass/fail results and coverage outcomes are identical and no test relies on real waiting, randomness, or a shared development database.
5. **Given** coverage falls below the agreed floor, **When** the test command runs, **Then** the command fails with a clear coverage shortfall rather than reporting success.

---

### User Story 2 - Prove the full ticket lifecycle in Edge (Priority: P2)

An employee signs in and creates a ticket. An agent signs in, finds that ticket, moves it to in progress, and then closes it. The ticket's final state is verified in the UI and remains correct after a reload. The flow succeeds on three consecutive runs without manual cleanup between runs.

**Why this priority**: The lifecycle crosses authentication, role-based authorization, ownership scoping, status transitions, list/detail synchronization, and persistence. It is the highest-value end-to-end journey for the product and catches integration regressions that unit tests cannot.

**Independent Test**: Run only the lifecycle scenario with Microsoft Edge on Windows three consecutive times. Every run creates its own unique ticket, performs both status transitions, verifies the final state, and passes without relying on data from an earlier run.

**Acceptance Scenarios**:

1. **Given** a signed-in employee, **When** the employee creates a ticket with a unique title, **Then** the ticket appears with status open and the employee can see it in both the list and the detail view.
2. **Given** a signed-in agent and a ticket created by an employee, **When** the agent changes the status to in progress, **Then** the change is shown in the detail view and remains after a reload.
3. **Given** the ticket is in progress, **When** the agent changes the status to closed, **Then** the ticket shows closed in both detail and list contexts and remains closed after a reload.
4. **Given** the lifecycle scenario is run three consecutive times, **When** all three runs complete, **Then** all three pass without manual database cleanup, shared state, or dependence on the prior run.
5. **Given** the lifecycle scenario runs alongside the existing authentication and SLA scenarios, **When** the E2E suite finishes, **Then** every existing scenario still passes.
6. **Given** any E2E run completes, **When** the results are inspected, **Then** an HTML report is generated containing the lifecycle and existing scenarios with their pass/fail status.

---

### User Story 3 - Prove the AI triage suggestion and apply flow without a live AI provider (Priority: P2)

A user opens the new-ticket form, requests an AI triage suggestion, sees the suggested category, priority, and reply, applies the suggestion, and creates the ticket with the applied values. The AI response is supplied by a deterministic route mock, so the scenario needs no AI key and never calls the real provider.

**Why this priority**: This journey validates the AI-assisted ticket creation experience end to end. Mocking the provider at the network boundary keeps the UI and backend integration realistic while removing the largest source of E2E flakiness.

**Independent Test**: Run the triage scenario alone with no AI credentials. Confirm that the triage request is fulfilled by the route mock, the suggestion is visible, applying it updates the form, and the created ticket retains the applied values.

**Acceptance Scenarios**:

1. **Given** a signed-in user on the new-ticket form, **When** the user requests a triage suggestion, **Then** the request to the triage endpoint is fulfilled by a deterministic mock and no real provider call occurs.
2. **Given** the mocked suggestion returns a category, priority, and reply, **When** the suggestion is displayed, **Then** the user can see all three values before applying them.
3. **Given** the user applies the suggestion, **When** the form updates, **Then** the category, priority, and suggested reply fields show the applied values and can still be reviewed before submission.
4. **Given** the user submits the ticket, **When** the ticket is created, **Then** the saved ticket contains the applied category, priority, and reply.
5. **Given** the triage route mock returns a failure response, **When** the user attempts to get a suggestion, **Then** the user sees a readable error and can still create the ticket manually.
6. **Given** the triage scenario runs alongside the lifecycle, authentication, and SLA scenarios, **When** the E2E suite finishes, **Then** the mock is scoped to the triage scenario, does not affect other scenarios, and the HTML report includes all results.

---

### User Story 4 - Refactor the triage service without changing observable behavior (Priority: P3)

A maintainer refactors the triage service so the main suggestion function becomes a short orchestration entry point and the parsing, provider-call, retry, and fallback responsibilities move into small helpers. The public function, response schema, fallback values, masking, retry rules, and existing tests stay exactly the same.

**Why this priority**: The triage service is the most complex AI code path and the main source of uncovered branches. Making it easier to read and test reduces future defect risk, but it is only safe after the regression net from Story 1 exists.

**Independent Test**: Run the existing AI test file unchanged against the refactored service. Confirm all tests pass, then exercise success, malformed output, retry, timeout, provider-missing, and fallback cases and compare the observable results with the pre-refactor behavior.

**Acceptance Scenarios**:

1. **Given** the refactored service, **When** the public suggestion function is called, **Then** its name, signature, return type, and response values are unchanged.
2. **Given** successful AI output, **When** a suggestion is produced, **Then** category, priority, reply, source, and outbound masked content match the pre-refactor behavior and the provider is called the same number of times.
3. **Given** malformed output, a transient provider error, a timeout, or a missing provider client, **When** a suggestion is requested, **Then** the retry and fallback behavior, fallback text, response source, and logging intent are unchanged.
4. **Given** the existing AI tests, **When** the refactor is complete, **Then** the test file is byte-for-byte unchanged and every assertion still passes.
5. **Given** the refactored code, **When** function length and branching are reviewed, **Then** the public suggestion function is a short orchestration function and each extracted helper has one clear responsibility.
6. **Given** the refactor is complete, **When** the full backend suite and lint checks run, **Then** they pass with no API contract, schema, prompt, database, or migration changes.

---

### User Story 5 - Leave a reusable QA-to-dev handoff record (Priority: P3)

A QA practitioner and a developer agree on how defects will be reported, run structured exploratory testing, document the Playwright scenarios that cover the highest-risk journeys, record the defects found and fixed, and close with a short reflection on what made the cross-functional handoff work.

**Why this priority**: The automated tests protect the code, but the team also needs a shared record of how risks were explored, what was found, and how QA and development will collaborate next time. Without it, the testing work is difficult to audit or repeat.

**Independent Test**: Review the handoff document against the required contents: defect-report format, five exploratory charters, three QA Playwright scenarios, a defect log with outcomes, and a five-line reflection.

**Acceptance Scenarios**:

1. **Given** the handoff document, **When** a team member looks for the defect-report format, **Then** the document defines the required fields, severity guidance, evidence expectations, and a filled example.
2. **Given** the handoff document, **When** the exploratory work is reviewed, **Then** exactly five charters are present, each with a mission, target area, risks or heuristics, timebox, environment, and outcome.
3. **Given** the handoff document, **When** the QA automation scenarios are reviewed, **Then** exactly three Playwright scenarios are documented with objective, preconditions, steps, expected results, and a link to the automated spec or captured evidence.
4. **Given** defects were discovered, **When** the defect log is reviewed, **Then** each defect records severity, reproduction, root cause, fix, regression coverage, and verification status; if no defects were found, the document states that explicitly with the evidence reviewed.
5. **Given** the handoff document, **When** the reflection is reviewed, **Then** it contains exactly five lines covering collaboration, risks, ownership, and next steps.
6. **Given** the handoff document is shared, **When** it is inspected for sensitive data, **Then** it contains no secrets, credentials, or unmasked personal data.

---

### Edge Cases

- The AI provider key is absent, empty, or only whitespace; the suite must still pass and exercise the no-provider fallback path without attempting a network call.
- The mocked provider returns empty content, invalid JSON, JSON wrapped in prose or code fences, a non-object JSON value, unsupported enum values, a blank reply, or unexpected extra fields; each case must have a deterministic expected outcome.
- The provider fails on the first attempt and succeeds on the second; both attempts fail; the retry budget is exhausted before a second attempt; or a non-transient unexpected error occurs; no test may wait on a real timeout.
- Streaming chat returns no content, returns chunks with no choices or no delta content, or fails after partial output; the user must see a readable fallback or interruption notice.
- PII masking receives empty input, PII-only input, date-like strings, or mixed content; emails and phone numbers are masked without corrupting ordinary text or dates.
- Coverage reporting must not count generated reports, test files, migrations, or evaluation fixtures toward the application coverage floor, and the floor must fail the run when missed.
- Repeated E2E runs create additional tickets; the lifecycle scenario must use unique titles and remain correct when the ticket list spans multiple pages.
- The E2E environment may reuse an existing backend or frontend server; tests must not depend on a clean database and must not delete shared seeded data.
- The triage route mock must intercept only the intended method and path, must not leak into other scenarios, and must remain active long enough for the suggestion and ticket creation.
- The mocked triage failure path must not block manual ticket creation or leave the form in a permanently loading state.
- The refactor must preserve behavior when the provider client is missing, when the first attempt succeeds, when the first attempt fails and the retry succeeds, and when both attempts fail.
- Existing AI tests must not be edited to accommodate the refactor; if a test would need to change, the refactor is not behavior-preserving.
- A discovered defect may be fixed or left open; either way it must be recorded with its status and risk rather than omitted.
- The five-line reflection must remain exactly five lines even after formatting changes, and it must not include passwords, tokens, personal data, or internal secrets.

## Requirements *(mandatory)*

### Functional Requirements

**Backend coverage and deterministic AI testing**

- **FR-001**: The backend test workflow MUST include coverage measurement and MUST enforce a minimum overall application coverage of 80%, failing the run when the threshold is not met.
- **FR-002**: Coverage reporting MUST include branch information for the AI modules and the core route-handling paths so that untested decision branches can be identified.
- **FR-003**: The backend suite MUST add unit or integration tests for the uncovered branches in the AI modules, including provider-client configuration, prompt loading, PII masking guards, triage parsing and retry boundaries, and streaming chat empty/failure paths.
- **FR-004**: The backend suite MUST add unit or integration tests for uncovered branches in core routes, including authentication, ticket creation, listing, detail, update, deletion, comments, SLA summary, health, and error-handling paths.
- **FR-005**: One hundred percent of AI provider interactions in automated tests MUST use deterministic test doubles; no test may call a real provider, require a real API key, wait on a real network timeout, or depend on provider availability.
- **FR-006**: Tests that exercise AI request construction MUST assert that outbound content is masked, that the expected prompt and payload are used, and that fallback responses contain the required values.
- **FR-007**: Backend tests MUST use an isolated temporary database and MUST NOT read, write, or migrate the local development database.
- **FR-008**: The backend suite MUST produce identical pass/fail and coverage outcomes across three consecutive runs on the same revision.
- **FR-009**: New branch-level logic MUST be covered primarily by focused unit tests, route behavior by integration tests, and user journeys by E2E tests, preserving the intended test-pyramid balance rather than duplicating coverage at higher levels.
- **FR-010**: The coverage command and the full backend test command MUST remain runnable from the backend package with no undocumented manual setup beyond the existing test environment.

**End-to-end ticket lifecycle on Microsoft Edge**

- **FR-011**: The Playwright configuration MUST continue to run against the Microsoft Edge channel on Windows and MUST generate an HTML report for every E2E run.
- **FR-012**: A new E2E scenario MUST cover the complete create, update, and close lifecycle: an employee creates a ticket, an agent moves it to in progress, and the same agent moves it to closed.
- **FR-013**: The lifecycle scenario MUST verify the ticket state after each transition in the detail view and at least once after a reload, and MUST verify the final state in the list context.
- **FR-014**: The lifecycle scenario MUST use the existing seeded employee and agent accounts, MUST assign each run a unique ticket title, and MUST NOT require manual cleanup between runs.
- **FR-015**: The lifecycle scenario MUST pass on three consecutive runs, both in isolation and when run with the existing authentication and SLA scenarios.
- **FR-016**: The existing authentication and SLA E2E scenarios MUST remain unchanged in intent and MUST continue to pass alongside the new scenarios.
- **FR-017**: The E2E suite MUST write its generated HTML report to an ignored, reproducible output location and MUST include every executed scenario with pass/fail status.

**AI triage E2E with a mocked provider route**

- **FR-018**: A new E2E scenario MUST intercept the triage request at the network boundary with a deterministic mock and MUST NOT call the real AI provider.
- **FR-019**: The AI triage scenario MUST complete the user journey: open the new-ticket form, request a suggestion, observe the suggested category, priority, and reply, apply the suggestion, review the updated form, and create the ticket.
- **FR-020**: The AI triage scenario MUST verify that the created ticket contains the applied category, priority, and reply, and MUST verify the AI source or audit information where the UI or API exposes it.
- **FR-021**: The AI triage scenario MUST verify that a mocked failure produces a readable error while leaving manual ticket creation available.
- **FR-022**: The route mock MUST be scoped so it does not alter authentication, SLA, lifecycle, or other E2E scenarios.
- **FR-023**: The AI triage and lifecycle scenarios MUST appear in the same HTML report as the existing E2E scenarios.

**Safe refactor of the triage service**

- **FR-024**: The public triage suggestion function MUST retain its name, signature, return type, and externally observable behavior after refactoring.
- **FR-025**: The refactor MUST preserve PII masking, prompt version selection, request construction, timeout budget, one-retry rule, fallback values, response source, audit-related values, and logging intent.
- **FR-026**: The refactor MUST preserve the number and order of provider calls for success, retry-success, and retry-failure cases.
- **FR-027**: The main suggestion function MUST become a short orchestration entry point, and parsing, provider invocation, retry handling, and fallback behavior MUST be extracted into helpers with one responsibility each.
- **FR-028**: The refactor MUST measurably reduce the length and branching of the main suggestion function while keeping every helper small and focused.
- **FR-029**: The existing backend AI test file MUST remain byte-for-byte unchanged and MUST pass in full; tests MUST NOT be weakened, skipped, or rewritten to accommodate the refactor.
- **FR-030**: The refactor MUST NOT change API contracts, schemas, prompts, database models, migrations, or user-facing behavior.

**QA-to-dev handoff artifact**

- **FR-031**: The repository MUST include `docs/qa-handoff.md` containing the agreed defect-report format, five exploratory test charters, three QA Playwright test scenarios, a defect log, and a five-line cross-functional handoff reflection.
- **FR-032**: The defect-report format MUST define required fields for identity, title, environment, severity, priority, preconditions, reproduction steps, expected result, actual result, evidence, reproducibility, suspected area, status, owner, and linked test or charter, and MUST include one completed example.
- **FR-033**: Each exploratory charter MUST include a charter identifier, mission, target area, risks or heuristics, timebox, environment and data, and a recorded outcome or follow-up.
- **FR-034**: Each QA Playwright scenario MUST include a scenario identifier, objective, preconditions, steps, expected result, automation status, and a link to the spec file or captured evidence.
- **FR-035**: The defect log MUST record every defect found during the work with severity, reproduction, root cause, fix or open risk, regression coverage, and verification status; when no defects are found, the document MUST say so explicitly.
- **FR-036**: The handoff reflection MUST be exactly five lines and MUST cover what worked in the cross-functional handoff, what was risky, who owns follow-up, and what to improve next time.
- **FR-037**: The handoff document MUST contain no secrets, credentials, tokens, or unmasked personal data, and MUST reference the relevant coverage and E2E reports.

**Non-regression and delivery quality**

- **FR-038**: All pre-existing backend tests, frontend lint and build checks, and pre-existing E2E scenarios MUST pass without weakened assertions or undocumented skips.
- **FR-039**: Any defect fixed as part of this feature MUST include a regression test or an explicit verification step in the handoff record.
- **FR-040**: Any change to API contracts, schemas, or data models discovered during the work MUST be reflected in the relevant specification artifacts before implementation.

### Key Entities

- **Coverage Report**: The measured line and branch coverage for application modules, with per-module gaps, the enforced threshold, and the pass/fail outcome.
- **Deterministic AI Test Double**: A controllable stand-in for the provider client that returns configured success, malformed, timeout, or streaming responses, records outbound calls, and never performs network I/O.
- **Ticket Lifecycle Scenario**: An E2E journey that creates a ticket as an employee and transitions it to in progress and closed as an agent, including persistence and reload checks.
- **Mocked Triage Scenario**: An E2E journey that supplies a deterministic triage response at the network boundary, applies the suggestion, and verifies the created ticket.
- **Refactor Helper**: A small, single-responsibility function extracted from the triage service that preserves one part of the original behavior.
- **QA Handoff Document**: The Markdown record containing the defect-report format, exploratory charters, QA Playwright scenarios, defect log, and reflection.
- **Defect Record**: A documented issue with severity, reproduction, expected versus actual behavior, evidence, root cause, fix, regression coverage, and status.
- **Exploratory Charter**: A timeboxed testing mission with a target area, risks, heuristics, environment, and outcome.
- **QA Playwright Scenario**: A documented browser scenario with objective, preconditions, steps, expected result, and automation reference.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Overall backend application coverage is at least 80%, and the backend test command fails when the threshold is missed.
- **SC-002**: One hundred percent of AI provider interactions in the automated suite are served by deterministic test doubles, with zero real provider calls and zero dependency on an AI API key.
- **SC-003**: Every AI and core-route branch identified as uncovered in the baseline coverage report is exercised by at least one test in the post-change report.
- **SC-004**: Three consecutive backend runs on the same revision produce identical pass/fail results and coverage outcomes.
- **SC-005**: The ticket lifecycle E2E scenario passes three out of three consecutive runs on Microsoft Edge and remains independent of prior-run data.
- **SC-006**: The AI triage E2E scenario passes with a network-level mock, zero real provider calls, and all existing authentication and SLA E2E scenarios still passing.
- **SC-007**: Every E2E run generates an HTML report that includes the lifecycle, triage, authentication, and SLA scenarios with their outcomes.
- **SC-008**: The existing backend AI test file is unchanged and all of its tests pass against the refactored triage service.
- **SC-009**: The refactored main suggestion function is a short orchestration function, delegates its work to at least three single-responsibility helpers, and demonstrably reduces the baseline function length and branching.
- **SC-010**: The handoff document contains exactly five exploratory charters, exactly three QA Playwright scenarios, a complete defect log with all found defects or an explicit no-defect statement, and a reflection of exactly five lines.
- **SC-011**: The full quality gate passes: backend tests and coverage, backend lint, frontend lint and production build, and all E2E scenarios produce zero failures.
- **SC-012**: The handoff document contains zero secrets, credentials, tokens, or unmasked personal data.

## Assumptions

- The coverage floor applies to the backend application code under `backend/app/`; test files, migrations, evaluation fixtures, and generated coverage artifacts are excluded from the measured application total.
- The 80% floor is an aggregate line-coverage floor; branch coverage is reported and used to locate gaps, with additional emphasis on the AI modules and core route handlers named in the request.
- The existing development dependency setup may be extended with the coverage tooling needed to measure and enforce coverage; no production dependency change is expected.
- "Core routes" means the authentication, user, ticket, comment, SLA, AI, health, and error-handling route paths exposed by the backend application.
- The pre-change coverage report is the baseline for identifying untested branches; any branch that is unreachable or intentionally defensive is still tested through a deterministic simulated condition where practical.
- The E2E suite runs on Windows against the Microsoft Edge channel, with the existing backend and frontend startup behavior and seeded employee and agent credentials.
- Three consecutive E2E runs means three runs on the same machine, revision, and environment without code changes between runs; runs may be local or in CI.
- E2E-created data is disposable and identified by unique run markers; tests must tolerate an existing seeded database and a ticket list spanning multiple pages.
- The generated HTML report and coverage artifacts are ignored by version control and are not committed.
- The triage route mock is a browser-level network mock scoped to the triage scenario; it does not replace the backend triage service or alter production behavior.
- "AI-assisted refactor" refers to refactoring the AI triage module; the deliverable does not require the use of an AI coding tool.
- Defects may be zero. If none are found, the handoff document records the exploratory evidence and explicitly states that no defects were found.
- Defect fixes are limited to issues discovered by this work; each fix is minimal, covered by a regression test or explicit verification, and does not silently expand the feature scope.
- No new AI capability, prompt revision, model change, UI redesign, database migration, or API contract change is part of this feature.
- Out of scope: load and performance testing, security penetration testing, manual accessibility certification, and replacing the existing test frameworks or browser channel.
