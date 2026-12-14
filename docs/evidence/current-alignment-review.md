# Current assignment and implementation alignment

**14 December 2026 · Review of the current working tree**

Compared the [assignment](../../AI-Powered_Ride-Hailing_Trust_Safety_and_Support_Copilot.pdf), pp. 1–7, with the current docs, code, local runtime database and recorded evidence. The working tree includes the uncommitted Ticket rename.

## Assignment → documents

| Area | Finding |
| --- | --- |
| Required workflows and six sample questions | Discovery, PRD FR-01–10 and the six assignment examples cover ingestion, incident ranking, fare and route evidence, Safety triage, licence review, controlled actions and address refusal. [PRD](../PRD.md#5-functional-requirements) · [Examples](../USER_JOURNEYS_AND_DATA.md#six-assignment-examples) |
| Data model | Ticket is the project name for the assignment's support or safety case. The [sketch view](../ENTITY_RELATIONSHIPS.md#data-model-sketch) records all six sketch entities, with inferred cardinalities. The optional trip link allows tripless S1 intake. The charge-specific refund link is a proposal. The [minimum contracts](../PRD.md#81-minimum-data-contracts-fr-01-fr-11-fr-18) still call out required fields and keep evaluation labels offline. |
| Safety, privacy and authority | The docs preserve the 60-second S1 target, restricted human routing, three leakage destinations, six assignment denials, audited UI unmasking and independent approval. The provisional clock starts at validation. The evidence plan also asks for ingress-to-receipt and validation-to-receipt measurements. |
| Prototype versus production | The [architecture](../ARCHITECTURES.md) and [seven ADRs](../ADR.md) retain local and production differences, four specialists, sizing, privacy boundaries and availability targets. Full A2A, broader fraud and real external actions have explicitly defined production or extension scope. |
| Dataset and release | V4's 112,901 records include the approved temporal holdout. The variance is recorded. Release notes, actual coverage matrix, risk register, exceptions and timed demonstration are tracked in RHC-035–037. [Volume](../DATA_GUIDE.md#v4-volume-for-release-reporting) · [Release checklist](../TASKS.md#release-checklist-for-rhc-035-and-rhc-036) |

## Documents → current code

| Workflow | What exists | Gap or next check |
| --- | --- | --- |
| Tickets and intake | Source uses `/tickets`, `ticket_id`, SQLite `tickets` and `TKT-` IDs. Startup migrates legacy rows and links. The workbench lists assigned support tickets. | The logical Ticket sketch includes title, workflow status and creation timestamp. The physical Ticket row currently has ID, category, access label and assignee. Description and rider report time are stored separately. Ticket priority is projected from Safety severity. |
| Fare, GPS, retrieval and incidents | Local fare evidence and citations, coarse map, scoped fare chat, Fraud GPS handoff, ranked incidents and affected rider reconciliation are implemented. The browser layout includes Support and Safety queues. | The active local database contains demo evidence only. V4 development import and incident correlation were exercised in the isolated replay suite. The live incident demo needs the separate development data import. |
| Safety and compliance | Direct S1 routing, a restricted read-only queue, advisory screening, guidance and scoped licence OCR API match documented prototype paths. | Claim, acknowledgement and complete operator review workflow remain open. Licence OCR needs supported macOS and optional dependencies. Earlier native OCR evidence remains in RHC-019. |
| Sensitive actions | `GET /actions`, draft and submission endpoints, and `POST /actions/{action_id}/decision` support two proposals with separate grants, version checks and audit. | The simulator, notifications and reversal are still RHC-021. The React approval and licence screens are still RHC-024. The Docs' architecture API table mixes current and target routes, including `/approvals`, plural `/decisions`, `/reversals`, `/unmask` and `/audit`. Label those as target or use the actual route in the live API guide. |
| Drivers, security and observability | Authentication, revocation, assignment checks and focused privacy and audit tests exist. | Driver-owned trip and earnings routes, UI-only unmasking, full protected traces and the consolidated nine-denial audit remain RHC-024–028. A denial on an existing endpoint does not substitute for the Driver ownership walkthrough. |
| Release gates and drills | Local smoke and focused fallback/replay tests exist. | Complete promotion gates, holdout quality scoring, combined outage drill, rollback and load evidence remain pending. The real panel pack remains blocked. See [verification status](index.md). |

## Runtime and handoff

- Read-only inspection found the running demo database still using the legacy `cases` table with 11 `C-` IDs. The API was listening on port 8765. Restart the updated API to apply the tested startup migration.
- The renamed router and ID helper are untracked. Include both in the next local commit so a clean checkout can run the new API.
- The existing assignment alignment evidence has a truncated row in the working copy. This review records the current outcome independently.

## Verification

- Backend regression suite passed with 252 tests and one skipped. Command was `backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error --tb=short`.
- Frozen dataset and development pipeline verification passed with 26 tests. Command was `backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/verify_pipeline.py tests/verify_dataset.py -q -W error --tb=short`.
- Verified 454 local paths and anchors in the primary docs. `git diff --check` passed.
- Browser and native OCR results cited here are from existing evidence. This review left the running app and its database in place.
