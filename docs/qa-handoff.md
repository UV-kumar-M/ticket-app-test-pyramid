# QA-to-Dev Handoff — Test Pyramid Refactor

**Feature**: `003-test-pyramid-refactor` | **Date**: 2026-12-09
**Document owner**: QA practitioner (authoring) with the backend/frontend maintainers (review)

## 1. Purpose and scope

This document is the reusable handoff between exploratory QA and development for the Support Desk
application. It records how defects are reported, the five exploratory charters that were executed,
the three highest-value Playwright scenarios that now protect the product, the defects and open risks
found while running the charters, and a short cross-functional reflection.

In scope: the backend API (`backend/`, FastAPI), the React SPA (`frontend/`), the deterministic
backend test suite, and the Microsoft Edge Playwright suite. Out of scope: load testing, penetration
testing, manual accessibility certification, and changing product behaviour beyond the feature plan.

## 2. Environment and evidence

| Item | Value |
| --- | --- |
| Host | Windows 11, PowerShell |
| Backend | Python 3.14.7, FastAPI, SQLAlchemy 2.0, SQLite, `uv` |
| Frontend | React 19 + TypeScript strict, Vite, npm |
| Browser | Microsoft Edge channel (`msedge`), one Playwright worker |
| Data | Synthetic seed only: two employees and two agents, eight tickets, six comments |
| AI provider | `GROQ_API_KEY` intentionally unset; triage and chat use the documented fallbacks |
| Disposable stores | Playwright `backend/e2e_tickets.db`; API exploration used a separate throwaway SQLite file |

Evidence produced on the validation run:

- Backend coverage summary (terminal): **159 passed, 99.70% total**, 861 statements, 138 branches,
  three partial branches remaining in `app/ai/triage.py`.
- Backend gates: `ruff check .` clean, `bandit -r app` clean, `pip_audit` no known vulnerabilities,
  frozen `tests/test_ai.py` diff clean.
- Frontend gates: `npm run lint` clean, `npm run build` successful.
- Full E2E: **7/7 passed** with the HTML report at `frontend/playwright-report/index.html`
  (generated artifact, gitignored, not committed).
- Lifecycle stability: `--repeat-each=3` → **3/3 passed**; three separate invocations → **3/3 passed**.
- AI triage standalone: **2/2 passed** with the browser-level mock.
- Exploratory charters: **33/33 checks passed** (five charters, API and UI evidence); three findings
  logged (DEF-003 fixed in the quickstart, DEF-001/DEF-002 deferred with owners).

Reports and source-of-truth links: `frontend/playwright-report/index.html`,
`frontend/tests/e2e/`, `backend/tests/`, `specs/003-test-pyramid-refactor/quickstart.md`, and
`specs/003-test-pyramid-refactor/contracts/test-and-e2e.md`.

## 3. Defect-report format

Every defect must use the following fields. Fields are mandatory; use `n/a` only with a reason.

| Field | Required content |
| --- | --- |
| `id` | Stable identifier, e.g. `DEF-001`. |
| `title` | One line describing the observable symptom. |
| `environment` | Revision/build, browser and OS, data set, and server mode. |
| `severity` | `blocker`, `critical`, `major`, `minor`, or `trivial` (guidance below). |
| `priority` | `P1`, `P2`, `P3`, or `P4`. |
| `preconditions` | Role, account state, data state, required mocks. |
| `steps` | Numbered, deterministic reproduction steps. |
| `expected` | Distinct, observable expected outcome. |
| `actual` | Distinct, observable actual outcome. |
| `evidence` | Spec link, log excerpt, report path, or screenshot reference. No secrets or unmasked PII. |
| `reproducibility` | `Always`, `Intermittent (<rate>)`, or `Once`. |
| `suspected_area` | Module, route, or user journey. |
| `status` | `open`, `fixed`, `verified`, or `deferred`. |
| `owner` | Role or person accountable for the next action. No credentials. |
| `linked_test_or_charter` | Regression test path or charter id. |

Severity guidance:

- **blocker** — data loss, security breach, or no workaround for a core journey.
- **critical** — a core journey is unusable or unsafe with only a painful workaround.
- **major** — a significant functional gap with a reasonable workaround.
- **minor** — a small functional or behaviour gap, or a confusing edge case.
- **trivial** — polish, wording, or developer-experience noise with no user-facing impact.

