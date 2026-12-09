# Phase 0 Research: Test Pyramid Refactor and QA-to-Dev Handoff

**Feature**: `003-test-pyramid-refactor` | **Date**: 2026-12-09

All Technical Context unknowns are resolved below. No `NEEDS CLARIFICATION` items remain. The
baseline was measured on this revision with:

```powershell
uv run python -m pytest -q --cov=app --cov-report=term-missing --cov-branch
```

Result: **110 passed in 46.46s**, **90% total** (847 statements, 61 missed, 138 branches,
27 partial). The 80% floor is therefore already met; the remaining work is closing the named AI and
core-route gaps and making the floor enforceable.

## R-001 — Coverage tooling and enforcement point

**Decision**: Use the existing `pytest-cov` dev dependency with coverage configured in
`backend/pyproject.toml`:

- `[tool.pytest.ini_options] addopts = "--cov=app --cov-branch --cov-report=term-missing"` so every
  test invocation measures coverage.
- `[tool.coverage.run] source = ["app"]`, `branch = true`.
- `[tool.coverage.report] fail_under = 80`, `show_missing = true`.
- Exclude only the `if __name__ == "__main__":` guard via `exclude_also`.
- Ignore generated `.coverage`, `coverage.xml`, and `htmlcov/` in `backend/.gitignore`.

**Rationale**: A single command (`uv run python -m pytest`) is both the test command and the
coverage gate, so local and CI behavior cannot drift. `pytest-cov>=7.1.0` is already present in
`pyproject.toml`; no production dependency changes. `source = ["app"]` keeps test files, migrations,
prompts, evaluation fixtures, and generated reports out of the denominator, matching the spec
assumption.

**Alternatives considered**:
- Separate `test:cov` script/command only: rejected because a plain `pytest` run could silently skip
  the gate, violating FR-001/FR-010.
- A `.coveragerc` file: rejected as a second configuration source; pyproject keeps one project file.
- `--cov-fail-under 80` in `addopts`: equivalent, but `[tool.coverage.report] fail_under` is the
  canonical single source and also applies to direct `coverage report` runs.

## R-002 — Baseline gap inventory and test placement

**Decision**: Close the following measured gaps with focused tests, placed at the lowest level that
exercises the behavior. New tests go in **new files** so `backend/tests/test_ai.py` remains
byte-for-byte unchanged (FR-029).

| Module | Baseline | Missing lines/branches | Test level and target |
| --- | --- | --- | --- |
| `app/ai/client.py` | 31% | 14–20 | Unit: no key → `None`; whitespace key → `None`; valid key → client with fixed Groq base URL, timeout, `max_retries=0` |
| `app/ai/triage.py` | 79% | 46–51, 65, 67, 85→121, 88, 121→123 | Unit: fenced JSON, prose-wrapped JSON, non-object JSON, exhausted deadline before an attempt, loop exits with no error |
| `app/ai/pii.py` | 85% | 18, 30 | Unit: phone candidate outside 7–15 digits is preserved; empty input returns empty |
| `app/ai/chat.py` | 89% | 55, 63, 69 | Unit/integration: empty `choices` chunk skipped; no-content stream yields fallback; provider error before first token yields fallback |
| `app/auth.py` | 77% | 57, 59, 62, 64, 70–73, 76, 78, 131, 135 | Unit: `create_access_token` alias/subject-mapping/data/role branches, missing subject/role errors; invalid role and missing DB user → 401 |
| `app/database.py` | 65% | 27–29, 38–42 | Unit: SQLite FK listener executes `PRAGMA foreign_keys=ON`; `get_db` yields a session and closes it |
| `app/config.py` | 91% | 35 | Unit: wildcard CORS origin raises `ValidationError` |
| `app/exceptions.py` | 92% | 28–29, 101, 199–200 | Unit: `UserNotFoundError` constructor; user-not-found handler body; unhandled handler logs and returns generic 500 |
| `app/main.py` | 94% | 104–105, 208, 219–221, 293–295, 359 | Integration: middleware converts an unexpected exception; duplicate-email pre-check and `IntegrityError` race on register and agent user creation; AI fields default `triage_source` to `ai` |
| `app/schemas.py` | 98% | 133, 194 | Unit: invalid registration email; explicit `null` in `TicketPatch` |
| `app/sla.py` | 97% | 81 | Unit: business-hours total lands exactly on a weekend boundary, exiting the loop |
| `app/seed.py` | 96% | 266–267 | Unit: `main()` prints counts with a monkeypatched `seed()`; the `__main__` guard is excluded |

