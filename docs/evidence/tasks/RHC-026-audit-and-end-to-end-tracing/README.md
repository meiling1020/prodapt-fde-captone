# RHC-026 · End-to-end tracing and protected Audit

14 December 2026 · NFR-09, EV-01, SEC-08

## End-to-end trace and Audit view

- The [Audit walkthrough](../../../reference/ACCESS_AND_AUDIT.md#review-the-audit-trail) uses the existing event history and an additive telemetry table. Audited ticket intake, evidence publication, a deduplicated incident match, fare analysis, model activity, approval and verified execution share one opaque trace ID. Trace records store fixed fields and exclude report text, prompts, evidence payloads and credentials.
- Admins with the audit grant can read recent events, filter by exact Ticket ID and see summary metrics. A ticket-filtered view includes ticket-linked events. The unfiltered view also includes protected licence reveals and read denials without a ticket reference.
- **Passed** · The synthetic TKT-101 API journey checked the trace and simulated refund from a second human account. It denied Support and an Admin without the audit grant. The mocked OpenAI fare response reported 57 tokens, equivalent to an estimated USD 0.000570 at the configured upper rate. Synthetic private markers and credentials did not appear in the response or captured logs.
- **Passed** · `npm run build` and `npm test` from `frontend/`. Chrome verified the protected Audit navigation, Ticket ID filter, a shared analysis and approval trace, and the city metrics table.
- **Passed** · `backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/verify_pipeline.py -q -W error --tb=short`. Eight development replay and workflow checks passed, including duplicate replay.
- **Passed** · `COPILOT_VERIFY_LITEPARSE_OCR=1 backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error --tb=short`. All 279 backend tests passed, including local OCR. `backend/.venv/bin/python ci/smoke.py` passed on rerun.
- **Failed during development** · The first end-to-end regression exposed a missing Rider field in the published trip lookup. A later run exposed a test grant that had not persisted and a model assertion that also picked up an asynchronous Safety attempt. The corrected run uses the stored Rider link, persists the grant and selects the accepted fare result. The initial smoke returned a pytest failure before those corrections.
- **Untested** · Live-provider billing and production load. The Audit page measures the local database. Historical events remain readable, and new measurements begin after startup. If SQLite cannot accept trace writes, there may be gaps and an application warning. The city and time-window operations dashboard remains optional under FR-19.

### Audit sidebar follow-up

- The running API still returned the earlier audit response without metrics or Ticket ID filtering. Restarted `npm run api` with the existing SQLite file and verified that the Admin session could load Audit and apply the exact Ticket ID filter through the RideDesk frontend origin.
- **Passed** · `npm run build` and `npm test` from `frontend/`. Chrome received the older response, displayed a restart message, recovered with **Retry**, and loaded the filtered trace.

### Simplified Audit navigation

- The general Audit feed opens directly. **View trace** on a ticket-linked event shows that ticket's recorded events in chronological order. **Back to recent events** returns to the feed, including security events with no ticket reference. The same Admin grant protects both views.
- **Passed** · `npm run build` and `npm test` from `frontend/`. Chrome confirmed the Ticket ID field was gone, opened the TKT-101 trace from an event, checked the shared trace ID and event order through verified execution, and returned to the licence reveal events.

## Audit foundation and workflow simplification

- Backend simplifications and the first protected feed were committed as `a2687015`.
- The [protected audit feed](../../../reference/ACCESS_AND_AUDIT.md#read-the-audit-feed) uses one projection across existing access, ticket, action, tool and reveal tables. Driver ownership, Support assignment, Safety reader grants and invalid HTTP sessions share the `access_audit` writer. Missing actors remain unset. The existing home-address audit event and the workflow-specific audit writes are preserved.
- Action origin and body validation share one endpoint-to-event mapping. Admin and Support share the Workbench row component. The [restricted sample contact](../../../../data/samples/restricted_contacts.json) is seeded in SQLite and read only after the live reveal grant and assignment check. SQLite startup calls named migrations in the same order and keeps its existing transaction boundaries.
- **Passed** · `COPILOT_VERIFY_LITEPARSE_OCR=1 backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error --tb=short` ran 279 tests. Coverage includes legacy access-audit migration, normal anonymous sign-in probes, denied reads, the audit grant, safe feed fields, and a reveal with the contact row removed.
- **Passed** · `backend/.venv/bin/python ci/smoke.py`, plus `npm run build` and `npm test` from `frontend/`. Chrome verified shared Workbench columns and row selection, existing approval flows, and restricted reveals against isolated data.
- **Passed** · `npm run seed` migrated the local SQLite database. A read-only comparison with the backup confirmed the existing audit history, tickets and accounts were preserved, and foreign keys passed. Restarted the local API after seeding.

## Operations router consolidation

- `routers/operations/incidents.py` now handles `POST /events`, `GET /incidents` and `GET /incidents/{incident_id}/payments`. Event intake still requires the ingestion identity, and incident reads still require Support access.
- **Passed** · `backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/operations/test_ingest.py tests/operations/test_incidents.py tests/operations/test_payments.py -q -W error --tb=short` ran 27 tests. The renamed documentation link and `git diff --check` passed.

## Sensitive action router name

- Renamed the review router to [sensitive_actions.py](../../../../backend/app/routers/reviews/sensitive_actions.py). The `/actions` URLs and audit handling stay the same.
- **Passed** · Action and protected audit tests passed, 15 total. Verified the old module has no remaining references and `git diff --check` passed.

## Ticket Workbench router name

- Renamed the router to [ticket_workbench.py](../../../../backend/app/routers/tickets/ticket_workbench.py). Support and Admin ticket routes, analysis, and chat keep their existing URLs.
- **Passed** · All 38 access and dispute tests passed. Verified that no references to the old module remain and `git diff --check` passed.

## Data-backed demo setup

- `npm run seed` loads [account setup and legacy assignments](../../../../data/samples/demo_setup.json), fare evidence and the [checksum-pinned licence manifest and PNGs](../../../../data/samples/licences/manifest.json) from `data/samples/`. Password values still come from the environment or private `.env`.
- **Passed** · Ran `npm run seed` twice on an isolated SQLite database with newly generated environment passwords each time. The four accounts kept their original hashes, the eight stored licence images matched the fixture bytes and checksums, and the seeded ticket and evidence rows were identical on rerun.
- **Passed** · All 279 backend tests with local OCR enabled, `npm run build`, `npm test` and `git diff --check`.
- **Passed** · `backend/.venv/bin/python ci/verify_smoke.py`. The copied build included the sample JSON and licence PNGs, rejected the deliberate health failure and passed after restoring it.

## Fresh database setup

- [Database startup](../../../../backend/app/database.py) creates the current SQLAlchemy schema and the session-revocation trigger. Removed the legacy upgrade steps and migration-only tests. Fresh-schema checks still cover trip foreign keys and denials with an unknown actor.
- **Passed** · `npm run seed` created the default SQLite file in a relocated source copy with no `.env` or prior database. Using environment passwords and the existing installed dependencies, it loaded four accounts, eight licence images, the Driver earnings and 269 zones. A separate run with an absolute `COPILOT_DB_PATH` verified that reseeding preserved every checked row.
- **Passed** · All 277 backend tests with local OCR enabled, the frontend build, the Chrome workflow and `git diff --check`. The existing local database was left in place.
- **Passed** · With `.env` copied from `.env.example` in a relocated checkout, `npm run seed` and API startup used the same `.runtime/copilot.sqlite3` file. All 18 access tests passed, including path precedence and resolving a relative path independently of the working directory.

## Shared sample path and MCP module names

- `settings.py` defines `SAMPLE_DIR` for the seed, Rider intake and the zone catalogue. The MCP modules are now `licence_documents.py` and `safety_review.py`. Tool names and HTTP URLs remain the same.
- **Passed** · `npm run seed` and a reseed in a relocated checkout. Both runs had four accounts, eight restricted licence images, 269 approved zones and three Driver earnings entries, with valid foreign keys.
- **Passed** · All 278 backend tests with local OCR enabled. Checked for references to the old module names and ran `git diff --check`.

### Audit tab labels and licence tools

**Passed** · The Audit table and filter display **Tab**. Existing API clients still use `area`. A read-only demo check found all 25 licence OCR entries under Licence reviews and zero under Workbench. Historical records were unchanged.

From capstone, `backend/.venv/bin/python -m pytest -c backend/pyproject.toml -q tests/security/test_access.py tests/reviews/test_compliance.py` passed 32 tests. The optional OCR test skipped in that run and **passed** separately with `COPILOT_VERIFY_LITEPARSE_OCR=1` on `tests/reviews/test_compliance.py::test_liteparse_end_to_end`. Coverage includes allowed and denied OCR calls, driver profile lookup and Workbench trip summaries.

From frontend, `npm run build` **passed**. The first `npm test` **failed** to locate the renamed dropdown by exact label. The rerun **passed** after using the combobox role and accessible name. Chrome filtered by Licence reviews and licence OCR, then switched to Approvals.

### Audit filter layout

**Passed** · From frontend, `npm run build` and `npm test` passed. Chrome measured all seven fields and three buttons on one row at 1280 and 1440 pixels without horizontal overflow. At 375 pixels only the filter row needed horizontal scrolling for its controls. The page stayed within the viewport. The tests also opened and closed Grafana comparison and applied the Licence reviews and Approvals filters.

### Audit without the Grafana comparison

**Passed** · From frontend, `npm run build` and `npm test` passed. Chrome confirmed that the comparison button and panel are absent. Seven filters and two actions remain on a single row at 1280, 1440 and 375 pixels, with horizontal scrolling on the narrow screen. The separate Metrics link and protected metrics API remain available.

### Outcome dropdown

**Passed** · From frontend, `npm run build` and `npm test` passed. Chrome verified a native Outcome dropdown, selection of Needs review, reset to All outcomes, and the Allowed filter on licence OCR events. The nine controls remained on one row.

### Regional display and calendar dates · 18 December 2026

From capstone, `PYTHONPATH=backend LANGSMITH_MONITORING=false backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/security/test_access.py tests/operations/test_incident_review.py tests/operations/test_regions.py -q --tb=short` **passed** (33 tests). A subsequent run of `tests/operations/test_regions.py` with `-W error` **passed** all six tests including the added 23-hour New York day, Bengaluru midnight, regional scope and UTC API compatibility.

From frontend, `npm run build` **passed**. The first `npm test` **failed** on the previous UTC receipt expectation. The corrected browser suite **passed** with default IST, synthetic winter and summer ET audit rows crossing midnight, and switching back to IST.

### Visible UTC offsets · 18 December 2026

From frontend, `npm run build` and `npm test` **passed** for Bengaluru (+05:30) and New York winter (-05:00) and summer (-04:00) timestamps. From capstone, `PYTHONPATH=backend LANGSMITH_MONITORING=false backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/operations/test_incident_review.py tests/operations/test_regions.py -q --tb=short` **passed** all 10 tests, including the incident chat window.