Evidence expectations: link the exact spec or command when the defect is covered by automation;
otherwise include the request/response or screenshot reference plus the data setup. Never paste
tokens, passwords, API keys, or real customer data.

### Completed example (format only — not a finding)

| Field | Value |
| --- | --- |
| `id` | `DEF-000` |
| `title` | Example: ticket list shows a stale page count after deleting the last row on the page |
| `environment` | Revision `abc1234`, Edge 131 on Windows 11, seeded agent account, disposable E2E database |
| `severity` | `minor` |
| `priority` | `P3` |
| `preconditions` | Signed in as an agent; page 2 of the ticket list is selected and contains one row. |
| `steps` | 1. Open page 2. 2. Delete the only visible ticket. 3. Read the pagination status. |
| `expected` | The list steps back to the last non-empty page and the page count refreshes. |
| `actual` | The list steps back but the pagination label briefly reports the deleted page. |
| `evidence` | `frontend/tests/e2e/<spec>.spec.ts` assertion plus the HTML report run entry. |
| `reproducibility` | Always (3/3 runs). |
| `suspected_area` | `frontend/src/hooks/useTickets.ts` pagination fallback. |
| `status` | `fixed` |
| `owner` | Frontend maintainer |
| `linked_test_or_charter` | `CH-04`; regression assertion in `frontend/tests/e2e/<spec>.spec.ts`. |

## 4. Exploratory charters

Exactly five charters were executed. Each charter was timeboxed and run against the disposable
environment described above.

### CH-01 — Authentication and RBAC boundary

| Field | Value |
| --- | --- |
| **Mission** | Prove that unauthenticated, employee, and agent callers can only do what their role allows. |
| **Target area** | `/auth/*`, `/users`, `/tickets`, `/tickets/{id}` and role-gated mutations. |
| **Risks or heuristics** | Exceed your role; replay a malformed token; request another reporter's ticket by id; register with a privileged role; reuse an email with different casing. |
| **Timebox** | 30 minutes. |
| **Environment and data** | Edge/API against a throwaway SQLite seed; seeded employee and agent accounts; no provider key. |
| **Outcome** | 7/7 checks passed: anonymous access is `401` with `WWW-Authenticate: Bearer`, employee `/users` access is `403`, malformed tokens are rejected, cross-reporter reads are `403`, public registration always stores `employee`, and duplicate emails (case-insensitive) return a `problem+json` `409`. One configuration observation was logged as DEF-002. |

### CH-02 — Ticket lifecycle and status transitions

| Field | Value |
| --- | --- |
| **Mission** | Prove the create → in progress → closed journey and probe the edges of status mutation. |
| **Target area** | Ticket create/update routes, status transitions, comments, and explicit-null patches. |
| **Risks or heuristics** | Let an employee set a status; create a ticket in a non-open state; null a required field; reopen a terminal ticket; comment after closure. |
| **Timebox** | 30 minutes. |
| **Environment and data** | Seeded employee and agent accounts plus one throwaway ticket created during the charter. |
| **Outcome** | 6/6 checks passed for the documented journey: employee creation defaults to `open`/`medium`, employees cannot create non-open tickets or change status, an agent moves the ticket `open → in_progress → closed`, explicit nulls are rejected with `422`, and comments work on the reporter's own ticket. Probing a terminal ticket found DEF-001 (reopen edge), recorded as an open risk rather than changed in this feature. |

### CH-03 — AI privacy and fallback behaviour

| Field | Value |
| --- | --- |
| **Mission** | Prove the AI endpoints fail safely without a provider, never echo PII, and keep the app usable. |
| **Target area** | `POST /ai/triage`, `POST /ai/chat`, PII masking, and validation. |
| **Risks or heuristics** | Remove the provider key; submit email/phone/date content; submit a blank title; call without a token; look for PII in the response. |
| **Timebox** | 30 minutes. |
| **Environment and data** | Backend with no `GROQ_API_KEY`; seeded employee account; synthetic email and phone strings only. |
| **Outcome** | 5/5 checks passed: triage returns the manual fallback (`general`/`medium`/`manual triage`), responses do not echo the submitted email or phone, unauthenticated calls are `401`, blank payloads are rejected with a validation problem, and chat returns a readable fallback stream. A direct masking probe confirmed `ada.example@example.test` → `[EMAIL]`, `+1 (555) 010-9999` → `[PHONE]`, and a date-like string is preserved. |

