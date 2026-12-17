# RHC-022 · First React workbench

12 December 2026 · Passed locally in headless Google Chrome on macOS with Node.js 26.7.0 and npm 11.19.0. FastAPI used a temporary SQLite database, synthetic reports and the RHC-005 fare fixture. No external models, payment calls or production records.

## Replay

Use the [project setup](../../../reference/API_AND_REGIONS.md#run-locally) and [frontend prerequisites](../../../reference/CHECKS.md#frontend-checks). From `capstone/` run the following commands. The first install may need registry access. The verified repeat used the cached packages with `--offline`.

```sh
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error --tb=short
backend/.venv/bin/python ci/smoke.py
cd frontend
npm ci --no-audit --no-fund --offline
npm run build
npm test
```

All 39 backend tests and the smoke check passed. The locked frontend install, TypeScript check, Vite build and one integrated Chrome test passed. A separate `npm run dev` startup check returned the HTML over local HTTPS on port 5173. Stopping that short-lived check interrupted a background Vite transform. The browser suite ran the full application through Vite with FastAPI.

| Requirement | Browser observation |
| --- | --- |
| FR-12 | Signed-out C-101 and C-202 submissions showed receipts without the workbench, decision or safety routing. Support submitted a custom report and received manual review for missing evidence. |
| FR-13, SEC-04 | Invalid login failed. OP-01 remained signed in after reload. C-202 was concealed and OP-02 could not analyse C-101. Logout and a subsequent request without a session removed protected navigation. Admin and Driver landed on their own account views. |
| FR-09 | OP-01 saw ₹100.00, T-101, DEMO-FARE-v1 §2 and an independent approval step. Editing the case cleared the result. The workbench fit a 375-pixel viewport without horizontal overflow. |

The first browser attempt could not bind a local server with restricted permissions. The next run reached the result but failed an exact-text check because the next step and its heading shared an element. Giving the instruction a separate text element fixed the check. The final rerun also tested invalid login.

## Implementation and boundaries

The [frontend](../../../../frontend) adds React and React DOM for the interface, Vite for local HTTPS proxying and bundling, TypeScript and type packages for checks, and Playwright Core to drive installed Chrome. The [browser test](../../../../frontend/tests/workbench.test.mjs) uses the actual API. The [smoke workflow](../../../../../.github/workflows/capstone-smoke.yml) now runs the frontend build and test. README, task status and evidence index were updated.

Hosted CI and other browsers remain untested. The map illustration is decorative. Incident views, real route maps, chat, operational Admin and Driver views, and approval controls are later tasks.

[Simulated Rider form](report-preview.png) · [Protected Support result](work-preview.png)

## Dedicated sign-in and authenticated Rider reporting · 14 December 2026

- FR-12, FR-13, BR-12 and SEC-04 now cover the standalone sign-in page and the Rider-only report form. The backend uses the session to identify the Rider, checks trip ownership, creates the ticket and returns a receipt after commit. The assigned Support reviewer can read the original description in the ticket detail. Urgent reports enter the restricted Safety queue even when no trip can be linked.
- **Passed** · `COPILOT_VERIFY_LITEPARSE_OCR=1 backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error --tb=short`. All 262 tests passed, including unauthenticated and spoofed submissions, repeat submission with the same key, assignment checks and urgent routing with an unverified trip reference.
- **Passed** · `npm run build` and `npm test` from `frontend/`. Chrome verified standalone sign-in, invalid credentials, Rider reporting, assigned Support viewing, restricted Safety routing and sign-out.
- **Untested** · The running demo database and browser session were left in place. Seed the new Rider in the existing database using the [setup instructions](../../../reference/API_AND_REGIONS.md#try-the-protected-case).

## Demo Driver sign-in · 14 December 2026

- The standard seed creates D-100 using `COPILOT_DRIVER_PASSWORD` and can restore the previously retired demo identity with fresh credentials. Active accounts retain their passwords. The Driver role receives only its own-trip and own-earnings permissions.
- **Passed** · 263 backend tests with local OCR enabled and `npm test` from `frontend/`. The browser test signed in as D-100 using the standard seed. The backend test verified that restoring a retired D-100 invalidates its old session and accepts the newly configured password.
- The local demo database was left in place. Driver trip and earnings views and record ownership checks remain in RHC-025.

## Receipt and Workbench ticket ID · 14 December 2026

- The Rider receipt uses the same **Ticket ID** label as the Support workbench. The workbench now opens the newest assigned ticket by server creation time. The seeded fare dispute remains selectable in the table.
- **Passed** · 263 backend tests with local OCR, the frontend build and the Chrome workflow. Chrome checked that the ID shown on the Rider receipt matches the selected Support row and Ticket ID field after signing in as Support.

## Report persistence across an API restart · 14 December 2026

- **Passed** · `npm run build` and `npm test` from `frontend/`. Chrome submitted a Rider report through the HTTPS API. After the test dropped the committed response, retrying from the form returned the same Ticket ID. A separate SQLite connection found exactly one matching report and the correct Support and S1 Safety assignments.
- **Passed** · The same browser workflow restarted the API on the same SQLite file. Support opened the Rider's ticket and report details, and the Safety Admin saw the urgent ticket in the restricted queue. The Rider saw only their receipt and Support could not see the Safety ticket.
- **Passed** · `COPILOT_VERIFY_LITEPARSE_OCR=1 backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error --tb=short`. All 263 backend tests passed.
- The restart and write tests used an isolated database. The user's running service and database were left in place.

## Receipt lookup for Safety reports awaiting classification · 14 December 2026

- The receipt returns the ID from the saved ticket row after commit. The Safety queue accepts the exact receipt ID across all severity filters, including **Review**.
- **Passed** · A read-only lookup in the running demo database confirmed the reported receipt ID matched `tickets.id`, `restricted_reports.ticket_id` and `safety_queue.ticket_id`. The ticket belonged to the restricted Safety queue and had no severity assigned.
- **Passed** · The frontend build, Chrome workflow and 263 backend tests. Chrome verified the receipt IDs for Support, S1 and unclassified Safety reports against SQLite and opened the unclassified report by exact ID with the S1 filter active.

## Readable ticket IDs · 14 December 2026

- SQLite allocates short sequential IDs such as `TKT-001` for new intake reports. Number allocation, the ticket and its related records commit together. Existing and imported ticket IDs remain usable. A keyed retry preserves the receipt ID, including for a report created before the numbering change.
- **Passed** · All 264 backend tests with local OCR enabled. Coverage includes an occupied number, a retry of a pre-upgrade ticket, and concurrent retries.
- **Passed** · `npm run build` and `npm test` from `frontend/`. Chrome received `TKT-001`, `TKT-002` and `TKT-003`, matched each receipt against SQLite and reopened the reports after restarting the test API.
- The running service and database were left in place. Restarting the API enables the sequence for new tickets.

## Workbench list and detail panes · 14 December 2026

- The Support and Safety queues show the list on the left and the selected ticket details on the right at desktop widths. On narrow screens, the detail pane follows the list.
- **Passed** · `npm run build` and `npm test` from `frontend/`. Chrome verified both desktop layouts, the 375-pixel Support layout and the Rider-to-review workflow against the isolated API and SQLite database.

## SmartDesk ticket detail layout reference · 14 December 2026

- SmartDesk's ticket drawer informed the detail hierarchy. RideDesk keeps the side-by-side desktop layout and shows the ticket ID, title, status and report or Safety guidance before the review actions.
- **Passed** · `npm run build` and `npm test` from `frontend/`. Chrome verified that selecting a Support ticket displays its assigned Rider report immediately, and that the Safety detail header and restricted actions work in the existing queue. The test used the real API and isolated SQLite database.

## Workbench detail toggle · 14 December 2026

- Clicking the open row collapses the detail pane in either queue. Clicking the row or pressing Enter on its Ticket ID reopens it. The list uses the available width while details are closed.
- **Passed** · `npm run build` and `npm test` from `frontend/`. Chrome verified closing and reopening both panes, including keyboard activation in Support, while exercising the real API and isolated SQLite database.

## Safety-only Admin Workbench and Agent chat · 14 December 2026

- The Admin Workbench opens directly to the restricted Safety queue. The ticket header opens the assigned agent's chat. Support uses the existing scoped fare questions. Safety uses the recorded severity, policy steps and acknowledgement data from the selected ticket's read-only MCP tools.
- **Passed** · All 265 backend tests with local OCR enabled, plus `npm run build` and `npm test` from `frontend/`. Chrome verified ticket-scoped Support and Safety questions and cleared the Safety chat on ticket change. Backend checks covered role and assignment denials, unsupported questions and unchanged acknowledgement state.

## Consistent Workbench columns and timestamps · 14 December 2026

- Support and Safety share the same seven columns. Support displays the server's ticket creation time as its queue receipt, and Safety displays the recorded queue receipt. Workbench timestamps use `DD/MM/YYYY HH:MM:SS` in UTC.
- **Passed** · All 265 backend tests, `npm run build` and `npm test`. Chrome verified the exact column order, assignments and rendered UTC dates for both queues.

## Unified Admin ticket list and column filters · 14 December 2026

- The Admin Workbench lists ordinary ticket metadata for Admins with the Support grant alongside Safety tickets available under the Safety grant and assignment rules. Ordinary ticket originals and protected actions continue to use their assigned-ticket checks.
- **Passed** · `npm run build` and `npm test`. Chrome checked both ticket types in one Admin list, combined category and assignment filters, Safety selection by severity and ID, and horizontal scrolling with the detail pane open.
- **Passed** · All 266 backend tests with local OCR enabled. The Admin list checks rejected non-Admins, limited a Safety-only Admin to Safety rows, and excluded a report assigned to another eligible Safety Admin.

## Floating ticket conversation · 14 December 2026

- The bottom-right chat launcher uses the selected ticket's existing MCP-backed Support or Safety endpoint. Chat keeps multiple turns in browser memory for that selection. Changing tickets clears the conversation. The API still receives only the current question and its ticket reference.
- **Passed** · `npm run build` and `npm test`. Chrome verified multiple fare questions and citations through the local API, rejected a private question, checked the mobile panel bounds and Escape, and verified separate Safety chat and ticket switching.

## Natural Support Agent follow-ups · 14 December 2026

- The Support chat recognises natural fare, refund and policy wording. A short question such as “Why?” uses the prior recognised topic for the selected ticket. The server reads current evidence through MCP, returns citations, and skips model guidance for chat. If the tool evidence is missing, the answer explains the gap. Reassignment and unsupported requests remain denied.
- **Passed** · All 269 backend tests with local OCR enabled, `npm run build` and the Chrome workflow. Tests checked the natural refund wording and its contextual explanation, citation reuse from verified evidence, denied access, missing evidence, and that Support chat bypasses optional model guidance.

## Category tabs, ticket overview chat and Admin deletion · 14 December 2026

- Both lists filter by category tabs above the table. Support Agent chat uses a metadata-only MCP task for ordinary ticket summary, status and assignment. Fare evidence and Safety guidance continue to require the relevant ticket assignment.
- Admin deletion marks the ticket as deleted and writes a single audit event in the same SQLite transaction. The original and linked records are retained. Unacknowledged Safety reports and tickets with pending or active actions stay in active views.
- **Passed** · 271 backend tests with local OCR enabled, `npm run build` and `npm test`. Chrome verified category tabs, non-fare and Admin chat, deletion confirmation and exclusion after a refresh. Backend checks verified deletion retries, retained records, hidden deleted tickets, access denials and blocked deletion during active work. Writes used an isolated test database.

## Delete endpoint startup recovery · 14 December 2026

- The running local API predated the delete route. Restarted it against the same SQLite file and verified that the route was registered, the frontend proxy reached it, and the new column existed. The verification made no live deletions.
- **Passed** · `npm run build` and `npm test`. Chrome simulated a missing delete route, confirmed the specific restart message, and successfully deleted the synthetic ticket through the isolated API on retry.
