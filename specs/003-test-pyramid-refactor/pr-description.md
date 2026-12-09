# PR: Test Pyramid Refactor and QA-to-Dev Handoff

**Feature**: `003-test-pyramid-refactor`
**Spec**: [spec.md](./spec.md) · **Plan**: [plan.md](./plan.md) · **Tasks**: [tasks.md](./tasks.md)
**QA record**: [docs/qa-handoff.md](../../docs/qa-handoff.md)

## Summary

- Enforces backend coverage (line + branch, 80% floor) and adds deterministic tests for the remaining
  AI and core-route gaps. The suite now reports **159 passed / 99.70% total coverage** with no AI key
  and no network calls.
- Adds the full ticket-lifecycle Playwright journey on Microsoft Edge and proves it across repeated
  runs without cleanup.
- Adds the AI triage success/apply and failure/manual-creation journeys with a page-scoped
  `POST /ai/triage` mock, so no live provider is required.
- Refactors `backend/app/ai/triage.py` into single-responsibility helpers while keeping the public
  function, schemas, fallbacks, retry rules, and `backend/tests/test_ai.py` byte-for-byte unchanged.
- Adds `docs/qa-handoff.md` with the defect format, five executed charters, three QA Playwright
  scenarios, an evidence-backed defect log, and an exactly five-line reflection.

## Evidence at a glance

| Evidence | Result |
| --- | --- |
| Backend tests + coverage | 159 passed; 99.70% total; 861 statements, 138 branches, 3 partial branches (`app/ai/triage.py`) |
| Coverage determinism | Three consecutive `uv run python -m pytest -q` runs produce identical pass counts and coverage totals |
| Frozen AI tests | `git diff --exit-code -- tests/test_ai.py` → exit 0, no diff |
| Backend lint / security | `ruff check .` clean; `bandit -r app` clean; `pip_audit` no known vulnerabilities |
| Frontend lint / build | `npm run lint` clean; `npm run build` successful (`tsc -b` + Vite) |
| Full E2E | 7/7 passed; HTML report at `frontend/playwright-report/index.html` |
| Lifecycle stability | `--repeat-each=3` → 3/3 passed; three separate invocations → 3/3 passed |
| AI triage E2E | 2/2 passed standalone and in the full suite |
| Exploratory charters | 33/33 checks passed across CH-01…CH-05; three findings logged (DEF-003 fixed in the quickstart, DEF-001/DEF-002 deferred) |

## Functional requirements → evidence

| FR | Evidence |
| --- | --- |
| FR-001 | `backend/pyproject.toml`: `addopts` includes `--cov=app --cov-branch --cov-report=term-missing`; `[tool.coverage.report] fail_under = 80`; the run fails below the floor. |
| FR-002 | `branch = true`; the terminal report lists per-module missing lines and partial branches. |
| FR-003 | `backend/tests/test_ai_edge_cases.py` covers client factory, prompt/PII guards, fence/prose/non-object parsing, retry and deadline boundaries, streaming empty/failure paths. |
| FR-004 | `backend/tests/test_core_edge_cases.py` covers auth aliases/errors, registration races, middleware, `get_db`, SLA loop exit, seeding, and error handlers. |
| FR-005 | `backend/tests/helpers.py` supplies deterministic AI doubles that record calls and never perform I/O. |
| FR-006 | Tests assert masked outbound content (`[EMAIL]`/`[PHONE]`), payload shape, and fallback values; the frozen `test_ai.py` keeps the original message assertions. |
| FR-007 | Every test uses a `tmp_path` SQLite database and overrides `get_db`; `backend/tickets.db` is never opened. |
| FR-008 | Three consecutive backend runs reproduced identical pass/fail and coverage totals. |
| FR-009 | Gaps are covered by focused unit tests, route behaviour by integration tests, and journeys by Playwright; no duplicate coverage at higher levels. |
| FR-010 | `uv run python -m pytest` is the coverage command with no extra setup beyond `backend/.env`. |
| FR-011 | `frontend/playwright.config.ts` keeps the `msedge` channel and adds the HTML reporter to `frontend/playwright-report/`. |
| FR-012 | `frontend/tests/e2e/ticket-lifecycle.spec.ts` covers employee create → agent `in_progress` → `closed`. |
| FR-013 | The lifecycle spec asserts detail status after each transition, after reloads, and in the list context. |
| FR-014 | The spec uses seeded employee/agent accounts and `uniqueTitle()`; no cleanup is required. |
| FR-015 | `--repeat-each=3` → 3/3; three separate invocations → 3/3; full suite → 7/7. |
| FR-016 | `auth-scope.spec.ts`, `sla-ticket.spec.ts`, and `sla-summary.spec.ts` are unchanged and pass in the full suite. |
| FR-017 | The HTML report is written to the gitignored `frontend/playwright-report/index.html` and lists every scenario. |
| FR-018 | `ai-triage.spec.ts` installs a page-scoped `page.route('**/ai/triage', ...)` mock before opening the dialog. |
| FR-019 | The success scenario requests a suggestion, observes all three values, applies them, reviews the form, and creates the ticket. |
| FR-020 | The spec asserts the create payload (`category`, `priority`, `suggested_reply`, `ai_category`, `ai_priority`, `triage_source`) and the persisted ticket values. |
| FR-021 | The failure scenario returns `502 application/problem+json`, shows a readable alert, and still creates a ticket manually. |
| FR-022 | Routes are page-scoped and method-guarded; the full suite proves no leakage into auth, SLA, or lifecycle scenarios. |
| FR-023 | One HTML report includes lifecycle, triage, auth, and SLA results. |
| FR-024 | `suggest_triage()` keeps its name, signature, return type, and observable responses. |
| FR-025 | Masking, prompt selection, request construction, timeout budget, one retry, fallback text/source, audit values, and log intent are preserved; validated by the frozen tests and behavior-freeze review. |
| FR-026 | `test_ai_edge_cases.py` asserts the provider call matrix: one-call success, two-call retry-success, two-call retry-failure, fatal no-retry, and deadline exhaustion. |
| FR-027 | `backend/app/ai/triage.py` extracts `_build_user_content`, `_build_messages`, `_request_completion`, `_parse_suggestion`, `_is_retryable`, `_run_attempt`, and the existing `manual_fallback`. |
| FR-028 | `suggest_triage()` is a short orchestrator (loop + fallback); helpers each have one responsibility. |
| FR-029 | `backend/tests/test_ai.py` is unchanged (`git diff --exit-code` passes) and all its tests pass. |
| FR-030 | `git status` shows no changes to `backend/SPEC.md`, `backend/openapi.json`, `backend/prompts/`, `backend/alembic/`, `backend/app/schemas.py`, or `backend/app/main.py`; the refactor is internal. |
| FR-031 | `docs/qa-handoff.md` contains the format, five charters, three scenarios, defect log, and reflection. |
| FR-032 | Section 3 defines all 15 required fields with severity guidance and a completed example. |
| FR-033 | Sections 4.1–4.5 define CH-01…CH-05 with mission, target, risks/heuristics, timebox, environment/data, and outcome. |
| FR-034 | Sections 5.1–5.3 define QA-E2E-01…03 with objective, preconditions, steps, expected result, automation status, and spec/evidence links. |
| FR-035 | Section 6 records DEF-001, DEF-002, and DEF-003 with severity, reproduction, root cause, fix/open risk, regression coverage, and verification status. |
| FR-036 | Section 7 contains exactly five non-empty lines covering collaboration, risk, ownership, next time, and evidence. |
| FR-037 | The document links the coverage summary and Playwright report and contains no credentials or unmasked personal data. |
| FR-038 | Backend tests/coverage, ruff, frontend lint/build, and all pre-existing E2E scenarios pass without weakened assertions or skips. |
| FR-039 | All findings include explicit verification status; DEF-001 records the missing reopen guard and its follow-up regression test as an open risk, and DEF-003 records the validated quickstart fix. |
| FR-040 | No API contract, schema, prompt, migration, or data-model change was introduced; artifacts remain in sync. |

