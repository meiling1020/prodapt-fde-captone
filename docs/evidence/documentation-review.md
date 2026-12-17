# Documentation review

| Document | Change | Verification |
| --- | --- | --- |
| [README](../../README.md) | Reduced from 177 to 80 lines. Kept setup, both demo roles, expandable diagrams and a compact project map. Used the developer guide for detailed walkthroughs. | Local paths and anchors resolved. Setup script names matched the frontend manifest. |
| [Developer guide](../DEVELOPER_GUIDE.md) | Reduced from 127 to 106 lines. Linked to the README for first setup and kept HTTPS recovery, account seeding, Support and Safety walkthroughs, and test commands here. | Local paths and anchors resolved. Script names and referenced command files checked. |
| [Developer reference](../DEVELOPER_GUIDE.md) | Streamlined authentication, intake, Safety, fare, OCR and model guidance. Kept endpoints, examples and expected outcomes. | All 43 local links resolved. Headings and fenced examples match the baseline. |
| [Data guide](../DATA_GUIDE.md) | Added a version and workflow table. Shortened dataset assumptions, import, replay and streaming guidance. | All 30 local links resolved. Headings and fenced commands match the baseline. Checked the generator version choices and the event batch limit in source. |
| [User journeys and data](../USER_JOURNEYS_AND_DATA.md) | Reduced from 718 to 641 lines. Replaced five overlapping flowcharts with steps and shortened the introduction. Kept the combined role image and the three diagrams for fare decisions, Safety routing and approvals. | All 38 local links resolved. Confirmed all 23 use cases, headings, images and fenced JSON examples against the baseline. |
| [UI design reference](../UI_DESIGN_REFERENCE.md) | Corrected live Workbench navigation and seeded Admin access. Shortened the notes around planned screens. | All 68 local links and image paths resolved. Confirmed all 23 indexed use cases and existing images. Cross-checked current navigation and default demo grants in source. |
| [Entity relationships](../ENTITY_RELATIONSHIPS.md) | Shortened the descriptions of case fields, reporting, accounts and production extensions. | All 7 local links resolved. Checked the three diagrams for a single case entity, five categories and embedded follow-up messages. |
| [Architecture](../ARCHITECTURES.md) | Reduced from 434 to 398 lines. Removed repeated project tree, demo walkthrough and schedule details. Kept the prototype and production comparison, access rules, sizing and verification targets. | All 35 local links resolved. Section headings and six Mermaid diagrams match the baseline. |
| [Architecture decisions](../ADR.md) | Broke dense decisions into bullets and condensed the storage and verification rationale. | All 25 local links resolved. Confirmed all seven decision headings and the fare rule table. |
| [Discovery](../DISCOVERY.md) | Reduced from 4,015 to 3,061 words. Condensed the agent, triage and privacy explanations. Linked the delivery schedule to the approved 4–7 day plan. | All 12 local links resolved. Confirmed headings, functional requirement IDs, S1–S4 table, acceptance scenarios and dataset section against the baseline. |
| [Client decisions](../CLIENTS.md) | Turned the gate summary into bullets and updated open questions to point to existing prototype rules and local evidence. | All 14 local links resolved. Confirmed approved decision IDs, open question IDs and the approval history against the baseline. Checked the updated defaults against PRD §14. |
| [PRD](../PRD.md) | Put scope and the current planning window up front. Turned dense role, Safety, approval and recovery explanations into shorter steps. Reduced prose while keeping the approved requirement tables. | All 10 local links resolved. Compared all 245 table lines, headings and fenced examples against the baseline and verified an exact match. Reviewed edited prose for immediate S1 routing, separate acknowledgement, independent approval and rollback evidence. |
| [Delivery plan](../PLANS.md) | Shortened the schedule, reassessment and time-shortfall instructions. Kept estimates and release checklists. | All 12 local links resolved. Headings, tables and fenced examples match the baseline. |
| [Task list](../TASKS.md) | Put current progress and the next task up front. Moved 28 historical forecasts and checks into [delivery checkpoint history](delivery-checkpoints.md) and linked it from the evidence index. | All 64 task-list links, 29 history links and 35 index links resolved. All 59 task rows and existing section headings match the baseline. History text matches the baseline after adjusting relative paths. |
| [Prompt guide](../PROMPTS.md) | Condensed common instructions and linked the approved plan, PRD and architecture for current scope and targets. | Confirmed all 16 copyable prompt blocks match the baseline verbatim. |
| [Engineering guide](../../AGENTS.md) | Tightened the task handoff and S1 wording. Updated setup and test references to the current guides. | Checked local paths and anchors. Reviewed the edit against existing commit, authorisation and escalation requirements. |

