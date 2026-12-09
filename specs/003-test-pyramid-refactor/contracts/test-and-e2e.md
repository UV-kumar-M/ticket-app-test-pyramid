# Contract: Test Execution and E2E Flows

**Feature**: `003-test-pyramid-refactor` | **Date**: 2026-12-09

This contract defines how coverage is measured and how the two new browser journeys behave. It
describes verification only; it does not add API endpoints or production behavior.

## 1. Backend coverage contract

### Command

```powershell
cd backend
uv run python -m pytest
```

Coverage is part of `addopts`, so the plain test command is the coverage command.

### Scope

| Included | Excluded |
| --- | --- |
| `backend/app/**` | `backend/tests/**`, `backend/alembic/**`, `backend/prompts/**`, `backend/eval/**`, generated `.coverage`/report files |

### Threshold and report

- Branch coverage is enabled.
- `fail_under = 80` on the aggregate total.
- `term-missing` lists per-module missing lines and partial branches.
- A total below 80% makes the command exit non-zero.
- Baseline to beat: 90% total; named gaps in `app/ai/*`, `app/auth.py`, `app/database.py`,
  `app/main.py`, `app/exceptions.py`, `app/schemas.py`, `app/sla.py`, and `app/seed.py` must be
  exercised after the change.

### Determinism

- No real provider call, API key, network timeout, sleep, randomness, or shared development database.
- Three consecutive runs on the same revision produce identical pass/fail and coverage totals.

### Isolation

- Every backend test uses a `tmp_path` SQLite database and overrides `get_db`.
- `backend/tickets.db` is never opened, written, or migrated by tests.
- A test-only `SECRET_KEY` is installed before app imports.

## 2. Ticket lifecycle E2E contract (`ticket-lifecycle.spec.ts`)

### Preconditions

- Playwright project `msedge` (Microsoft Edge channel), `workers: 1`.
- Existing `webServer` setup recreates `backend/e2e_tickets.db`, runs Alembic, seeds, and serves the
  API; Vite serves the frontend.
- Seeded accounts: employee `ada@example.com` / `employee-ada-2026`; agent `grace@example.com` /
  `agent-grace-2026`.

### Scenario

| Step | Actor | Action | Assertion |
| --- | --- | --- | --- |
| 1 | Employee | Sign in | `Support Desk` heading visible |
| 2 | Employee | New Ticket with unique title `E2E lifecycle <timestamp>-<suffix>` | Dialog closes; detail heading shows the title; status `Open` |
| 3 | Employee | Sign out | `Sign in` heading visible |
| 4 | Agent | Sign in, search the unique title, select the result | Detail for that exact ticket is shown |
| 5 | Agent | Set `Ticket status` to `In Progress` | Status badge shows `In Progress` |
| 6 | Agent | Reload | Status remains `In Progress` |
| 7 | Agent | Set `Ticket status` to `Closed` | Status badge shows `Closed` |
| 8 | Agent | Reload, then verify list/search context | Status remains `Closed` in detail and list |
| 9 | Agent | Sign out | Session cleared; no manual data cleanup |

### Isolation rules

- Unique title per run; no dependence on total counts, list order, or previous runs.
- Search is used to locate the ticket, so pagination does not affect the test.
- Seeded rows are never deleted or mutated.
- No database reset between runs beyond the existing webServer startup behavior.

### Three-run proof

```powershell
cd frontend
npx playwright test tests/e2e/ticket-lifecycle.spec.ts --repeat-each=3
```

Also run three separate invocations of the same spec. All three must pass, alone and with the full
suite.

## 3. AI triage E2E contract (`ai-triage.spec.ts`)

### Route mock

Install before opening the dialog:

```ts
await page.route('**/ai/triage', async (route) => {
  if (route.request().method() !== 'POST') return route.fallback()
  calls += 1
  await route.fulfill({
    status: 200,
    contentType: 'application/json',
    body: JSON.stringify({
      category: 'access',
      priority: 'high',
      suggested_reply: 'We can reset your MFA enrollment and confirm when access is restored.',
      source: 'ai',
    }),
  })
})
```

### Success scenario

| Step | Action | Assertion |
| --- | --- | --- |
| 1 | Sign in and open New Ticket | Dialog visible |
| 2 | Fill Title/Description | Values accepted |
| 3 | Click `AI Suggest Triage` | Exactly one POST `/ai/triage`; no real provider call |
| 4 | Observe suggestion | Source `ai`, Category `access`, Priority `high`, reply visible |
| 5 | Click `Apply suggestion` | Category/Priority selects and Suggested reply textarea hold the values |
| 6 | Click `Create ticket` | Dialog closes; detail shows the created ticket |
| 7 | Verify persisted values | Detail shows `access`, `high`, and the reply; AI source/audit where exposed |
| 8 | Cleanup | Sign out; no manual database cleanup |

### Failure scenario

| Step | Mock | Assertion |
| --- | --- | --- |
| 1 | Fulfill `502` `application/problem+json` for `/ai/triage` | Readable error alert in the triage panel |
| 2 | Enter/keep valid Title/Description | Form is not stuck loading |
| 3 | Click `Create ticket` manually | Ticket is created successfully |

### Scope rules

- Route pattern matches only `POST /ai/triage`; other requests fall through.
- Routes are page-scoped and must not alter auth, SLA, lifecycle, or chat behavior.
- The Playwright backend does not set `GROQ_API_KEY`; a missed route produces the manual fallback,
  never a real outbound call.
- Assert the mock call count to prove the UI actually requested a suggestion.

## 4. HTML report contract

`frontend/playwright.config.ts`:

```ts
reporter: [['list'], ['html', { outputFolder: 'playwright-report', open: 'never' }]]
```

- Output: `frontend/playwright-report/index.html`.
- Includes lifecycle, triage, auth-scope, and SLA scenarios with pass/fail status.
- `frontend/playwright-report/` remains gitignored; the report is generated, not committed.
- `npm run test:e2e` runs the full suite on Microsoft Edge.

## 5. Non-regression contract

- `backend/tests/test_ai.py` is byte-for-byte unchanged.
- Existing `test_api.py`, `test_ai.py`, `test_sla.py`, and `test_eval.py` keep their assertions.
- Existing `auth-scope.spec.ts`, `sla-ticket.spec.ts`, and `sla-summary.spec.ts` keep their intent
  and pass unchanged.
- `uv run python -m ruff check .`, `npm run lint`, and `npm run build` pass.
- No API contract, schema, prompt, migration, or UI behavior change is permitted.