## Success criteria → evidence

| SC | Evidence |
| --- | --- |
| SC-001 | Backend run reports 99.70% ≥ 80%; `fail_under = 80` fails the command below the floor. |
| SC-002 | All AI tests use deterministic doubles; the suite runs with an empty `GROQ_API_KEY` and makes no provider call. |
| SC-003 | Baseline gaps named in `research.md` R-002 are covered; the only remaining partial branches are defensive loops in `triage.py`. |
| SC-004 | Three consecutive runs produced identical results and coverage totals. |
| SC-005 | Lifecycle 3/3 in one repeat run and 3/3 across separate invocations, independent of prior data. |
| SC-006 | Triage success/failure pass under a network mock; all auth and SLA scenarios still pass. |
| SC-007 | `frontend/playwright-report/index.html` lists lifecycle, triage, auth, and SLA scenarios. |
| SC-008 | `backend/tests/test_ai.py` is byte-for-byte unchanged and passes against the refactored service. |
| SC-009 | `suggest_triage()` is a short orchestrator delegating to six single-responsibility helpers; function length and branching are reduced. |
| SC-010 | `docs/qa-handoff.md` has exactly five charters, three QA scenarios, a three-finding defect log, and a five-line reflection. |
| SC-011 | Backend tests/coverage, ruff, frontend lint/build, and the full E2E suite pass with zero failures. |
| SC-012 | Privacy scan of `docs/qa-handoff.md` and generated reports found no secrets, credentials, or unmasked personal data. |

## Validation commands

```powershell
cd backend
uv run python -m pytest
uv run python -m ruff check .
uv run python -m bandit -r app
uv run python -m pip_audit
git diff --exit-code -- tests/test_ai.py

cd ../frontend
npm run lint
npm run build
npm run test:e2e
npx playwright test tests/e2e/ticket-lifecycle.spec.ts --repeat-each=3
1..3 | ForEach-Object { npx playwright test tests/e2e/ticket-lifecycle.spec.ts }
npx playwright test tests/e2e/ai-triage.spec.ts
```

## Risks and follow-ups

- **DEF-001 (deferred, P3)**: a closed ticket can be reopened to `open`, reactivating its original SLA
  due date. Adding a transition guard is outside this feature's no-behaviour-change scope; the backend
  maintainer owns the decision and the future regression test.
- **DEF-002 (deferred, P4)**: the example `SECRET_KEY` placeholder is one byte below the recommended
  HS256 length and emits a warning. Production guidance already requires a generated 64-character hex
  key; the environment owner will lengthen the placeholder.
- **DEF-003 (fixed, P3)**: targeted pytest subsets failed the whole-application coverage floor. The
  quickstart now uses `--no-cov` for subset runs and keeps the plain command as the enforcing gate.
- Saved UI search remains intentionally page-scoped; the UI states this explicitly and no server-side
  search contract was added.