**Rationale**: Unit tests keep the pyramid balanced and fast; only the middleware/DB error paths use
`TestClient`. A few lines are defensive (unhandled exception middleware, duplicate-email race); they
are exercised with test-only triggers rather than left uncovered. The `__main__` guard is excluded
because it is not application logic and cannot be executed without re-running the seeder.

**Alternatives considered**:
- Extending `test_api.py`/`test_ai.py`: rejected for `test_ai.py` by the spec, and rejected for
  `test_api.py` to keep the new edge-case suite independently reviewable.
- Chasing 100%: rejected; the spec sets an 80% floor and asks for the identified gaps, not
  unreachable-line theater.

## R-003 — Deterministic AI provider doubles

**Decision**: Reuse the existing `FakeAIClient`/`FakeCompletions` pattern in a dedicated
`backend/tests/helpers.py` module imported by the new edge-case test files. Every AI test
monkeypatches `app.ai.client.get_ai_client` (or the module-level alias) to return a fake; no test
constructs a real `AsyncOpenAI` with a live key, and no test performs network I/O. Fakes record each
`create()` call so tests can assert message content, call count, and call order. `test_ai.py` remains
untouched.

**Rationale**: The existing suite already proves this pattern catches PII leakage and retry
behavior. A shared helper module keeps the two new test files consistent without importing from a
test module that mutates environment state, and it keeps the frozen file byte-for-byte unchanged
(FR-005, FR-029).

**Alternatives considered**:
- Importing directly from `test_ai.py`: possible, but it couples new tests to a frozen module and
  its module-level setup; a small helper module is cleaner.
- `respx`/`httpx` transport mocks: rejected as an extra dependency and a lower-fidelity substitute
  for the typed client fake.
- VCR/cassettes: rejected because recordings can contain PII and are not fully deterministic.
- Duplicating fakes in every new file: rejected once the second module needed the same shapes.

## R-004 — Testing deadline/retry without real waiting

**Decision**: Control time rather than sleep. For deadline exhaustion, monkeypatch
`app.ai.triage.time.monotonic` to return values that make `remaining <= 0`, or patch
`app.ai.triage.settings.ai_timeout_seconds` to a tiny positive value in combination with a fake clock.
For transient failures, raise provider error types (or `RuntimeError`, already retryable in the
current code) from the fake. Never call `asyncio.sleep` or wait on a real timeout.

**Rationale**: The retry contract is about control flow, not wall-clock duration. A fake clock makes
the "deadline already exhausted" branch (`triage.py` 88) and the "loop exits with no error"
branch (121→123) deterministic and fast (SC-004).

**Alternatives considered**:
- Real short timeouts: rejected as flaky on loaded CI machines.
- `freezegun`: unnecessary dependency; a one-line `monotonic` monkeypatch suffices.

## R-005 — Triage refactor decomposition

**Decision**: Refactor `suggest_triage()` into a short orchestrator plus these helpers:

| Helper | Responsibility |
| --- | --- |
| `_build_user_content(payload)` | Mask title/description and format `Title: ...\nDescription: ...` |
| `_build_messages(system_prompt, user_content)` | Build the exact system/user message list |
| `_request_completion(client, messages, timeout)` | One `asyncio.wait_for(...)` call and content extraction |
| `_parse_suggestion(content)` | Strip fences, extract/validate JSON, map to `TriageResponse` |
| `_is_retryable(exc)` | Classify validation/transient/runtime errors that permit the single retry |
| `_run_attempt(...)` | Perform one attempt and report success/retryable/fatal |
| `suggest_triage(payload)` | Client guard, prompt/message prep, deadline, at most two attempts, fallback, log |

Freeze these observable invariants:

1. `suggest_triage(payload: TriageRequest) -> TriageResponse` keeps its name, signature, and return.
2. Outbound content is masked; prompt version `triage_v1`, message order, `json_object` format,
   `temperature=0`, and `settings.groq_model` are unchanged.
3. The overall deadline remains `settings.ai_timeout_seconds`; at most two attempts; retry only
   after a retryable first-attempt failure with positive remaining budget.
4. Provider call count/order is 1 on success, 2 on retry-success, 2 on retry-failure.
5. Fallback values/source (`general`, `medium`, `FALLBACK_REPLY`, `manual triage`) and the
   log-only-exception-class intent are unchanged.
6. No schema, prompt, route, database, migration, or frontend change.

**Rationale**: The baseline has 70 statements and 6 partial branches in `triage.py`, with the
provider/parse/retry logic interleaved. Extracting single-responsibility helpers makes each branch
directly testable and lowers cyclomatic complexity while preserving behavior (FR-024–FR-030).

**Alternatives considered**:
- Splitting into multiple modules: rejected as unnecessary churn and a larger review surface.
- Changing the retry API or returning a richer outcome object: rejected because it would change the
  public behavior and likely require editing `test_ai.py`.
- Rewriting tests to match a new structure: explicitly prohibited.

## R-006 — E2E lifecycle data isolation and three-run stability

**Decision**: `ticket-lifecycle.spec.ts`:

1. Signs in as the seeded employee, creates a ticket with a unique title derived from
   `Date.now()` (plus a short random suffix), and asserts the detail shows `Open`.
2. Signs out, signs in as the seeded agent, uses the `Search` field to find the unique title
   (avoiding pagination and total-count assumptions), and selects the ticket.
3. Changes `Ticket status` to `In Progress`, asserts the status badge, reloads, and asserts it again.
4. Changes `Ticket status` to `Closed`, asserts detail, reloads, asserts again, then verifies the
   list/search context shows `Closed`.
5. Never deletes seeded data and never requires database cleanup.

Run it three ways: `--repeat-each=3` in one invocation and three separate invocations in
`quickstart.md`. Both must pass (SC-005).

**Rationale**: Unique titles + search remove dependence on prior-run rows, list ordering, pagination,
and global totals. Reload checks prove persistence. Role switching exercises the real RBAC path
(employee creates, agent transitions). This is the highest-value journey and is not duplicated at
unit level.

**Alternatives considered**:
- Cleaning `e2e_tickets.db` between runs: rejected because it would delete shared seeded data and
  make parallel/reused-server runs unsafe.
- Asserting against total ticket counts: rejected because repeated runs increase the total.
- Direct API setup for tickets: rejected because the journey must prove the UI create flow.

## R-007 — Network-level triage mock

**Decision**: In `ai-triage.spec.ts`, call
`page.route('**/ai/triage', handler)` before opening the new-ticket dialog. The handler asserts
`request.method() === 'POST'`, reads the JSON payload, fulfills
`{category:'access', priority:'high', suggested_reply:'...', source:'ai'}` with
`contentType: 'application/json'`, and increments a counter. Apply the suggestion, assert the form
values, create the ticket, and assert the created detail. A second test fulfills a
`application/problem+json` failure (`502`) and asserts the error alert plus successful manual
creation. Routes are page-scoped by Playwright, so they cannot leak into other specs.

**Rationale**: Mocking at the browser network boundary validates the real UI/backend integration
while eliminating provider flakiness and credentials (FR-018–FR-023). Because the Playwright backend
does not set `GROQ_API_KEY`, even a missed route cannot reach a real provider—it returns the manual
fallback, so the test fails visibly rather than silently calling out.

**Alternatives considered**:
- Mocking the backend `get_ai_client`: rejected because the goal is a browser-level E2E and the
  existing backend tests already cover the service.
- Hitting a real provider: prohibited (nondeterministic, credentialed, costly).
- `page.route` on `**/ai/**`: rejected as too broad; it could mask unrelated AI calls.

## R-008 — Playwright HTML reporting and three-run execution