### CH-04 — Cross-role visibility, search, and pagination

| Field | Value |
| --- | --- |
| **Mission** | Prove employees see only their own tickets, agents see all, and list controls stay consistent. |
| **Target area** | `GET /tickets` filtering/pagination, the SPA ticket list, search, and the SLA summary scope. |
| **Risks or heuristics** | Compare employee and agent totals; filter by status; walk pages; search for a ticket that lives on another page; test `limit`/`offset` bounds. |
| **Timebox** | 30 minutes. |
| **Environment and data** | Seeded accounts plus three disposable tickets created during the UI walk to force two pages. |
| **Outcome** | 7/7 API checks and the UI walk passed: employee totals are a subset of agent totals, status filters and totals agree, pages are disjoint, `limit=0`, `limit=101`, and `offset=-1` are rejected with `422`. The UI walk confirmed the list reaches page 2 of 2 with no page errors and the SLA total still equals the partition. Observation: search is intentionally page-scoped (the UI states “Searches IDs, titles, and descriptions on the current page”), so there is no cross-page search; recorded as a product follow-up, not a defect. |

### CH-05 — SLA rules and error handling

| Field | Value |
| --- | --- |
| **Mission** | Prove SLA counts partition cleanly and that every error path stays a readable RFC 9457 problem. |
| **Target area** | `/tickets/sla-summary`, unknown routes, unsupported methods, malformed bodies, and invalid path ids. |
| **Risks or heuristics** | Compare `total` with the three SLA buckets for both roles; call without a token; send the wrong method; send malformed JSON; use an out-of-range id. |
| **Timebox** | 30 minutes. |
| **Environment and data** | Seeded employee and agent accounts; disposable database; HTTP client exploration. |
| **Outcome** | 8/8 checks passed: both roles satisfy `total == overdue + due_soon + on_track`, the summary requires authentication, unknown routes return `problem+json` `404` with the required fields, unsupported methods return `405`, malformed login bodies stay readable with no stack trace, and `/tickets/0` returns a field-level validation problem. The overdue bucket could not be reached without aged data; the weekend/boundary rules remain covered by `backend/tests/test_sla.py` and `backend/tests/test_core_edge_cases.py`. |

## 5. QA Playwright scenarios

Exactly three automated scenarios protect the highest-risk journeys. All run on Microsoft Edge with
one worker and a disposable `backend/e2e_tickets.db`.

### QA-E2E-01 — Full ticket lifecycle

| Field | Value |
| --- | --- |
| **Objective** | Prove employee create → agent `in_progress` → agent `closed` persists across reloads and list contexts. |
| **Preconditions** | Playwright `msedge`; seeded employee and agent accounts; unique title per run; no manual cleanup. |
| **Steps** | 1. Employee signs in and creates a uniquely titled ticket. 2. Verify `Open` in the detail view. 3. Sign out; agent signs in, searches, and selects the ticket. 4. Set `In Progress`; reload and verify persistence. 5. Set `Closed`; reload, re-select, and verify detail plus list status. 6. Sign out. |
| **Expected result** | The ticket is `Open`, then `In Progress`, then `Closed`; each state survives a reload and the final state is visible in list and detail. |
| **Automation status** | `automated` |
| **Spec link or evidence** | `frontend/tests/e2e/ticket-lifecycle.spec.ts`; `--repeat-each=3` → 3/3 passed; three separate invocations → 3/3 passed; full suite 7/7 passed. |

### QA-E2E-02 — AI triage suggestion applied and persisted

| Field | Value |
| --- | --- |
| **Objective** | Prove the suggestion → review → apply → create journey works with a deterministic network mock and no provider key. |
| **Preconditions** | Seeded employee account; page-scoped `POST /ai/triage` route mock installed before opening the dialog; no real provider call. |
| **Steps** | 1. Sign in and open New Ticket. 2. Fill title and description. 3. Request AI triage. 4. Observe source, category, priority, and reply. 5. Apply the suggestion. 6. Create the ticket and verify the persisted values. |
| **Expected result** | Exactly one mocked POST; category `access`, priority `high`, and the reply are displayed, applied to the form, and stored on the created ticket. |
| **Automation status** | `automated` |
| **Spec link or evidence** | `frontend/tests/e2e/ai-triage.spec.ts` (first scenario); standalone 2/2 passed; full suite 7/7 passed. |

