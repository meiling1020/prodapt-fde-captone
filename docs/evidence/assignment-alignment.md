# Assignment alignment review

**14 December 2026 · Documentation review**

Compared the current capstone docs with the corrected [assignment PDF](../../AI-Powered_Ride-Hailing_Trust_Safety_and_Support_Copilot.pdf), pp. 1–7. Status below describes documented coverage and recorded evidence. This review checked the workspace and existing records. It did not rerun the app, datasets or release gates.

## Requirements trace

| Assignment area | Current coverage | Evidence or remaining work |
| --- | --- | --- |
| Six sample questions, p. 1 | All six appear in Discovery and as UC-01–06 in the [journey guide](../USER_JOURNEYS_AND_DATA.md#six-assignment-examples). The ₹100 recommendation follows synthetic trip and policy evidence. Licence mismatch and suspension are separate scenarios. | RHC-027 tracks the combined replay and traces. |
| Required working slice, pp. 1, 5 | PRD FR-01–10 cover the four core source types, ranked incidents, dispute reconstruction and citations, restricted triage, privacy transformations and two controlled actions. [PRD requirements](../PRD.md#5-functional-requirements) | Local ingestion, ranking, fare, Safety, OCR and proposal checks are indexed. RHC-021 still owns simulated execution, verification, notifications and reversal. RHC-024 tracks the remaining review screens. |
| Full product scope, pp. 1–2, 5 | Hybrid search, authorised tools, all five console views and all four specialists are represented. PRD §4.1 describes later Fraud findings updating related cases. Internal handoff meets the selected prototype scope. Full A2A protocol is a project design choice. [Prototype and production scope](../PRD.md#4-release-scope) | One GPS investigation is documented. Broader fraud, zone anomalies, response judging, feedback and dashboard enhancements are open. End-to-end observability stays mandatory under NFR-09. |
| Privacy, access and approvals, pp. 2–3 | PRD §§6–7 cover the three leakage destinations, all six assignment denials, UI-only audited unmasking, Safety-team access and independent approval. The prototype adds three Admin denials. Refund and suspension are the selected working actions. Production disclosure requires legal approval and a valid request reference. [Privacy requirements](../PRD.md#7-privacy-and-security-requirements) | Focused checks exist. Consolidated release security evidence is tracked in RHC-028. |
| Resilience, gates and load, pp. 2–5 | EV-02–06 cover panel remediation, blocked and corrected runs in all three gate categories, dependency failures, rollback and load. NFR-06 includes scaled GPS, 1,000 tickets in ten minutes and 50 concurrent users. [Release evidence requirements](../PRD.md#12-resilience-and-release-evidence) | Panel pack is blocked. Three promotion pairs, full recovery drills and measured load are pending. See RHC-030–034 in the [task list](../TASKS.md). |
| Dataset and contracts, pp. 4–5 | NYC TLC and Bitext, frozen temporal holdout, synthetic enrichment and the minimum trip, case and action contracts are documented. `CASE_RECORD.category` maps to the assignment's `type` field at the boundary. The linked trip is optional for urgent intake. [Data guide](../DATA_GUIDE.md) · [Entity relationships](../ENTITY_RELATIONSHIPS.md) | V4 contains 40,000 NYC development trips and 10,000 NYC holdout trips. Its 112,901 input records exceed the approximate 100,000 target by 12,901, including the holdout. The evidence records this variance. [V4 counts](tasks/RHC-008C/README.md) |
| Scale, availability and operations, pp. 3–5 | Architecture separates local SQLite from regional PostgreSQL, partitioned GPS streams, safety failover, retention, residency and scoped disclosure. It records scale and availability as design targets. [Production sizing and operations](../ARCHITECTURES.md#6-production-sizing-and-operations) | Local results cannot establish production scale or availability. The complete protected trace and metrics view remain in RHC-026. |
| Submission and demonstration, pp. 6–7 | Prototype and production architecture, trust boundaries, seven ADRs, startup instructions and an evidence index exist. EV-07–08 and RHC-035–037 define the remaining release package and rehearsal. [Release checklist](../TASKS.md#release-checklist-for-rhc-035-and-rhc-036) | Final scope by actual coverage, release notes, residual risks with owners, exceptions, clean-run reproduction and the timed demo remain pending. |

## Documentation fixes to carry into release

1. **README contract and reproduction.** The README links to the test and data guides. It still needs a clearly labelled schema-extension section and explicit dataset regeneration and test entry points to satisfy PDF pp. 5–6 and FR-18. Keep the detailed replay in the linked guides. RHC-036 already owns this.
2. **S1 measurement boundary.** The PDF says route to a human within 60 seconds. The prototype scores from validated intake to durable receipt in the restricted human queue and reports validation delay separately. Human acknowledgement is a separate measure. The earlier receipt-based start remains open in the decision log. Show ingress, validation and queue receipt in the drill evidence so a reviewer can compare both elapsed times. [PRD measurement boundaries](../PRD.md#9-non-functional-requirements) · [Open refinements](../CLIENTS.md#open-refinements-after-gate-1)
3. **Dataset variance.** Carry the exact development and holdout counts into release notes. The PDF uses an approximate total and the wider temporal holdout is approved project scope. Preserve frozen inputs. [Decision log](../CLIENTS.md#approved-assumptions-and-scope-decisions)
4. **Historical configuration.** RHC-019 evidence mentions the earlier ADM-02 compliance seed. The current demo uses ADM-01 with all Admin grants. Keep the dated evidence for its original run and use the current Developer Guide for reproduction. [Current accounts](../DEVELOPER_GUIDE.md#try-the-protected-case)

**Result.** The edited documents cover the problem statement at the requirements and design level. Release verification and packaging remain open as recorded in the task list.

## Documentation updates applied

| Finding | Change |
| --- | --- |
| README contract and reproduction | Added backend and frontend test commands, v3-to-v4 regeneration and verification commands, and a schema-extension table checked against the validation contracts and action API. Clean-environment release reproduction remains in RHC-036. |
| S1 timing | Added instructions to report ingress-to-validation, validation-to-durable-receipt and total elapsed time in the PRD and the outage and load tasks. Human acknowledgement has its own timestamp. The provisional acceptance boundary stays at validation. |
| Dataset variance | Added the development, temporal holdout and synthetic counts to the Data Guide and linked them from the release checklist. Matched the local v4 manifest. Its total is 112,901. Frozen data was kept as supplied. |
| Historical OCR configuration | Annotated the dated evidence with the current ADM-01 replay path while retaining the original ADM-02 run. |
| Release traceability | Corrected RHC-032 to partial in the task list and evidence index. The existing ingestion replay and reviewer-unavailability checks do not cover the complete outage and recovery drill. |
| Case category mapping | Clarified that intake retains the submitted type on the restricted report and stores the effective Safety category on the case when danger overrides the submitted category. |

### Verification for the documentation updates · 14 December 2026

- Backend suite passed with 251 tests and one skipped. Command was `backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error`.
- `npm run build` passed from `frontend/`. Browser tests, dataset regeneration and release drills were outside this documentation verification.
- Checked 556 local links and anchors across 21 documents. `git diff --check` passed.

## Docs-to-code comparison · 14 December 2026

This snapshot records the working tree and local runtime during the second review. The table and runtime notes reflect that review date. Later changes are tracked in the [task list](../TASKS.md) and the [evidence index](index.md).

| Workflow | What exists | Gap or next check |
| --- | --- | --- |
| Tickets and intake | Source uses `/tickets`, `ticket_id`, SQLite `tickets` and `TKT-` IDs. Startup migrates legacy rows and links. The workbench lists assigned support tickets. | The logical Ticket sketch includes title, workflow status and creation timestamp. The physical Ticket row currently has ID, category, access label and assignee. Description and rider report time are stored separately. Ticket priority is projected from Safety severity. |
| Fare, GPS, retrieval and incidents | Local fare evidence and citations, coarse map, scoped fare chat, Fraud GPS handoff, ranked incidents and affected rider reconciliation are implemented. The browser layout includes Support and Safety queues. | The active local database contains demo evidence only. V4 development import and incident correlation were exercised in the isolated replay suite. The live incident demo needs the separate development data import. |
| Safety and compliance | Direct S1 routing, a restricted read-only queue, advisory screening, guidance and scoped licence OCR API match documented prototype paths. | Claim, acknowledgement and complete operator review workflow remain open. Licence OCR needs supported macOS and optional dependencies. Earlier native OCR evidence remains in RHC-019. |
| Sensitive actions | `GET /actions`, draft and submission endpoints, and `POST /actions/{action_id}/decision` support two proposals with separate grants, version checks and audit. | The simulator, notifications and reversal are still RHC-021. The React approval and licence screens are still RHC-024. The Docs' architecture API table mixes current and target routes, including `/approvals`, plural `/decisions`, `/reversals`, `/unmask` and `/audit`. Label those as target or use the actual route in the live API guide. |
| Drivers, security and observability | Authentication, revocation, assignment checks and focused privacy and audit tests exist. | Driver-owned trip and earnings routes, UI-only unmasking, full protected traces and the consolidated nine-denial audit remain RHC-024–028. A denial on an existing endpoint does not substitute for the Driver ownership walkthrough. |
| Release gates and drills | Local smoke and focused fallback/replay tests exist. | Complete promotion gates, holdout quality scoring, combined outage drill, rollback and load evidence remain pending. The real panel pack remains blocked. See [verification status](index.md). |

### Runtime and handoff at the time of review

- Read-only inspection found the running demo database still using the legacy `cases` table with 11 `C-` IDs. The API was listening on port 8765. Restart the updated API to apply the tested startup migration.
- The renamed router and ID helper are untracked. Include both in the next local commit so a clean checkout can run the new API.

### Verification for the docs-to-code comparison · 14 December 2026

- Backend regression suite passed with 252 tests and one skipped. Command was `backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error --tb=short`.
- Frozen dataset and development pipeline verification passed with 26 tests. Command was `backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/verify_pipeline.py tests/verify_dataset.py -q -W error --tb=short`.
- Verified 454 local paths and anchors in the primary docs. `git diff --check` passed.
- Browser and native OCR results cited here are from existing evidence. This review left the running app and its database in place.
