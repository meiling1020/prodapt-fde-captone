# RHC-021 · Ticket workflow and simulated effects

Follow the [₹100 proposal through execution and reversal](../RHC-020-refund-and-suspension-approvals/EXPLANATION.md).

**14 December 2026 · Local prototype · FR-08, FR-09, BR-09, NFR-03, SEC-08**

- Ticket summaries show a safe title derived from the category, a server creation time and workflow status. Existing timestamps are backfilled from the intake audit when available. Support and Safety expose status through their existing restricted views.
- An approved refund writes one local credit against the verified settlement. A temporary suspension writes one local eligibility effect and preserves trip history. Rechecking evidence and the independent reviewer grant precedes execution. Successful execution resolves the ticket.
- Reversal retains the effect record and reopens the ticket for review. Audit records distinguish execution, verification, simulated notifications, reversal and denial. Effects and notifications stay inside the simulator.
- The API walkthrough describes the [execution and reversal calls](../../../reference/APPROVALS.md#execute-or-reverse-an-approved-action). The review screens remain in RHC-024.

## Verification

- **Passed.** The backend regression suite passed 255 tests and skipped one. Focused action, access and ingestion checks covered both effects, concurrent retries, pre-approval and requester denials, reversal, and rollback after failed verification. Refund analysis recognised the simulated credit and kept the original settlement unchanged.
- **Passed.** The existing demo database was migrated twice on a temporary copy with valid foreign keys and a backfilled creation time. The live database was left for startup migration.
- **Passed.** V4 development replay passed eight checks. The frontend build and Chrome Workbench check passed with temporary fixtures.
- **Untested.** Live integrations and release-wide promotion, load and recovery drills.

## Proposal decisions and withdrawal · 16 December 2026

**FR-08, SEC-04, SEC-07, SEC-10 and NFR-03.** The [Approvals queue](../../../reference/APPROVALS.md#review-licences-and-approvals) offers separate review actions. The [withdrawal endpoint](../../../reference/APPROVALS.md#withdraw-a-pending-proposal) uses the same write lock as decisions. Withdrawal preserves the proposal, the ticket and its audit history.

- **Passed** 453 backend tests with OCR enabled. The [action tests](../../../../tests/reviews/test_actions.py) cover both proposal types, owner-only withdrawal, independent Admin approval and rejection, grant revocation, stale versions, retries, blocked execution and a concurrent decision. The original revocation test expected 403 on an expired session. The corrected check verifies 401 first and 403 after signing back in without the grant.
- **Passed** the frontend build and isolated [Chrome workflow](../../../../frontend/tests/workbench.test.mjs). The requester withdrew a pending refund. A Safety Admin saw only Withdraw on their own suspension. Separate Admins approved the refund and suspension. Chrome checked rejection reason validation and cancellation. The API tests exercised final rejection.

Run from the capstone directory after local setup.

```sh
COPILOT_VERIFY_LITEPARSE_OCR=1 backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error --tb=short
(cd frontend && npm run build && npm test)
```

### Approval details · 16 December 2026

**Passed** FR-08, BR-09, SEC-04 and SEC-07 locally with the commands above. All 455 backend tests passed with OCR enabled. The [details checks](../../../reference/APPROVALS.md#inspect-proposal-details) cover requester and reviewer access, denied reads, grant revocation, changed evidence and decision history. The production build and Chrome workflow passed. Chrome verified the ₹100 proposal calculation, expandable identifiers, action history and suspension review timestamp in isolated sessions. No live financial or driver action was taken.

### Approval details and role controls (FR-08, SEC-04)

On 16 December 2026, the backend suite passed (455 tests with `COPILOT_VERIFY_LITEPARSE_OCR=1 backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error --tb=short`). In `frontend/`, `npm run build` and `npm test` passed. The isolated browser workflow covered requester withdrawal, independent review and trip and policy details. A read-only check confirmed both OP-01 and ADM-01 could retrieve policy evidence for pending TKT-150. No live decision was submitted.

### Audit filtering (FR-08, SEC-08)

On 16 December 2026 the backend suite passed (455 tests using the command above). In `frontend/`, `npm run build` and `npm test` passed. The browser checked column order, combined approval filters, trace navigation, filter restoration and reset. The API test in `tests/security/test_access.py` covers denials, date validation and literal event matching. Area is derived from the workflow and cannot prove page visits.
