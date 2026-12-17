# RHC-025 · Driver-owned trips and earnings

14 December 2026 · Passed locally · FR-14, NEG-02, SEC-04

- [Driver views](../../../../frontend/src/Driver.tsx) use the signed-in account and published trip ownership through the [Driver API](../../../../backend/app/routers/drivers.py). The trip response includes coarse zones and UTC pickup and drop-off times. The earnings response uses a separately recorded amount from the [synthetic seed](../../../../data/samples/driver_records.json).
- The API suite seeds the records twice, then reads the owner list and detail for T-401 and E-401 through a real session. It checks the exact response fields, denies non-Drivers, rejects inactive accounts and HTTP, and conceals earnings tied to an unpublished trip.
- Changed trip and earnings references and equivalent missing references each return HTTP 404 with `Record unavailable.`. SQLite contains one `access_denied` event per lookup with `ownership_check_failed` and the resource type. The audit record excludes the supplied reference. Chrome follows both owner links and verifies the same message and absence of any data table on altered links.

## Verification

Run the backend commands from `capstone/` and the frontend commands from `frontend/`.

| Command | Result |
| --- | --- |
| `backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/reviews/test_drivers.py -q -W error --tb=short` | Passed, 3 Driver API tests using temporary SQLite. |
| `COPILOT_VERIFY_LITEPARSE_OCR=1 backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error --tb=short` | Passed, 274 backend tests. |
| `backend/.venv/bin/python ci/smoke.py` | Passed, offline smoke including the Driver fixture in the build hash. |
| `npm run build` and `npm test` | Passed, TypeScript, Vite and one Chrome integration suite covering Driver and earlier workflows on a temporary backend and database. |
| `git diff --check` | Passed. |

The checks used local fixtures and made no changes to the running app's database. Live earnings integration and payout calculation were outside this task. The protected audit view and cross-workflow tracing remain RHC-026. [Driver walkthrough](../../../reference/DRIVER_AND_LICENCES.md#try-the-driver-views)

## Local seed follow-up · 14 December 2026

- Added T-403 and T-404 and their earnings to the `npm run seed` fixture alongside T-401. The local database initially had none of these rows, and the running API returned a route-level 404.
- **Passed** · `npm run seed` populated the existing local SQLite database. Read-only inspection confirmed three published trips for D-100 and three linked earnings. Restarted only the API. The existing Vite proxy then reached the Driver endpoint and received the expected unauthenticated HTTP 401.
- **Passed** · The three Driver API tests and the Chrome integration suite verified all three owner entries and the cross-driver denials in isolated databases.

## Combined Driver page · 14 December 2026

- **Trips & earnings** opens one page with both lists. A trip or earnings detail link updates its own section and the other list stays visible.
- **Passed** · `npm run build`, `npm test` and the three Driver API tests. Chrome verified both lists on the same page and confirmed that changing a reference to a foreign or missing record hides the affected detail and keeps the Driver's other list visible.

## Driver sidebar grouping · 14 December 2026

- The **Trips & earnings** sidebar group contains **My trips** and **My earnings**. Each opens its own component and detail links continue to open their respective views.
- **Passed** · `npm run build` and `npm test`. Chrome verified the shared sidebar group, switching in both directions, and cross-driver denials in each view.

## Driver dashboard layout · 14 December 2026

- The Driver lands on one page with the separate **My trips** and **My earnings** components. The sidebar displays the signed-in identity and **Sign out**. Each component still handles its own list and detail requests.
- **Passed** · `npm run build` and `npm test`. Chrome verified the left and right placement on desktop, vertical stacking on a narrow screen, and denied details that leave the other component available.

## Joined trip and earnings table · 14 December 2026

- The Driver page shows one row per authorised trip. The **Earnings** column lists recorded entries joined by trip ID. It can show several entries for one trip, and a trip with no entry stays visible.
- **Passed** · `npm run build`, `npm test` and all three Driver API tests. Chrome verified exact trip and earnings pairings, two entries on one trip, a trip without earnings, detail links and cross-driver denials.

## Plain-text Driver IDs · 14 December 2026

- **Passed** · The joined table shows Trip IDs and Earnings IDs as plain text. Chrome confirmed the table has no links, opened owned details directly using `?trip=T-401` and `?earning=E-401`, and checked that foreign and missing references both return 404. `npm run build`, `npm test` and all three Driver API tests passed.

## Relational trips and zone catalogue · 14 December 2026

- Added `drivers` and `trips`, and enforced the Earnings → Trip foreign key. The startup migration backfills from the existing trip ledger. New trip ingestion stages both records in one transaction and the ledger still controls publication.
- `service_zones` and `trip_sources` are seeded from [geography.json](../../../../data/samples/geography.json), including coarse IDs from the downloaded NYC TLC zone lookup and separate synthetic codes. TLC codes 264 and 265 are excluded. Driver views, Support maps, trip tool responses and incident views read the catalogue.
- **Passed** · `npm run seed` migrated the existing local database. Read-only comparison with a backup confirmed the existing accounts, tickets, earnings and source events were preserved, and `PRAGMA foreign_key_check` returned no violations. The database now has 3 Driver records, 5 trips, 4 earnings, 269 zones and 4 source mappings. Restarted the local API after seeding.
- **Passed** · The backend regression suite ran 276 tests with local OCR enabled. The Driver checks cover a legacy database upgrade, an unlinked earning and withholding a deleted zone code. The v4 development pipeline (`backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/verify_pipeline.py -q -W error --tb=short`) passed all 8 tests.
- **Passed** · `backend/.venv/bin/python ci/smoke.py`, `npm run build` and `npm test`. The browser verified Driver and Support flows and cross-driver denials in an isolated database. Catalogue and evidence paths resolved, and `git diff --check` passed.

## Driver summary above the table · 14 December 2026

- The summary shows the number of visible trips, trips with earnings and recorded earnings totals by currency. The existing joined table remains below it. A direct detail URL limits the summary to the records shown on that page.
- **Passed** · `npm run build` and `npm test`. Chrome verified that the summary sits above the table and that four fixture trips, three with earnings, total INR 948.50. It also verified the trip detail subtotal and that denied detail URLs show neither summary nor table.

## Driver workflow simplification

- Trip and earnings routes share one query for published trips owned by the signed-in Driver. The earnings summary and table share the loading and error status.
- **Passed** · All five Driver tests in `tests/reviews/test_drivers.py`, `npm run build`, `npm test` and `git diff --check`.
