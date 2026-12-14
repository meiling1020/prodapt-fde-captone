# RHC-021 · Ticket workflow and simulated effects

**14 December 2026 · Local prototype · FR-08, FR-09, BR-09, NFR-03, SEC-08**

- Ticket summaries show a safe title derived from the category, a server creation time and workflow status. Existing timestamps are backfilled from the intake audit when available. Support and Safety expose status through their existing restricted views.
- An approved refund writes one local credit against the verified settlement. A temporary suspension writes one local eligibility effect and preserves trip history. Rechecking evidence and the independent reviewer grant precedes execution. Successful execution resolves the ticket.
- Reversal retains the effect record and reopens the ticket for review. Audit records distinguish execution, verification, simulated notifications, reversal and denial. Effects and notifications stay inside the simulator.
- The API walkthrough describes the [execution and reversal calls](../../../DEVELOPER_REFERENCE.md#execute-or-reverse-an-approved-action). The review screens remain in RHC-024.

## Verification

- **Passed.** The backend regression suite passed 255 tests and skipped one. Focused action, access and ingestion checks covered both effects, concurrent retries, pre-approval and requester denials, reversal, and rollback after failed verification. Refund analysis recognised the simulated credit and kept the original settlement unchanged.
- **Passed.** The existing demo database was migrated twice on a temporary copy with valid foreign keys and a backfilled creation time. The live database was left for startup migration.
- **Passed.** V4 development replay passed eight checks. The frontend build and Chrome Workbench check passed with temporary fixtures.
- **Untested.** Live integrations and release-wide promotion, load and recovery drills.
