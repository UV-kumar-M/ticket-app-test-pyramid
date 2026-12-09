# Quickstart Validation: Test Pyramid Refactor and QA-to-Dev Handoff

**Feature**: `003-test-pyramid-refactor` | **Date**: 2026-12-09

This guide proves the feature end to end. The frozen triage behavior is in
[contracts/behavior-freeze.md](./contracts/behavior-freeze.md); the coverage and browser flow
contracts are in [contracts/test-and-e2e.md](./contracts/test-and-e2e.md); test-data rules are in
[data-model.md](./data-model.md).

## Prerequisites

- Windows with PowerShell.
- Python 3.14+ and `uv`; Node.js/npm.
- Microsoft Edge installed (Playwright uses `channel: 'msedge'`).
- `backend/.env` with a valid `SECRET_KEY`. `GROQ_API_KEY` may be empty on purpose; the suite must
  pass without it.

```powershell
cd backend
Copy-Item .env.example .env -ErrorAction SilentlyContinue
```

Edit `backend/.env` and set a real `SECRET_KEY`. Leave `GROQ_API_KEY` empty to prove there is no
provider dependency. `frontend/.env` can stay absent or use the example:

```powershell
cd frontend
Copy-Item .env.example .env -ErrorAction SilentlyContinue
```

## 1. Backend coverage and determinism

```powershell
cd backend
uv sync
uv run python -m pytest -q
```

Expected:

- All tests pass (baseline 110, plus the new edge-case tests).
- The terminal report lists per-module missing lines and partial branches.
- Total coverage is at least 80%; the command exits non-zero if it is not.
- No outbound AI request is attempted and no AI key is required.
- The run completes in under roughly 120 seconds.

Run the same command three consecutive times and confirm identical pass/fail counts and coverage
totals.

Targeted checks while reviewing gaps (coverage is skipped with `--no-cov` so a subset run is not
judged against the whole-application floor):

```powershell
uv run python -m pytest -q tests/test_ai_edge_cases.py --no-cov
uv run python -m pytest -q tests/test_core_edge_cases.py --no-cov
uv run python -m pytest -q --cov=app --cov-branch --cov-report=term-missing
```

Expected: previously uncovered AI branches (client factory, fencing, non-object JSON, deadline
exhaustion, chat empty/failure) and core-route branches (auth aliases, duplicate-email paths,
middleware, DB dependency, seed `main`, SLA loop) are exercised.

## 2. Prove the frozen AI test file

```powershell
cd backend
git diff --exit-code -- tests/test_ai.py
```

Expected: exit code `0` and no diff output. Any change to `tests/test_ai.py` fails this check.

## 3. Refactor behavior check

After the `triage.py` refactor is implemented, run:

```powershell
cd backend
uv run python -m pytest -q tests/test_ai.py --no-cov
uv run python -m ruff check .
```

Expected: the frozen AI tests pass unchanged and lint is clean. `--no-cov` is required for this
subset run because the default command enforces the whole-application coverage floor. Manually
review the success, retry-success, retry-failure, missing-client, malformed-output, non-object JSON,
timeout, and deadline-exhausted cases against
[contracts/behavior-freeze.md](./contracts/behavior-freeze.md).

## 4. Frontend static gates

```powershell
cd frontend
npm install
npm run lint
npm run build
```

Expected: both commands exit `0` with no lint errors and a successful TypeScript + Vite build.

## 5. Full E2E suite with HTML report

```powershell
cd frontend
npm run test:e2e
```

Expected:

- Every lifecycle, triage, auth-scope, SLA-ticket, and SLA-summary scenario passes on Microsoft Edge.
- The suite writes `frontend/playwright-report/index.html`.
- The report lists every executed scenario with pass/fail status.
- No real AI provider call occurs.

Open the report:

```powershell
Start-Process playwright-report/index.html
```

Run this from `frontend/` (the report path is relative to that directory). Replace `Start-Process`
with the equivalent command if your browser association differs.

## 6. Lifecycle three-run proof

```powershell
cd frontend
npx playwright test tests/e2e/ticket-lifecycle.spec.ts --repeat-each=3
```

Then run three separate invocations:

```powershell
1..3 | ForEach-Object { npx playwright test tests/e2e/ticket-lifecycle.spec.ts }
```

Expected: all runs pass with no manual cleanup. Each run creates its own uniquely named ticket,
moves it `Open -> In Progress -> Closed` as the agent, and verifies persistence after reload.

## 7. AI triage E2E proof

```powershell
cd frontend
npx playwright test tests/e2e/ai-triage.spec.ts
```

Expected:

- The suggestion test intercepts `POST /ai/triage` at the browser boundary, applies the suggestion,
  and creates a ticket whose category, priority, and reply match the mock.
- The failure test shows a readable error and still allows manual ticket creation.
- The route mock is scoped to the triage spec and does not affect other scenarios.

## 8. QA handoff review

Review `docs/qa-handoff.md` and confirm:

- The defect-report format lists all required fields and includes one filled example.
- Exactly five exploratory charters are present, each with mission, target area, risks/heuristics,
  timebox, environment/data, and outcome.
- Exactly three QA Playwright scenarios are present with objective, preconditions, steps, expected
  result, automation status, and a spec/evidence link.
- The defect log records every finding with severity, reproduction, root cause, fix/open risk,
  regression coverage, and verification status, or explicitly states that no defects were found.
- The reflection is exactly five lines.
- The document references the coverage and Playwright reports and contains no passwords, tokens,
  secrets, or unmasked personal data.

## Expected final gate

| Gate | Command | Expected |
| --- | --- | --- |
| Backend tests + coverage | `cd backend; uv run python -m pytest` | Pass, coverage ≥ 80% |
| Frozen AI tests | `git diff --exit-code -- tests/test_ai.py` | Exit `0`, no diff |
| Backend lint | `cd backend; uv run python -m ruff check .` | Clean |
| Frontend lint | `cd frontend; npm run lint` | Clean |
| Frontend build | `cd frontend; npm run build` | Success |
| E2E | `cd frontend; npm run test:e2e` | All pass, HTML report written |
| Lifecycle stability | lifecycle spec three times | 3/3 pass |