- Review date is 14 December 2026.
- Across the README and Developer Guide, 68 local links and anchors resolved. `git diff --check` passed.
- Verification covered documentation. Application tests and demo commands were not run for these editorial changes.

## Completion check

- The review log covers README, AGENTS and all 14 top-level documents under `docs/`.
- Verified 526 local links and anchors across the 16 primary documents and three evidence documents. `git diff --check` passed.
- Per-document checks above record the requirements, examples, diagrams, task rows and history retained during the review.

## Support workbench terminology

**14 December 2026 · FR-09 and FR-10**

- The Support workbench shows **Support tickets** and **Ticket ID**. Refresh, empty-state and chat copy use ticket terminology. The restricted queue uses **Safety report**.
- Updated the README, Developer Guide, UI reference and user journey guide. The client still uses the Case API and the existing `C-101`-style IDs.
- **Passed** · `npm run build` and `npm test` from `frontend/`. Chrome verified the Support tab, Ticket ID header and Safety report header, and exercised the existing fare, privacy and restricted-queue paths.
- **Passed** · `git diff --check` for the changed files.

## Ticket terminology across the API and database

**14 December 2026 · FR-09 and FR-18**

- The runtime entity is Ticket. The API uses `/tickets`, `ticket_id` and `follow_up_ticket_id`. SQLite uses the `tickets` table and renamed foreign-key columns. The restricted view still labels records **Safety report**.
- Startup migrates existing SQLite files in place. IDs, relationships, receipt timestamps and approval versions keep their original values. The importer reads the original `case_id` keys from frozen datasets. Older proposal snapshots remain readable and approve or replay under their original version.
- Updated the API examples, entity diagrams, engineering guidance and user-facing walkthroughs. Older evidence retains the vocabulary of the original runs.
- **Passed** · Backend regression suite, 252 passed and one skipped. Frozen dataset verification, 18 passed. Development replay, eight passed. Frontend build and Chrome workbench test passed.
- **Passed** · Migrated a temporary copy of the existing SQLite database and reopened it. The migration retained 11 tickets, 11 restricted reports, six Safety queue rows and 22 audit events. SQLite reported no foreign-key violations. A separate approval test covered an older snapshot and its unchanged version.
- The live database was left for the normal startup migration. Stop the old backend before starting the updated one.

## Ticket ID prefix and data model sketch

**14 December 2026 · FR-09 and FR-18**

- Ticket IDs now use `TKT-` and keep their existing suffix. Startup migrates existing IDs, linked SQLite columns and dispute references in the event ledger in one transaction. Frozen import files and existing approval versions keep their original representations.
- Reviewed the user's Ticket, Trip, Driver, Audit, Payment and Refund sketch. The entity guide records the optional ticket-to-trip link, charge-specific refunds, Safety severity, versioned licence evidence and restricted GPS. The sketch review did not add new operational tables.
- **Passed** · Backend regression suite, 252 passed and one skipped. Focused approval and ingestion checks, 18 passed. Frozen data and development replay, 26 passed. Frontend build and Chrome workbench check passed.
- **Passed** · A temporary copy of the existing demo migrated, retained fare evidence and the TKT-205 to TKT-204 Safety link, reseeded and reopened with valid foreign keys. The live API was still listening, so its database was left for startup migration after restart.
- **Passed** · Primary document paths and anchors resolved. `git diff --check` passed.