### QA-E2E-03 — AI triage failure still allows manual creation

| Field | Value |
| --- | --- |
| **Objective** | Prove a provider failure produces a readable error without trapping the user or blocking manual ticket creation. |
| **Preconditions** | Seeded employee account; page-scoped route mock returns `502 application/problem+json` for `POST /ai/triage`. |
| **Steps** | 1. Sign in and open New Ticket. 2. Fill valid title and description. 3. Request AI triage and observe the error. 4. Confirm the request button is enabled again and the form is not loading. 5. Create the ticket manually. 6. Verify the ticket detail. |
| **Expected result** | One readable error alert, no stuck loading state, and a successfully created manual ticket. |
| **Automation status** | `automated` |
| **Spec link or evidence** | `frontend/tests/e2e/ai-triage.spec.ts` (second scenario); standalone 2/2 passed; full suite 7/7 passed. |

## 6. Defect log

Three findings were logged during charter execution and quickstart validation. One blocked a
documented command and was fixed in the validation guide; two are deferred with explicit owners and
risks. No product behaviour was changed by this feature.

### DEF-001 — Closed tickets can be reopened to an active status

| Field | Value |
| --- | --- |
| `id` | `DEF-001` |
| `title` | A closed ticket can be patched back to `open`, reactivating its expired SLA clock |
| `environment` | Feature working tree at `ec65fb3` plus `003` changes; Windows 11; disposable SQLite seed; API exploration and Edge UI |
| `severity` | `minor` |
| `priority` | `P3` |
| `preconditions` | Signed-in agent; an existing ticket in `closed` with an old `sla_due_at`. |
| `steps` | 1. Create a ticket and move it to `closed` as an agent. 2. `PATCH /tickets/{id}` with `{"status": "open"}`. 3. `GET /tickets/{id}` and `GET /tickets/sla-summary`. |
| `expected` | The lifecycle model documents `open → in_progress → closed` and `resolved → closed`; `closed` is terminal, so a reopen is rejected or explicitly documented as supported. |
| `actual` | The patch returns `200`, the ticket becomes `open`, and the original due date makes it immediately active again (likely `overdue`). Reproduced on two disposable tickets (ids 9 and 10). |
| `evidence` | Exploratory run CH-02 output: `PATCH /tickets/9` and `PATCH /tickets/10` each returned `200` with `status: open` after `closed`; the same run showed the SLA summary partition still holds. No token or personal data captured. |
| `reproducibility` | Always (2/2 runs). |
| `suspected_area` | `backend/app/main.py` `update_ticket` (no transition state machine) and `backend/app/sla.py` classification. |
| `status` | `deferred` |
| `owner` | Backend maintainer |
| `linked_test_or_charter` | `CH-02`; no regression test yet for reopen rejection (gap). |
| Root cause | `PATCH /tickets/{id}` accepts any valid status enum without validating the current-state → next-state edge. |
| Fix or open risk | Deferred because adding a transition guard changes API behaviour and is outside this feature’s no-contract-change scope. Risk: a reopened ticket can inflate the overdue SLA bucket using its original due date. Follow-up: decide whether reopen is supported; if not, add a guard plus a regression test. |
| Regression coverage | Existing tests cover the allowed lifecycle transitions; reopen rejection is not covered. Recorded as a follow-up test when the guard lands. |
| Verification status | Reproduced twice during charter execution; deferred, no code change made. |

### DEF-002 — Example secret is shorter than the recommended HS256 key length

