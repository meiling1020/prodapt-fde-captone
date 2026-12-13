# RHC-023 · Support workbench model status

13 December 2026 · Passed locally · FR-09, FR-10, BR-10, NEG-01 and NFR-04

## Model status increment

The [Support workbench](../../../../frontend/src/Workbench.tsx) shows the generation mode for the current analysis and displays the reviewed note when the primary or backup model succeeds. Rules-only mode has an explicit message. An unknown mode shows Unavailable without displaying a note. The case result and its status clear together when the operator edits the case reference.

| Check | Outcome |
| --- | --- |
| Rules-only result | Passed in Chrome against the isolated FastAPI backend. The workbench showed Rules only, the ₹100 recommendation, citations and the independent approval step. |
| OpenAI and local backup | Passed with only the generation fields replaced in the authenticated case response. Both labels and reviewed notes rendered. The recommendation and approval step stayed visible. |
| Unrecognised mode | Passed. The workbench showed Unavailable and suppressed the unexpected note. |
| Access and layout | Passed. The browser test checked role navigation, a denied case, session expiry, state clearing and the 375 px layout. |
| Live OpenAI and local SLM | Untested under Q-06. The browser fixtures exercised the display. |

## Reproduction

Run from the capstone directory with the [local setup](../../../DEVELOPER_GUIDE.md#run-the-react-console) and Chrome available.

```sh
(cd frontend && npm run build)
(cd frontend && npm test)
git diff --check
```

**Passed** · TypeScript checking, the Vite build, one browser workflow and the documentation checks. The browser workflow used a temporary SQLite database and local HTTPS. The test disables model selection on the test backend.

## Incident board, coarse map and scoped chat

| Check | Outcome |
| --- | --- |
| Incident board | Chrome showed the Bengaluru payment window at 18:00 local time, with a ranked hypothesis. The NYC filter returned an empty result. The API returned aggregate counts and known zones only. |
| Payment details | The isolated ledger showed one masked rider and ₹380.00 unresolved. The browser withheld source identities, obligation IDs and payment IDs. |
| Coarse trip map | C-101 showed DEMO-A and DEMO-B. A GPS jump showed zones A and B, indicated manual review and withheld the refund amount. API tests confirmed that revoked or stale bindings withhold the map. |
| Scoped chat | The announced fare task returned the same ₹100 recommendation. A home-address question was blocked and cleared from the form. The existing audit test checked the denial category and absence of the submitted text, including its synthetic marker. |
| Scope and privacy | Anonymous incident reads returned 401. Driver and Admin requests returned 403. HTTP was rejected, and the board response used no-store. The board excludes event and ticket identifiers, narratives and invalid zone labels. |

The browser fixture imports synthetic records into its temporary database through the application importer. It exercises real API routes and reuses the existing session and model-status tests. The board is bounded to the latest 50 incidents per city selection. Geographic map tiles, production pagination and live model timings are untested in this task.

```sh
(cd frontend && npm run build)
(cd frontend && npm test)
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error --tb=short
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/verify_pipeline.py -q -W error --tb=short
backend/.venv/bin/python ci/smoke.py
backend/.venv/bin/python ci/verify_smoke.py
git diff --check
```

**Passed** · TypeScript and Vite build, Chrome workflow, 215 regression tests and eight v4 pipeline checks. The first regression run caught uninitialised map state when evidence changed during a Fraud handoff. After the fix, the regression explicitly verifies map omission for stale evidence and revoked access.

**Passed** · Smoke blocked the intentional failure with exit 1 and accepted the corrected build with exit 0. Corrected input digest `85e2895020a0b625f2d0bd23b8c4c22a245dffb918ab6c6db2ccbd061b305014`. Local documentation links and whitespace checks passed.

## Fare follow-ups

Scoped chat recognises questions about a higher fare, the recommended refund and the applicable policy. It matches complete phrases in the request handler, using no question text in search or provider prompts. Answers come from the same scoped, verified analysis after the evidence and access checks.

- The API returned case-specific fare amounts, an approval-bound refund recommendation and a verified policy citation. An Operator 02 request for the same case returned 404, and removing the trip link produced a review response without an amount or citation.
- A mixed fare and home-address request was denied. The denial category was audited without storing the submitted question. The Chrome workflow verified the ₹260 difference from the estimate, the existing policy citation and the private-question restriction.

```sh
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error --tb=short
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/verify_pipeline.py -q -W error --tb=short
(cd frontend && npm run build && npm test)
backend/.venv/bin/python ci/smoke.py
git diff --check
```

**Passed** · 219 backend tests, eight v4 pipeline checks, the frontend build and the Chrome workflow. The live model providers were untested in this follow-up.
The smoke check passed with input digest `a39d38b3250139ebcf768736e063d8d79e185797bb37ce48e081dae1024c67b2`. Documentation links and whitespace checks passed.

## Sidebar layout follow-up

The existing React routes now share left navigation, with an active page indicator and account actions. Narrow browsers show the same controls above the work area. The TypeScript and Vite build and the Chrome workflow passed. Browser assertions checked the sidebar beside the workbench at 1280 px, navigation above the content at 375 px, and the existing role restrictions. A screenshot was captured from the isolated browser run using the seeded fare case.

## Shared navigation for all roles

The sidebar uses the same 15 destinations across Support, Admin and Driver. A working, authorised destination opens normally. Planned and Restricted destinations are both disabled, with the server's permissions taking precedence over availability. The Copilot chat destination focuses the existing case question field without clearing the selected case.

**Passed** · `(cd frontend && npm run build && npm test)`. Chrome checked the common tab list, the Safety team's planned queue, the Driver's planned trips and earnings, disabled restricted tabs after sign-out, and keyboard focus for scoped chat. The existing checks still covered the narrow layout and protected workflows.

## Hide unavailable navigation

The follow-up supersedes the disabled-tab display. The left sidebar now renders only implemented destinations allowed for the current session. Admin and Driver keep their account menu while their operational screens are pending.

**Passed** · `(cd frontend && npm run build && npm test)`. Chrome checked the exact Support destination list, absence of pending and restricted views for Admin and Driver, and removal of protected navigation on sign-out or session expiry.

## Desktop design alignment

The Workbench shows verified estimate, settlement, fare and correction amounts from a typed API comparison. Older responses keep the existing explanation. Copilot chat puts the question field in its own page state for the same selected case. Incident cards separate ranked causes from masked settlement evidence. Rider intake uses the same page header treatment.

An Admin with the Safety team grant opens the read-only queue backed by the existing `GET /safety` API. The frontend displays case references, severity, UTC receipt and routing deadline, acknowledgement status and the server-provided checklist. Refresh and filtering do not change a case. The browser test verifies a pending acknowledgement after refresh and confirms the restricted case narrative is absent. Existing backend access tests verify denials, and the browser hides the queue from Support and Driver accounts.

**Passed** · `(cd frontend && npm run build && npm test)`, 219 backend tests via `backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error --tb=short`, and eight v4 checks via the same command with `tests/verify_pipeline.py`. Chrome covered the simulated Rider receipt, fare comparison, scoped chat, incident board, Safety filters, account navigation and protected view cleanup.

**Pending** · Acknowledgement writes, licence review, approvals and Driver records. The fully authorised Admin in the mockups is a design assumption. The demo account retains its existing grant.