## Ticket record alignment with the sketch

**14 December 2026 · Data model review**

- Added the sketch’s title, description, priority, status and creation timestamp to the logical Ticket record alongside ID and category. Kept the optional trip link and documented where current storage holds protected details.
- Specified that ticket priority displays S1–S4 from the Safety review. Dedicated ticket title and status remain target fields.
- **Passed** · Rendered all three Mermaid diagrams and checked all seven sketch fields in the Ticket diagram. `git diff --check` passed.

## Complete sketch view

- Added one diagram with Ticket, Trip, Driver, Audit, Payment and Refund and all 29 original field entries. Marked the optional Ticket → Trip and charge-specific Refund → Payment links as proposals. Preserved the Driver and Audit placeholders.
- **Passed** · Rendered all four Mermaid diagrams, checked each original field against its entity and ran `git diff --check`.

## Completed data model sketch for review

- Resolved the sketch's Driver and Audit placeholders. Kept the six original entities and added the Safety review, licence submission and action approval relationships needed to explain the workflows.
- Documented optional trip linkage, charge-specific refunds, protected fields, proposed ticket statuses and independent approval. These are design choices for review.
- **Passed** · Rendered all four Mermaid diagrams and verified all nine entities in the completed sketch. `git diff --check` passed.

## Approved model consolidation

- Recorded the user's approval and made the completed model the sole diagram in the entity relationship document. Consolidated unique Safety, incident, assessment, approval and storage details into short notes.
- **Passed** · The retained Mermaid source matches the reviewed diagram exactly. The existing `#data-model-sketch` link remains valid. `git diff --check` passed.

## Backend workflow packages · 14 December 2026