| Field | Value |
| --- | --- |
| `id` | `DEF-002` |
| `title` | The placeholder `SECRET_KEY` in the example environment file is 31 bytes and emits `InsecureKeyLengthWarning` on token issue/verify |
| `environment` | Windows 11; `backend/.env` copied from the example without replacing the placeholder; backend test and E2E runs |
| `severity` | `trivial` |
| `priority` | `P4` |
| `preconditions` | Operator copies the example environment file and starts the backend or Playwright suite without setting a generated key. |
| `steps` | 1. Copy `backend/.env.example` to `backend/.env` unchanged. 2. Start the backend or run `npm run test:e2e`. 3. Sign in and watch the server log. |
| `expected` | The example setup does not produce avoidable security warnings, or the setup guide makes the required replacement impossible to miss. |
| `actual` | PyJWT logs `InsecureKeyLengthWarning: The HMAC key is 31 bytes long, which is below the minimum recommended length of 32 bytes for SHA256 (RFC 7518 §3.2)` on encode and decode. Tokens still work. |
| `evidence` | Backend/E2E server logs on every validation run; no key value captured. |
| `reproducibility` | Always. |
| `suspected_area` | `backend/.env.example` and the setup guidance in `backend/README.md`. |
| `status` | `deferred` |
| `owner` | Development-environment owner |
| `linked_test_or_charter` | `CH-01`; startup-log verification only. |
| Root cause | The documented placeholder is one byte below the recommended HS256 key length. |
| Fix or open risk | Deferred as developer-experience noise; production guidance already requires a generated 64-character hex key. Risk: an operator who ignores the replacement step ships a weak key. |
| Regression coverage | Not applicable (configuration); verify by checking startup/token logs after updating the example. |
| Verification status | Reproduced on every backend and E2E run; no functional failure. |

### DEF-003 — Targeted backend test runs fail the global coverage floor

| Field | Value |
| --- | --- |
| `id` | `DEF-003` |
| `title` | A targeted pytest subset exits non-zero on the whole-application coverage floor even when every selected test passes |
| `environment` | Windows 11; feature working tree; backend run with `--cov=app --cov-branch` in `addopts` |
| `severity` | `minor` |
| `priority` | `P3` |
| `preconditions` | Backend dependencies installed; run a named test file without the full suite. |
| `steps` | 1. `cd backend`. 2. `uv run python -m pytest -q tests/test_ai.py`. 3. Read the exit code and coverage summary. |
| `expected` | The selected tests report their own result, and the whole-application floor applies only to the full-suite coverage command. |
| `actual` | `20 passed`, but the command exits `1` with `FAIL Required test coverage of 80.0% not reached. Total coverage: 67.57%`. |
| `evidence` | Quickstart step 3 output; the same failure occurs for the targeted edge-case commands in step 1. No data or credentials captured. |
| `reproducibility` | Always. |
| `suspected_area` | `backend/pyproject.toml` `addopts` and the targeted commands in `specs/003-test-pyramid-refactor/quickstart.md`. |
| `status` | `fixed` |
| `owner` | QA/docs owner |
| `linked_test_or_charter` | `specs/003-test-pyramid-refactor/quickstart.md` §1 and §3; no product regression test required. |
| Root cause | Coverage options in `addopts` apply to every pytest invocation, so a subset run is measured against the whole-application total. |
| Fix or open risk | Fixed in the validation guide: targeted runs use `--no-cov`, and the docs state that the plain `uv run python -m pytest` command remains the enforcing coverage gate. No product code changed. |
| Regression coverage | The floor still fails a run whose total is below 80% (observed at 67.57% for the subset), and the full suite reports 159 passed at 99.70%. |
| Verification status | `uv run python -m pytest -q tests/test_ai.py --no-cov` → 20 passed, exit 0; full `uv run python -m pytest -q` → 159 passed, 99.70%. Verified fixed in the quickstart. |

## 7. Five-line reflection

1. Collaboration worked because the charters were run against the same seeded, disposable environment the automated suite uses, so every observation mapped directly to a spec or test.
2. The biggest risk was the undocumented ticket reopen edge, which can silently reactivate an expired SLA and distort the summary.
3. Follow-up ownership is explicit: the backend maintainer owns the reopen decision and guard, and the environment owner owns the example-key length.
4. Next time we will define the allowed status-transition table before writing charters so terminal-state probes produce a defect or an explicit product decision, not an open question.
5. All conclusions above are linked to `frontend/playwright-report/index.html`, the backend coverage summary, `backend/tests/`, and `frontend/tests/e2e/`; the document contains no passwords, tokens, secrets, or unmasked personal data.
