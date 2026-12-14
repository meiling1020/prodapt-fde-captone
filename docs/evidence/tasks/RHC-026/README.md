# RHC-026 · Audit foundation and workflow simplification

14 December 2026 · Partial · NFR-09, EV-01, SEC-08

- The [protected audit feed](../../../DEVELOPER_REFERENCE.md#read-the-audit-feed) uses one projection across existing access, ticket, action, tool and reveal tables. Driver ownership, Support assignment, Safety reader grants and invalid HTTP sessions share the `access_audit` writer. Missing actors remain unset. The existing home-address audit event and the workflow-specific audit writes are preserved.
- Action origin and body validation share one endpoint-to-event mapping. Admin and Support share the Workbench row component. The [restricted sample contact](../../../../data/samples/restricted_contacts.json) is seeded in SQLite and read only after the live reveal grant and assignment check. SQLite startup calls named migrations in the same order and keeps its existing transaction boundaries.
- **Passed** · `COPILOT_VERIFY_LITEPARSE_OCR=1 backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error --tb=short` ran 279 tests. Coverage includes legacy access-audit migration, normal anonymous sign-in probes, denied reads, the audit grant, safe feed fields, and a reveal with the contact row removed.
- **Passed** · `backend/.venv/bin/python ci/smoke.py`, plus `npm run build` and `npm test` from `frontend/`. Chrome verified shared Workbench columns and row selection, existing approval flows, and restricted reveals against isolated data.
- **Passed** · `npm run seed` migrated the local SQLite database. A read-only comparison with the backup confirmed the existing audit history, tickets and accounts were preserved, and foreign keys passed. Restarted the local API after seeding.

The React audit view, end-to-end correlation, operational metrics and remaining denial coverage are open under RHC-026.

## Operations router consolidation

- `routers/operations/incidents.py` now handles `POST /events`, `GET /incidents` and `GET /incidents/{incident_id}/payments`. Event intake still requires the ingestion identity, and incident reads still require Support access.
- **Passed** · `backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/test_ingest.py tests/test_incidents.py tests/test_payments.py -q -W error --tb=short` ran 27 tests. The renamed documentation link and `git diff --check` passed.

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