- Moved 18 modules into [workflow packages](../ARCHITECTURES.md#backend-workflow-packages) and updated imports, fixture paths and documentation links. Auth and model generation stay at the top level of their respective directories.
- **Passed** · Compared all 29 router declarations and their prefixes with commit `a3556adc`. Checked 26 workflow documentation links and `git diff --check`.
- **Passed** · `COPILOT_VERIFY_LITEPARSE_OCR=1 backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error --tb=short` passed all 271 tests. `backend/.venv/bin/python ci/smoke.py` passed.
- **Passed** · `npm run build` and `npm test` from `frontend/`. The browser test used a temporary backend and database for sign-in, durable Rider intake and protected Workbenches.
- **Passed** · Renamed the [Rider intake router](../../backend/app/routers/tickets/intake_reports.py) to `intake_reports.py`. All 21 intake tests passed, and the old module references were removed.
- **Passed** · Before committing, reran all 271 backend tests with local OCR enabled after the rename. Verified the README and evidence links and confirmed the dated docs-to-code review is indexed once under [assignment alignment](assignment-alignment.md).

## Developer reference implementation review · 16 December 2026

| Feature page | Verified against the implementation |
| --- | --- |
| [API setup and regional views](../reference/API_AND_REGIONS.md) | Health response, HTTPS and session handling, request headers and regional route scope. Clarified where the headers apply. |
| [Rider reports and Safety](../reference/RIDER_REPORTS_AND_SAFETY.md) | Report schema, idempotency, deterministic routing, current reviewer selection, queue visibility, advisory suggestions and versioned severity decisions. Updated the assignment walkthrough to use the assigned reviewer. |
| [Fare disputes and GPS](../reference/FARE_AND_GPS.md) | TKT-101 evidence and refund amount, imported fare reconstruction, route quality and Fraud handoff. Corrected the description of clarification and denial in Support chat. |
| [Incidents and payment impact](../reference/INCIDENTS.md) | Event-time grouping, cross-zone roll-up, cause assessment, city permissions and duplicate settlement reconciliation. Clarified the `timeout_retry` roll-up and payment-key check. |
| [Driver records and licence review](../reference/DRIVER_AND_LICENCES.md) | Ownership and published-trip checks, masked preview, timed reveal, local OCR and evidence-versioned decisions. |
| [Refund and suspension approvals](../reference/APPROVALS.md) | Proposal, decision, withdrawal, simulated execution and reversal. Documented the distinct approval grants for refunds and suspensions. |
| [Backend settings and model assistance](../reference/BACKEND_AND_MODELS.md) | Setting names, defaults, provider order, separate chat budget, rejection and rules-only paths. Model-provider checks used local test fixtures. |
| [Policy search](../reference/POLICY_SEARCH.md) | BM25 and MiniLM retrieval, ledger policy versus PDF indexing, citations and filtering after concurrent evidence updates. |
| [Access, privacy and audit](../reference/ACCESS_AND_AUDIT.md) | Contract validation, scoped read-only tools, privacy projections and audit filters. Clarified regional metrics and the two timestamp fields used for city counts. |

- **Passed** · `LANGSMITH_MONITORING=false COPILOT_VERIFY_LITEPARSE_OCR=1 backend/.venv/bin/python -m pytest -c backend/pyproject.toml -q -W error --tb=short tests tests/verify_pipeline.py` ran 531 tests, including real local OCR and the development replay. An earlier run used the retired monitoring setting and emitted export warnings. The reported run used the current setting with export disabled.
- **Passed** · `npm run build` and `npm test` from `frontend/`. The browser suite used a temporary HTTPS API and SQLite database.
- **Passed** · `uv sync --project backend --locked --offline --check --extra ocr` found no environment changes. Checked the OCR download command with local CLI help and used the installed weights for the end-to-end test.
- **Passed** · The incident CLI returned five synthetic incidents in a temporary database. Bengaluru Payments showed 120 alerts, 2,400 tickets and payment outage as the top hypothesis. The local search command reported 384 dimensions, and PDF indexing reconciled 55 SQLite vectors from 13 PDFs using a temporary index.
- **Passed** · `PYTHONPATH=backend backend/.venv/bin/python -m scripts.evaluation.evaluate_quality retrieval` ranked the expected clause first for 16 of 16 answerable queries and withheld a match for four of four unsupported queries in both BM25 and hybrid modes.
- **Passed** · Verified 104 local links, 33 documented method and path references against FastAPI OpenAPI, three fenced JSON examples and `git diff --check`.
- **Untested** · Live OpenAI, Ollama and Pinecone requests, fresh model downloads and production services. This review used local code, synthetic fixtures and installed MiniLM and OCRia-nano weights.

## Combined developer documentation · 16 December 2026

- The [developer guide](../DEVELOPER_GUIDE.md) is the shared index for 11 feature pages. Each page contains the relevant walkthrough and technical details. The former standalone reference page was removed after its links were migrated.
- **Passed** · Verified 238 local link and fragment occurrences during the reorganisation and checked for remaining references after removing the old page. Confirmed that all 28 fenced commands and examples match the previous pages, both incident diagrams resolve on the [Incidents page](../reference/INCIDENTS.md), and the Developer Guide section anchors remain available. `git diff --check` passed.
- **Untested** · Application workflows were outside this documentation-only reorganisation. The commands and examples were moved without execution changes.

## Evidence task folder names · 16 December 2026

- **Passed** · Renamed all 40 task directories using their IDs and names from the [evidence index](index.md). Verified 284 local links and fragments, retained all 113 evidence files and confirmed that the 72 non-Markdown artifacts are byte-identical.
- **Passed** · The updated Random Forest evaluator path loaded all 100 draft Safety labels with the existing loader and matched every cohort case ID. Model training and application workflows were outside the scope of this path change.

## Feature workflow diagrams · 17 December 2026

- Added eight SVG walkthroughs for fare disputes, GPS handoffs, Rider intake and Safety routing, outcome replies, licence review, action approvals, policy retrieval and incident payment checks. The respective feature pages include the diagrams alongside the matching API walkthroughs.
- **Passed** · Checked the endpoints, decision conditions, state fields and calculation examples against the backend. All eight embedded images resolved and passed XML validation. Chrome confirmed that labels fit after adjusting card spacing and shortening one policy label. `git diff --check` passed.
- **Untested** · Application tests were outside this documentation-only change.