**Decision**: Configure
`reporter: [['list'], ['html', { outputFolder: 'playwright-report', open: 'never' }]]`. Keep the
existing `msedge` project, `workers: 1`, and `webServer` setup. The report is generated per run and
overwritten; `frontend/playwright-report/` is already gitignored. For three-run evidence, use
`npx playwright test tests/e2e/ticket-lifecycle.spec.ts --repeat-each=3` and also document three
separate `npm run test:e2e -- --grep "ticket lifecycle"` invocations.

**Rationale**: The `list` reporter keeps CI logs readable; the HTML report satisfies FR-011/FR-017
and SC-007. `open: 'never'` prevents a blocking browser window on Windows. Reusing the existing
webServer keeps a single source of environment truth.

**Alternatives considered**:
- HTML-only reporter: rejected because it hides results in CI logs.
- `blob`/JSON reporter: rejected as more setup than needed; HTML is the requested artifact.
- Parallel workers: rejected; the lifecycle mutates shared server state and existing config already
  uses one worker.

## R-009 — QA handoff artifact structure

**Decision**: `docs/qa-handoff.md` contains, in order:

1. Purpose, scope, environment, seeded accounts (credentials referenced, never new secrets), and
   links to the coverage/Playwright reports.
2. Defect-report format with required fields (id, title, environment/build, severity, priority,
   preconditions, steps, expected, actual, evidence, reproducibility, suspected area, status,
   owner, linked test/charter) plus one filled example.
3. Exactly five exploratory charters, each with id, mission, target area, risks/heuristics, timebox,
   environment/data, and outcome/follow-up.
4. Exactly three QA Playwright scenarios with id, objective, preconditions, steps, expected result,
   automation status, and a link to the spec (the two new specs plus the existing auth-scope or
   SLA scenario).
5. Defect log with severity, reproduction, root cause, fix/open risk, regression coverage, and
   verification status; if none, an explicit no-defect statement and the evidence reviewed.
6. Exactly five reflection lines covering collaboration, risks, ownership, and next steps.
7. Privacy check: no passwords, tokens, secrets, or unmasked personal data.

**Rationale**: The structure maps one-to-one to FR-031–FR-037 and SC-010/SC-012, so the checklist
can be verified by inspection. It is documentation only and does not expand automation scope.

**Alternatives considered**:
- Per-charter files: rejected as harder to review; one document matches the request.
- Inventing defects: rejected; the log must reflect actual exploratory evidence.

## R-010 — Test pyramid balance and non-regression

**Decision**: Keep existing suites and add coverage at the lowest effective level. Do not duplicate
AI fallback, parsing, or auth logic in Playwright. The E2E suite covers only the two requested
journeys; existing auth/SLA specs remain untouched. All pre-existing tests, lint, build, and E2E
scenarios remain merge gates (FR-038).

**Rationale**: The pyramid stays fast and diagnosable: unit tests localize branch failures,
integration tests prove HTTP/RBAC, and E2E proves user journeys. Duplicating logic at the top would
slow feedback and increase flakiness without adding coverage.

**Alternatives considered**:
- Moving coverage checks into E2E: rejected; coverage is measured on backend code, not the browser.
- Adding many E2E edge cases: rejected; those branches belong in unit/integration tests.

## R-011 — Command surface and artifacts

**Decision**: Use the existing commands and document them in `quickstart.md`:

- Backend: `cd backend; uv sync; uv run python -m pytest -q` (coverage included).
- Determinism: run the backend command three times and compare outcomes.
- Frontend: `cd frontend; npm install; npm run lint; npm run build`.
- E2E: `npm run test:e2e`; targeted lifecycle/triage runs with `--grep`/file paths.
- Refactor proof: `git diff --exit-code -- backend/tests/test_ai.py` must be empty.
- Report: open `frontend/playwright-report/index.html`.

**Rationale**: No undocumented setup, no new scripts that diverge from CI, and every success
criterion has a reproducible command (FR-010, SC-011).

**Alternatives considered**:
- Adding Make/npm wrapper scripts for backend coverage: rejected as unnecessary surface area.
- Checking in generated reports: rejected; artifacts are ignored and reproducible.
