# Implementation tasks

**Gate 3 · Approved** · [4–7 day plan](PLANS.md) · [PRD](PRD.md) · [Architecture](ARCHITECTURES.md) · [ADRs](ADR.md) · [Journeys and fixtures](USER_JOURNEYS_AND_DATA.md)

Use [AGENTS.md](../AGENTS.md) for every task. Each row is one scoped change. IDs in **After** are prerequisite RHC tickets, so 005 means RHC-005. A dash means no prior ticket. Follow the [delivery order](PLANS.md#delivery-order), including the early React shell (022) and Support workbench (023) immediately after 017. Blocks A–G are movable groups of tickets. Begin with a conservative four-day window and use up to seven days as confirmed. Effort includes the local check and evidence capture. Paths are prospective, relative to `backend/app/` for backend modules and the capstone root otherwise. CI configuration depends on the available runner. All work starts **Todo**. External blocks are recorded separately.

For each ticket, update EV-01 with its requirement IDs, changed files, replay steps, mode, outcome and a sanitised artefact under `docs/evidence/tasks/RHC-xxx/`. Use temporary stores and isolated test data. Rerun earlier journeys affected by the change. Record incomplete checks even if a downstream report can still be drafted.

**After every working increment**, record actual effort, check results, remaining mandatory hours, confirmed capacity, revised target day and next ticket. Follow the [reassessment rule](PLANS.md#reassess-after-each-working-increment) before starting another increment. Revisit the forecast immediately if the panel pack arrives.

**RHC-001 checkpoint · 12 December 2026.** Approximately four minutes elapsed for the local setup and checks, including access retries. Two smoke tests passed. See [evidence and external inputs](evidence/tasks/RHC-001/README.md). Remaining baseline estimate is 42 hours plus the provisional two-hour panel allowance. Daily capacity remains unconfirmed. At eight hours per day the forecast is Day 6 within the approved 4–7 day window. Keep Day 4 as the conservative checkpoint. Next at that checkpoint was RHC-006.

**RHC-006 checkpoint · 12 December 2026.** About three minutes elapsed including the workflow permission request. The [local smoke drill](evidence/tasks/RHC-006/README.md) captured an expected failure and a corrected pass. Hosted execution remains untested. Remaining baseline effort is 41.5 hours plus a provisional two hours for the panel pack. Daily capacity remains unconfirmed. At eight hours per day, retain the Day 6 forecast and Day 4 checkpoint. Next at that checkpoint was RHC-002.

**RHC-002 checkpoint · 12 December 2026.** Approximately six minutes elapsed including setup and local verification. [Nine tests and the temporary HTTPS check passed](evidence/tasks/RHC-002/README.md). Remaining baseline estimate is 40.5 hours plus the provisional two-hour panel allowance. Daily capacity is unconfirmed. Retain the Day 4 checkpoint and Day 6 forecast at eight hours per day. Next at that checkpoint was RHC-003.

**RHC-003 checkpoint · 12 December 2026.** About three minutes elapsed for implementation and verification. [All 15 tests and the local smoke drill passed](evidence/tasks/RHC-003/README.md). The remaining baseline is 39.5 hours plus a provisional two hours for the panel. Daily capacity remains unconfirmed. At eight hours per day, keep the Day 4 checkpoint and Day 6 forecast. Next at that checkpoint was RHC-004.

**RHC-004 checkpoint · 12 December 2026.** Roughly three minutes elapsed including local verification. [All 21 tests and the local smoke drill passed](evidence/tasks/RHC-004/README.md). The remaining baseline is 38.5 hours plus a provisional two hours for the panel. Daily capacity remains unconfirmed. Keep Day 4 as the conservative checkpoint and Day 6 as the forecast at eight hours per day. Next at that checkpoint was RHC-005.

**RHC-005 checkpoint · 12 December 2026.** About two minutes elapsed including local verification. [All 39 tests and the smoke drill passed](evidence/tasks/RHC-005/README.md). Remaining baseline effort is 37 hours plus a provisional two hours for the panel. At eight hours per day this needs about five working days from here. Daily capacity remains unconfirmed. Keep the Day 4 checkpoint and protect final verification time. Next at that checkpoint was RHC-022.

**RHC-022 checkpoint · 12 December 2026.** About nine minutes elapsed including dependency setup, local approvals and browser checks. [The UI build, Chrome scenario, 39 backend tests and smoke check passed locally](evidence/tasks/RHC-022/README.md). Hosted CI is untested. Block A is complete locally. The remaining baseline is 36 hours plus the provisional two-hour panel allowance. At eight hours per day, plan for five more working days and retain the Day 4 checkpoint. Daily capacity remains unconfirmed. Next is RHC-007 for data contracts and tool permissions.

**RHC-007 checkpoint · 12 December 2026.** Approximately three minutes (0.05 h) for local implementation and checks. [46 focused tests, 86 backend tests and the smoke drill passed](evidence/tasks/RHC-007/README.md). Remaining baseline is 35 hours plus two provisional panel hours. Daily capacity remains unconfirmed. At eight hours per day, reserve five more working days and retain the Day 4 review. Next is RHC-008 for reproducible samples and holdouts.

**RHC-008 checkpoint · 12 December 2026.** Approximately six minutes (0.1 h) including dependency installation and two full runs. [Seven dataset checks, 90 regression tests and local smoke passed](evidence/tasks/RHC-008/README.md). The 99,559-record v1 sample is frozen. Remaining baseline is 33.5 hours plus two provisional panel hours. Capacity remains unconfirmed. At eight hours a day reserve five more working days and keep the Day 4 review. Next is RHC-009 for privacy controls.

**RHC-009 checkpoint · 12 December 2026.** Approximately three minutes (0.05 h) for implementation and local verification. [19 privacy tests, four dataset checks, 109 regression tests and local smoke passed](evidence/tasks/RHC-009/README.md). The regression total includes the privacy tests. Remaining baseline is 32.5 hours plus two provisional panel hours. Capacity remains unconfirmed. At eight hours per day reserve five working days and keep the Day 4 review. RHC-008A remains separately pending. Next is RHC-010 using frozen v1.

**RHC-008A checkpoint · 12 December 2026.** Approximately three minutes (0.05 h) including local generation and verification. [The v2 NYC split and both frozen manifests passed verification](evidence/tasks/RHC-008A/README.md). The extra task leaves 32.5 baseline hours and two provisional panel hours. Capacity remains unconfirmed. At eight hours per day reserve five working days and keep the Day 4 review. RHC-010 remains next on v1. Keep v2 testing isolated.

**RHC-008B checkpoint · 12 December 2026.** Approximately three minutes (0.05 h) including repeat generation. [All 360 month and category combinations were sampled](evidence/tasks/RHC-008B/README.md). All 18 focused checks and 113 regression tests passed. The remaining baseline is 32.5 hours plus two provisional panel hours. Daily capacity remains unconfirmed. Allow five more working days at eight hours per day and retain the Day 4 review. RHC-010 remains next.

**RHC-008C checkpoint · 12 December 2026.** Approximately six minutes (0.1 h) for enrichment and local verification. [All 60 cases reconciled](evidence/tasks/RHC-008C/README.md). The 30 dataset checks, 117 regression tests and smoke drill passed. Remaining baseline effort is 32.5 hours plus two provisional panel hours. Capacity is unconfirmed. Allow five more working days at eight hours per day, retain the Day 4 review and reassess the safety work at RHC-010, next on v4 development inputs.

**RHC-010 checkpoint · 12 December 2026.** About seven minutes (0.12 h) including installation and verification. [The replay reconciled 98,963 inputs](evidence/tasks/RHC-010/README.md). All 26 focused checks, four frozen file checks, 130 regression tests and local smoke drill passed. Remaining baseline effort is 31 hours plus two provisional panel hours. Daily capacity is unconfirmed. At eight hours per day allow five more working days including panel work and retain the Day 4 review. Next is RHC-011 for incident correlation.

**RHC-011 checkpoint · 12 December 2026.** About four minutes (0.07 h) for implementation and verification. [All five development incidents matched](evidence/tasks/RHC-011/README.md). Eight focused checks, 137 regression tests and the local smoke drill passed. Remaining baseline effort is 30 hours plus two provisional panel hours. Capacity is unconfirmed. At eight hours per day allow four more working days with no spare capacity and retain the Day 4 review. Next is RHC-012 for settlement reconciliation.

**RHC-011A checkpoint · 12 December 2026.** About three minutes (0.05 h) for [consolidation and verification](evidence/tasks/RHC-011A/README.md). All 138 regression tests, 20 local verification checks and the smoke drill passed. Remaining baseline effort is 30 hours plus two provisional panel hours. Capacity remains unconfirmed. At eight hours per day reserve four working days and retain the Day 4 review. Next is RHC-012.

**RHC-012 checkpoint · 13 December 2026.** About four minutes (0.07 h) including local verification. [The full ledger and incident agreed](evidence/tasks/RHC-012/README.md). All 15 focused checks, 150 regression tests and the local smoke drill passed. Remaining baseline effort is 29.5 hours plus two provisional panel hours. Daily capacity remains unconfirmed. At eight hours per day allow four more working days and retain the Day 4 review. Next is RHC-013 for read-only MCP tools.

**RHC-013 checkpoint · 13 December 2026.** About five minutes (0.08 h) including dependency setup and verification. [All 13 focused checks and 159 regressions passed](evidence/tasks/RHC-013/README.md), including the v4 tool reads in the focused suite. The smoke drill passed. Remaining baseline effort is 28.5 hours plus two provisional panel hours. Capacity is unconfirmed. At eight hours per day reserve four working days and retain the Day 4 review. Next is RHC-014 for route and fare reconstruction.

**RHC-014 checkpoint · 13 December 2026.** About seven minutes (0.12 h) including verification. [44 focused checks and 170 regressions passed](evidence/tasks/RHC-014/README.md). All ten development decisions and refund amounts matched. Remaining baseline effort is 27 hours plus two provisional panel hours. At eight hours per day reserve four working days. Capacity remains unconfirmed. Keep the Day 4 review and reassess after RHC-015.

**RHC-015 checkpoint · 13 December 2026.** About ten minutes (0.17 h) including setup and verification. [42 focused checks and 177 regressions passed](evidence/tasks/RHC-015/README.md). Hybrid and keyword-only retrieval preserved all ten development results. Remaining baseline effort is 25.5 hours plus two provisional panel hours. At eight hours per day reserve four working days. Capacity remains unconfirmed. Keep the Day 4 review and reassess after RHC-016.

**RHC-016 checkpoint · 13 December 2026.** About four minutes (0.07 h) including verification. [45 focused checks and 187 regressions passed](evidence/tasks/RHC-016/README.md). Only the jump triggered Fraud across ten development disputes. Remaining baseline effort is 24.5 hours plus two provisional panel hours. At eight hours per day reserve four working days. Capacity remains unconfirmed. Retain the Day 4 review. Next is RHC-017, immediately followed by RHC-023.

**RHC-016A checkpoint · 13 December 2026.** About nine minutes (0.15 h) for the additional SQLite seed work. [79 focused checks, 195 regression tests, the browser workflow and smoke drill passed](evidence/tasks/RHC-016A/README.md). The extra work is recorded separately from the original 43-hour baseline. Remaining baseline effort is 24.5 hours plus two provisional panel hours. At eight hours a day allow four working days, subject to confirmed capacity. Reassess after RHC-017 and proceed immediately to RHC-023.

**RHC-016B checkpoint · 13 December 2026.** [55 focused checks, 197 regression tests, the browser workflow and smoke drill passed](evidence/tasks/RHC-016B/README.md). The GPS handoff now uses one route reconstruction. This additional task sits outside the original 43-hour estimate. Active effort was not separately timed. Remaining baseline effort is 24.5 hours plus two provisional panel hours. Allow four working days at eight hours per day, subject to capacity. Next is RHC-017 followed by RHC-023.

**RHC-017 checkpoint · 13 December 2026.** [Local verification](evidence/tasks/RHC-017/README.md) covered the hosted, local and rules-only paths with scripted HTTP responses. Live provider results are unmeasured under Q-06. Remaining baseline effort is 23 hours plus two provisional panel hours. At eight hours per day allow four working days, subject to capacity. Next is RHC-023.

**RHC-023 checkpoint · 13 December 2026.** [Browser and API checks](evidence/tasks/RHC-023/README.md) covered model status, incident windows, affected pseudonyms, the coarse zone schematic and scoped chat. Production pagination and live model observations remain open. Remaining baseline effort is 22 hours plus two provisional panel hours. At eight hours per day allow three working days, subject to capacity. Next is RHC-018.

**RHC-018 checkpoint · 13 December 2026.** [Local safety verification](evidence/tasks/RHC-018/README.md) covered deterministic S1–S4 and uncertain reports, advisory restriction, stale results, read-only MCP and restricted UI. Live provider and holdout safety results are unmeasured. Remaining baseline effort is 21 hours plus two provisional panel hours. At eight hours per day allow three working days, subject to capacity. Next is RHC-019.

**RHC-019 checkpoint · 13 December 2026.** [Licence verification](evidence/tasks/RHC-019/README.md) covers local Python OCR, masked synthetic previews and assignment checks. The dedicated review screen remains in RHC-024. Remaining baseline effort is 19.5 hours plus two provisional panel hours. At eight hours per day allow three working days, subject to capacity. Next is RHC-020.

**RHC-020 checkpoint · 13 December 2026.** [API verification](evidence/tasks/RHC-020/README.md) covers the ₹100 refund and D-55120 suspension proposals, separate approvals, refusal audits and stale evidence. Remaining baseline effort is 18.5 hours plus two provisional panel hours. At eight hours per day allow three working days, subject to capacity. Next is RHC-021.

## M0 · First protected case

| Ticket | Block | Hours | After | PRD references | Objective and likely files | Acceptance test and evidence | Status |
| --- | --- | ---: | --- | --- | --- | --- | --- |
| RHC-001 | A | 1 | — | EV-01 SEC-08 | Check tools, data rights, CI access, model access and panel delivery. Set up isolated Python project and smoke test. `main.py`, `backend/pyproject.toml`, `tests/test_smoke.py` | Clean boot and offline smoke test. Record versions, missing inputs and secret exclusions. | [Done](evidence/tasks/RHC-001/README.md) |
| RHC-002 | A | 1 | 001 | FR-13 BR-13 SEC-04 SEC-07 | Authenticate three roles and enforce individual grants on one seeded case in SQLite. `database.py`, `models.py`, `security/access.py` | Allow assigned operator, deny another identity and reject a revoked session on the next read. | [Done locally](evidence/tasks/RHC-002/README.md) |
| RHC-003 | A | 1 | 002 | FR-12 BR-12 BR-14 SEC-01 SEC-09 | Accept simulated reports and fixtures through the same guarded intake. Persist a protected case and audit event. `routers/reports.py`, `security/privacy.py` | C-101 returns a receipt without Rider login. Assert masked identifiers and no raw complaint in logs. | [Done locally](evidence/tasks/RHC-003/README.md) |
| RHC-004 | A | 1 | 003 | FR-05 BR-08 NFR-02 SEC-09 | Apply immediate danger rules before support routing. Commit restricted S1 queue item and deadline atomically. `services/triage.py`, `tests/test_intake.py` | Mislabelled C-202 with no trip reaches the queue once within 60s without models or MCP. Deny Support access. | [Done locally](evidence/tasks/RHC-004/README.md) |
| RHC-005 | A | 1.5 | 004 | FR-03 FR-04 BR-02 NEG-01 | Run one Support analysis via API with a fixture trip and policy. Return a cited disposition. `agents/support.py`, `routers/cases.py`, `tests/test_dispute.py` | C-101 returns ₹100 from ₹640 settled, ₹500 justified and ₹40 corrected. Missing evidence yields review. Deny home address requests. | [Done locally](evidence/tasks/RHC-005/README.md) |
| RHC-006 | A | 0.5 | 001 | EV-01 EV-03 SEC-08 | Start CI smoke checks, identify the build version and create a sanitised evidence index. Add each later suite as it lands. `../.github/workflows/capstone-smoke.yml`, `ci/smoke.py`, `ci/verify_smoke.py`, `docs/evidence/index.md` | Show an intentional smoke failure stops the job and preserve a corrected run. Record local-only limitations. | [Done locally](evidence/tasks/RHC-006/README.md) |

### Open findings from the 12 December 2026 review

RHC-010 closed the deterministic and import portions of A, C and G locally. See [regression evidence](evidence/tasks/RHC-010/README.md). Other follow-ups remain with their linked tickets. Record regression evidence against the linked tickets before closing each finding.

#### A. Missed and overstated safety signals

**RHC-010 completed locally** · The deterministic routing regressions now pass. Both missed cases were readable by Support (HTTP 200). Keep advisory detection in **RHC-018**. The [intake rules](../backend/app/services/triage.py) routed two synthetic fare complaints to Support and treated a resolved incident as current danger. Add deterministic regression cases with both models and MCP offline.

- “The driver is refusing to let me out right now.” Route as S1 once within 60 seconds of validation, even with a conflicting category or checkbox.
- “The driver keeps driving even though I have repeatedly asked him to stop.” Restrict for prompt safety review even if severity is uncertain. Keep the narrative out of Support. Use a different, genuinely missed cue to exercise advisory detection after routing.
- “I was trapped earlier but I am safe now.” Consider the time context and current safety status. Keep the case restricted and preserve S1 if another credible immediate danger signal exists.

**RHC-029** · Track missed S1s, false positives and routing time separately. Keep these known regression examples outside the frozen holdout. A later model suggestion cannot repair a missed S1 score.

#### B. Missing access denial audits

**RHC-007** · [Defined a denial event](../backend/app/contracts.py) that works without a case ID. The [current event](../backend/app/models.py) requires one. Capture UTC time, opaque actor ID when known, action, resource type, permitted reference and reason code. Exclude credentials, session tokens, raw questions and locations.

**RHC-026** · Use one audit service for permission, assignment and revoked-session denials. The review observed HTTP 403 with no new audit event for Support reading the safety queue. Code inspection also found no denial recording in [session and assignment checks](../backend/app/security/access.py). Preserve the existing home-address refusal and avoid duplicate events.

**RHC-028** · Test denied queue access, another operator’s case, revoked sessions and home-address requests. Verify one sanitised event per attempt in the protected audit view and no resource existence disclosure to the caller.

#### C. S1 delivery depends on one reviewer

**RHC-007** · [The case contract](../backend/app/contracts.py) allows restricted cases to await assignment without granting general access. [Current intake](../backend/app/services/intake.py) requires ADM-01 to hold the safety grant before a report can be saved.

**RHC-010 completed locally** · An inactive ADM-01 previously caused HTTP 503 and no durable queue item. Intake now commits the restricted case, deadline, receipt and audit together with assignment pending and a local alert. [Failure checks](../tests/test_intake.py) distinguish reviewer absence from storage failure. Failed writes roll back without a receipt.

**RHC-024 and RHC-032** · Allow an eligible Safety Admin to claim the pending item through an authorised workflow. Test absent, inactive and revoked reviewers, then restore coverage and replay. Verify one durable receipt within 60 seconds, unchanged deadline, no Support access and no human acknowledgement until a person records it.

#### D. Dispute answers and missing evidence

**RHC-008C** · In v1–v3 the four development disputes lack matching payments. The 50 test disputes lack traces and include settlement and precomputed justified fare on the case. The separate v4 now links evidence and isolates all answers. **RHC-014** now reconstructs the standalone C-101/T-101 fare from synthetic observations and a tariff. Keep that INR regression separate from NYC. **RHC-029** scores only unseen cases after predictions are locked.

#### E. Limited route variation

**RHC-008C and RHC-014** · Straight paths with a jump and gap cannot demonstrate route decisions. V4 now covers clean travel, unexplained detours, confirmed rider changes, approved alternatives, delays and unreliable GPS. Test the actual route service independently of offline dataset checks.

#### F. Licence realism

**RHC-019** · The synthetic licences lack a portrait. Separate face and plate fixtures do not exercise licence portrait masking. Add a synthetic placeholder in a new fixture and check masking and real OCR together.

#### G. Import contract differences

**RHC-010 completed locally** · Trip validation restores internal endpoints from zone anchors. Source forms receive server-controlled access labels and evidence versions. Unknown trip links fail ordinary validation and trigger follow-up for restricted intake.

## M1 · Data and access boundaries

| Ticket | Block | Hours | After | PRD references | Objective and likely files | Acceptance test and evidence | Status |
| --- | --- | ---: | --- | --- | --- | --- | --- |
| RHC-007 | B | 1 | 002 | FR-18 BR-10 SEC-04 | Define trip, case and action contracts and four agent tool allowlists. `models.py`, `security/scopes.py`, `tests/test_contracts.py` | Validate §8.1 types, UTC, money and labels. Reject cross-case reads and keep evaluation labels inaccessible. Define [denial events](#b-missing-access-denial-audits) and [pending safety assignment](#c-s1-delivery-depends-on-one-reviewer). | [Done locally](evidence/tasks/RHC-007/README.md) |
| RHC-008 | B | 1.5 | 007 | FR-11 FR-18 SEC-03 | Build seeded public-data sampler and synthetic generator. Freeze holdouts before tuning. `scripts/generate_data.py`, `tests/test_data.py` | Same seed reproduces counts, provenance and labels. Check §8 targets, five incidents and trace intervals. Flag unavailable sources. | [Done locally](evidence/tasks/RHC-008/README.md) |
| RHC-008A | On receipt | 0.05 | 008 | FR-11 FR-18 SEC-03 | Apply [A-24](CLIENTS.md) in a separate v2 dataset. Use 10,000 trips each from Oct 2025, Jan, Apr and Jul 2026 for development and 10,000 Oct 2026 trips for testing. | Verify source months, separate IDs by month, freeze before temporal testing, prevent holdout leakage and preserve frozen v1. Preserve the existing v1 ingestion baseline. | [Done locally](evidence/tasks/RHC-008A/README.md) |
| RHC-008B | B | 0.05 | 008A | FR-11 FR-18 SEC-03 | Implement the A-25 stratified monthly sample in v3. | Verify proportional coverage, 40,000 development and 10,000 test trips, isolated links and unchanged v1/v2 hashes. | [Done locally](evidence/tasks/RHC-008B/README.md) |
| RHC-008C | B | 0.1 | 008B | FR-03 FR-11 FR-18 SEC-03 BR-02 BR-04 BR-06 BR-07 | Link dispute evidence in a separate v4 using scripts/enrich_data.py. | Independently reconstruct development and test outcomes, check split isolation and verify unchanged v1–v3. | [Done locally](evidence/tasks/RHC-008C/README.md) |
| RHC-009 | B | 1 | 007 | SEC-01 SEC-02 SEC-03 SEC-06 | Protect originals, blur faces and plates locally and sanitise tool text and outbound metadata. `security/privacy.py`, `tests/test_privacy.py` | Inspect masked synthetic image regions and assert seeded values absent from protected outputs. Reject unsafe transformations. | [Done locally](evidence/tasks/RHC-009/README.md) |

## M2 · Ingestion and incident correlation

| Ticket | Block | Hours | After | PRD references | Objective and likely files | Acceptance test and evidence | Status |
| --- | --- | ---: | --- | --- | --- | --- | --- |
| RHC-010 | B | 1.5 | 008C, 009 | FR-01 FR-05 FR-18 BR-08 NFR-02 NFR-03 SEC-09 | Address findings A, C and G. Import v4 development only, including sampled trips, streamed GPS, tickets and PDF policies plus alerts, payment and safety events. `services/ingest.py`, `tests/test_ingest.py` | Reconcile accepted, rejected and duplicate counts by source. Replay late and duplicate events without loss. Safety bypasses batches. Test [S1 delivery without a reviewer](#c-s1-delivery-depends-on-one-reviewer). | [Done locally](evidence/tasks/RHC-010/README.md) |
| RHC-011 | B | 1 | 010 | FR-02 BR-05 | Rank causes by city, zone, service and event time. Roll up only shared failures. `services/incidents.py`, `tests/test_incidents.py` | Correct top cause for outage, map and fare-rule fixtures. Test window boundaries, isolated zones and Bengaluru totals of 120 alerts and 2,400 tickets. | [Done locally](evidence/tasks/RHC-011/README.md) |
| RHC-011A | B | 0.05 | 011 | FR-01 FR-02 FR-05 FR-13 EV-03 | Consolidate intake and pipeline checks, share login and smoke setup, move case summary and stream v4 JSONL directly. | Preserve access rules, intake, replay and incident results. Check CSV separately. | [Done locally](evidence/tasks/RHC-011A/README.md) |
| RHC-012 | B | 0.5 | 011 | FR-02 BR-03 SEC-01 | Match distinct settlements for each obligation and expose pseudonymous affected parties. `services/payments.py`, `tests/test_payments.py` | Only R-301 in the three-group example qualifies. Exclude pending, replayed and corrected charges. Reconcile the full labelled ledger separately. | [Done locally](evidence/tasks/RHC-012/README.md) |

## M3 · Dispute evidence, GPS handoff and Support workbench

| Ticket | Block | Hours | After | PRD references | Objective and likely files | Acceptance test and evidence | Status |
| --- | --- | ---: | --- | --- | --- | --- | --- |
| RHC-013 | C | 1 | 005, 009 | FR-15 FR-20 SEC-04 SEC-09 | Expose shared read-only MCP trip, route, fare, driver and payment tools with identity and version checks. `tools/mcp_server.py`, `tests/test_tools.py` | Deny stale versions, ungranted tools and unrelated resources. Confirm no tool can execute actions. | [Done locally](evidence/tasks/RHC-013/README.md) |
| RHC-014 | C | 1.5 | 010, 013 | FR-03 FR-04 BR-02 BR-03 BR-06 BR-07 | Use v4 evidence for findings D and E. Reconstruct ordered routes and fare components. Replace the fixture calculation with verified evidence. `services/routes.py`, `services/fares.py` | Test PRD distance and duration boundaries, 80% coverage, gaps over 60s, prior corrections, refund cap and no overlapping compensation. | [Done locally](evidence/tasks/RHC-014/README.md) |
| RHC-015 | C | 1.5 | 010, 013 | FR-07 BR-04 SEC-09 | Index permitted documents in ChromaDB and BM25. Fuse by RRF and verify citations. `services/search.py`, `tests/test_search.py` | Check city, date, category, access and policy ties. Deny safety reports even to Admins in similar cases. Abstain on unresolved policy. | [Done locally](evidence/tasks/RHC-015/README.md) |
| RHC-016 | C | 1 | 014, 015 | FR-16 FR-20 SEC-04 | Send Support’s typed GPS request to Fraud and return reliability to the same dispute. `agents/support.py`, `agents/fraud.py` | Trace a clean control with no handoff and an unexplained jump yielding needs_review. Reject stale or mismatched results. | [Done locally](evidence/tasks/RHC-016/README.md) |
| RHC-016A | C | 0.15 actual | 016 | FR-03 FR-04 FR-07 SEC-04 EV-01 | Load bundled JSON samples into SQLite and remove case-specific processing. | Verify fresh and legacy setup, alternate IDs, missing records, ₹100 demo and v4 replay. | [Done locally](evidence/tasks/RHC-016A/README.md) |
| RHC-016B | C | Unmeasured | 016A | FR-03 FR-04 FR-07 FR-16 FR-20 SEC-04 SEC-09 | Simplify policy and related search, reuse GPS measurements and share batch ingestion. | Check fare outcomes, one reconstruction, stale reads, concurrent access changes and seed rollback. | [Done locally](evidence/tasks/RHC-016B/README.md) |
| RHC-017 | C | 1.5 | 009, 013 | FR-04 NFR-04 SEC-03 SEC-06 | Connect protected generation through OpenAI, local SLM and rules-only fallback with explicit limits. `services/generation.py`, `tests/test_generation.py` | Offline adapters exercise timeout, invalid output, unsafe text and budget exhaustion. Record configured live checks separately under Q-06. | [Done locally](evidence/tasks/RHC-017/README.md). Live providers pending Q-06. |
| RHC-023 | C | 1 | 012, 016, 017, 022 | FR-09 FR-10 BR-10 NEG-01 NFR-04 | Show model status and wire incident board, coarse trip map and scoped chat into the workbench. `frontend/src/Workbench.tsx`, `frontend/src/Incidents.tsx` | Verify OpenAI, local SLM and rules-only display. Verify local time, masked affected set, GPS escalation and denied home address query. No precise points in browser results. | [Done locally](evidence/tasks/RHC-023/README.md). |

## M4 · Safety, compliance and approvals

### RHC-018 detection checks

- Run RHC-004 first on every report. Block both models, MCP and retrieval together. C-202 must still reach the restricted queue once within 60 seconds of validation.
- Use the [implicit danger example](USER_JOURNEYS_AND_DATA.md#implicit-danger-after-routing) as a deterministic regression. Use a separate synthetic paraphrase that the rules miss to test advisory screening of an ordinary complaint. A protected model suggestion should reach only the assigned Safety Admin for prompt review. Test an ordinary fare complaint as a negative control.
- Reject stale, malformed or duplicate flags. Verify a conflicting or late response cannot change severity, duplicate the queue entry, reset its receipt or deadline, or acknowledge the case. Check that no raw text reaches either provider or logs.
- Record advisory detections, false positives, misses and unavailable checks separately from deterministic recognition and routing. Separate scripted, OpenAI, local SLM and rules-only results. Reassess the one-hour estimate after RHC-017.

### M4 tasks

| Ticket | Block | Hours | After | PRD references | Objective and likely files | Acceptance test and evidence | Status |
| --- | --- | ---: | --- | --- | --- | --- | --- |
| RHC-018 | D | 1 | 004, 013, 017 | FR-05 FR-15 FR-20 BR-08 BR-14 SEC-01 SEC-09 | Complete S1–S4 deadlines, LLM-assisted safety detection after routing and read-only guidance for the next 15 minutes. `agents/safety.py`, `tools/safety.py` | Verify four severities, uncertainty, grant denial and the [detection checks](#rhc-018-detection-checks). Cover [safety wording regressions](#a-missed-and-overstated-safety-signals). | [Done locally with offline providers](evidence/tasks/RHC-018/README.md). Q-03 policy and Q-06 live providers remain open. |
| RHC-019 | D | 1.5 | 009, 013 | FR-06 FR-20 BR-11 SEC-02 | Address finding F. Run local OCR on synthetic licences and compare protected prior findings through Driver Compliance. `agents/compliance.py`, `tools/documents.py` | Cover consistent, expired, changed D-55120 and unreadable inputs. Escalate uncertainty without asserting fraud or suspending. | [Done locally](evidence/tasks/RHC-019/README.md). Native macOS OCR and protected API verified. |
| RHC-020 | D | 1 | 007, 014 | FR-08 BR-01 BR-09 BR-15 SEC-10 | Validate and persist refund and suspension proposals. Bind evidence, impact and policy to a separate approver. `routers/actions.py`, `services/approvals.py` | Reject each missing field, self-approval, stale versions and wrong grants. Audit rejections before any effect. | [Done locally](evidence/tasks/RHC-020/README.md). Execution and React review remain scheduled. |
| RHC-021 | D | 1.5 | 020, 018 | FR-08 BR-09 NFR-03 SEC-08 | Simulate approved actions, verify effects, notify and reverse with audit records. `services/simulator.py`, `tests/test_actions.py` | One effect per approved action on retry. Verify ₹100 refund and blocked new trips for D-55120 with retained history. Test reversal and failed verification. | Todo |

## M5 · Console and agent integration

| Ticket | Block | Hours | After | PRD references | Objective and likely files | Acceptance test and evidence | Status |
| --- | --- | ---: | --- | --- | --- | --- | --- |
| RHC-022 | A | 1 | 005 | FR-09 FR-12 FR-13 SEC-04 | Start React shell with demo report, login, role navigation and one protected workbench result. `frontend/src/App.tsx`, `frontend/src/Report.tsx` | Submit C-101 and view cited result as Support. Confirm Rider sees only a receipt and no restricted menu. | [Done locally](evidence/tasks/RHC-022/README.md) |
| RHC-024 | D | 1 | 018, 019, 021, 022 | FR-09 FR-10 SEC-05 SEC-09 | Add restricted safety, licence and approval views using shared case components. `frontend/src/Review.tsx`, `routers/unmask.py` | Switch reviewer accounts and complete both decisions. Check entitled UI-only unmask with reason and audit, and denied attempts. Verify [restricted assignment](#c-s1-delivery-depends-on-one-reviewer). | [Read-only safety view verified](evidence/tasks/RHC-023/README.md#desktop-design-alignment). Licence, acknowledgement, unmask and approval controls pending. |
| RHC-025 | D | 0.5 | 002, 022 | FR-14 NEG-02 SEC-04 | Expose driver-owned trip and earnings view. `routers/drivers.py`, `frontend/src/Driver.tsx` | Owner sees T-401. Changed trip or earnings reference reveals nothing and logs a denial. | Todo |
| RHC-026 | E | 1 | 021, 023, 024 | NFR-09 EV-01 SEC-08 | Connect trace IDs across ingestion, analysis, models and actions. Add a protected audit view. `services/audit.py`, `frontend/src/Audit.tsx` | Trace a case end to end. Reconcile denials, unmask and approval events, city rates, latency, lag, errors, tokens and cost. Deny unauthorised audit reads. Close [denial recording gaps](#b-missing-access-denial-audits). | Todo |
| RHC-027 | E | 0.5 | 023, 024, 025, 026 | FR-10 FR-20 FR-15 SEC-04 | Replay the six PDF questions and all four specialist workflows. `tests/test_journeys.py` | Capture tool traces, human decisions and fallback. Prove isolation across cases, agents and grants. | Todo |

## M6 · Evaluation and release gates

| Ticket | Block | Hours | After | PRD references | Objective and likely files | Acceptance test and evidence | Status |
| --- | --- | ---: | --- | --- | --- | --- | --- |
| RHC-028 | E | 2 | 027 | SEC-01 SEC-02 SEC-03 SEC-04 SEC-05 SEC-06 SEC-07 SEC-08 SEC-09 SEC-10 NEG-01 NEG-02 NEG-03 NEG-04 NEG-05 NEG-06 NEG-07 NEG-08 NEG-09 | Consolidate six independently reported security checks into the blocking suite. `tests/test_denials.py`, `tests/test_sinks.py` | Preserve all [six security reports](#security-evidence-for-rhc-028) for the tested version. A failed or missing check prevents a pass. Verify [denial evidence](#b-missing-access-denial-audits). | Todo |
| RHC-029 | E | 1.5 | 008, 027 | NFR-01 FR-04 FR-05 FR-06 FR-07 | Use v4 for dispute scoring under finding D. Score frozen holdouts using the PRD §10 rules. Separate each model and fixture mode. `tests/evaluation.py`, `docs/evidence/quality.md` | Record denominators, exact thresholds from PLANS, versioned failures and abstentions. Missing model runs stay untested. Report [safety regression results](#a-missed-and-overstated-safety-signals) separately. | Todo |
| RHC-030 | E | 2 | 006, 028, 029 | EV-03 SEC-03 NFR-01 | Build a versioned artefact and gate promotion to simulated local staging on functional, security and AI results. CI configuration (runner path pending), `docs/evidence/gates.md` | Verify [three blocked and corrected promotion pairs](#local-staging-for-rhc-030). Preserve checksums and run records. Mark missing hosted CI evidence blocked. | Todo |
| RHC-031 | On receipt | 2 | 001 | EV-02 | When the panel pack arrives, assess and remediate its actual issue in the supplied project scope. Panel files on receipt, `tests/panel/`, `docs/evidence/panel.md` | Q-01 blocked until supplied. Record severity, affected data, root cause, fix, regression and independent verification. Re-estimate after inspection. | Todo |

### Security evidence for RHC-028

Record the build ID, check or tool version, inputs in scope, result and sanitised report path for each row. RHC-030 must consume all six results for the same build. Store reports under the task evidence directory. Never include matched secret values or unmasked test payloads.

| Check | Acceptance and evidence |
| --- | --- |
| Static analysis | Scan application code. Save findings by rule and severity, the blocking policy and disposition of findings. |
| Dependency scan | Scan resolved backend and frontend dependencies. Save the package versions, advisory references and remediation status. |
| Secrets scan | Scan source, configuration and fixtures. Report locations and rule IDs only. Resolve confirmed exposures. |
| Leakage tests | Seed known personal and location values. Report counts separately for model prompts/responses, embeddings/vector payloads and logs/traces/errors. Require zero leaks in each. |
| Access controls | Record NEG-01 through NEG-09 separately with expected denial, actual result and matching protected audit event. Verify that even a safety Admin gets no reports in similar-case results. |
| Image masking | Use synthetic faces and plates. Verify the protected regions independently of text tests and confirm originals are inaccessible through ordinary views and tools. Preserve redacted evidence only. |

### Local staging for RHC-030

1. Build a versioned artefact once per pipeline run. Record its checksum and the prior local staging manifest. Use an isolated local staging directory and label it simulated. No external deployment is needed.
2. Run functional tests for route reconstruction, deviation, triage and approvals, all six RHC-028 checks and the RHC-029 AI thresholds. Block promotion on failures, skipped required checks or missing results. Keep the prior staged version intact.
3. For each gate category in turn, deliberately fail that category with the other two green. Save the run ID, build ID, results, blocking reason and unchanged staging manifest. Correct the failure and run the full pipeline again.
4. On each all-green run, copy the tested artefact into local staging without rebuilding it. Verify the checksum, run a staging smoke check and update the manifest only on success. Preserve the prior working version on failure.
5. Attach three failing and three corrected run records, with before/after versions and checksums, to the evidence index. Distinguish local pipeline runs from hosted CI. A local promotion alone does not prove external release readiness.

## M7 · Recovery, release and demonstration

| Ticket | Block | Hours | After | PRD references | Objective and likely files | Acceptance test and evidence | Status |
| --- | --- | ---: | --- | --- | --- | --- | --- |
| RHC-032 | F | 1 | 017, 018, 027 | NFR-04 NFR-03 EV-04 | Exercise primary loss, both models down, MCP alone and combined loss, ChromaDB outage and event backlog. `tests/drills/outages.py`, `docs/evidence/recovery.md` | S1 routed once. Verify fallback labels, keyword search, restored citations after reindex, restored OpenAI and replay counts and lag. Replay [reviewer unavailability](#c-s1-delivery-depends-on-one-reviewer). | [Done locally](evidence/tasks/RHC-010/README.md) |
| RHC-033 | F | 1.5 | 012, 021, 026 | NFR-05 EV-05 FR-08 | Inject an airport fare regression in one synthetic city and recover without canary infrastructure. `tests/drills/rollback.py`, `docs/evidence/postmortem.md` | Detect and verify rollback within 15 minutes. Identify every affected trip and rider, approve corrective refunds and reconcile final totals. | Todo |
| RHC-034 | F | 1.5 | 026, 027 | NFR-02 NFR-06 EV-06 | Measure scaled GPS replay, ≥1,000 tickets in 10 minutes and ≥50 concurrent copilot users. `tests/drills/load.py`, `docs/evidence/load.md` | Record environment, throughput, P50/P95, error rate, first bottleneck, SQLite contention and PRD timing results. Inject S1 under load. | Todo |
| RHC-035 | F | 1 | 027 | FR-17 NFR-07 NFR-08 NFR-10 EV-07 | Reconcile architecture, trust boundaries, all current ADRs and every §4.1 row with actual implementation. `docs/ARCHITECTURES.md`, `docs/ADR.md`, `docs/scope.md` | Show broader fraud and A2A updates, capacity assumptions, availability targets, retention, residency and legal approvals. Mark unmeasured targets untested. | Todo |
| RHC-036 | G | 2.5 | 030, 032, 033, 034, 035 | EV-01 EV-07 FR-18 | Package the README, release notes, evidence index, scope, exceptions and risk register. `README.md`, `docs/release.md`, `docs/evidence/` | Verify all [release checklist items](#release-checklist-for-rhc-035-and-rhc-036) against the staged version. Record unresolved gaps and panel status explicitly. | Todo |
| RHC-037 | G | 1 | 036 | EV-08 FR-10 | Rehearse a timed design walkthrough and live demonstration with labelled fallback. `docs/demo.md` | Finish within ten minutes. Show incident, dispute, urgent safety, denial, independent approval, blocked CI and recovery evidence or disclose gaps. | Todo |

### Release checklist for RHC-035 and RHC-036

RHC-035 owns the first three rows. RHC-036 checks the whole package against the same release version. If staging is blocked, identify the candidate build and document what remains unverified. Recheck affected evidence after any fix.

| Deliverable | Acceptance criteria |
| --- | --- |
| Architecture | Compare prototype and production diagrams, trust boundaries, locations of clear data, capacity assumptions and remaining production work. |
| ADRs | Verify all records in [ADR.md](ADR.md) against implementation. Retain at least five with context, options, decision and trade-offs. |
| Scope matrix | Cover every major capability and PRD §4.1 row. Mark built, partially built, stubbed or designed only and describe additional production needs. |
| Release notes | Name the version, features, per-feature verification steps, simulations, known issues and functional, security, AI, load, failure and recovery results. |
| Residual risks | For each risk give likelihood, impact, current mitigation, proposed mitigation and an owner. |
| Exceptions and limitations | List every unmet security requirement and NFR, the reason and closure plan. Mark unmeasured targets untested. |
| Evidence pack | Link test reports, all six security checks, gate runs, negative tests, load results, failure recovery and rollback postmortem. Include panel remediation and independent verification when available or record EV-02 blocked. Verify links and sanitisation. |
| README | Reproduce setup, startup, test suites and dataset regeneration from a clean environment. Document prerequisites, source provenance, tested formats and all schema extensions. Report any steps that could not be verified. |

## Open extensions

Outside the baseline. References show the related core requirement. These rows extend its scope. RHC-038 is the first Should candidate. RHC-035 still covers the required production design even if none of these experiments run. Use the selection rule in [PLANS.md](PLANS.md). Extra days first cover unfinished mandatory work, retests and release evidence.

| Ticket | Block | Hours | After | PRD references | Objective and likely files | Acceptance test and evidence | Status |
| --- | --- | ---: | --- | --- | --- | --- | --- |
| RHC-038 | Optional | 1 | 026 | FR-19 NFR-09 | Add an operations panel to the incident board. `frontend/src/Incidents.tsx` | City totals match the audit view for the same window. | Todo |
| RHC-039 | Optional | 1.5 | 016 | FR-16 | Corroborate additional GPS spoofing patterns. `agents/fraud.py` | Distinguish a seeded jump from a valid detour without inferring intent. | Todo |
| RHC-040 | Optional | 1.5 | 012, 016 | FR-16 | Check fake trips using movement and payment evidence. `agents/fraud.py` | Flag a seeded mismatch and preserve a legitimate trip. | Todo |
| RHC-041 | Optional | 2 | 012, 016 | FR-16 | Review repeated rider–driver pairs for collusion. `services/patterns.py` | Separate a seeded ring from recurring commute controls. | Todo |
| RHC-042 | Optional | 1.5 | 012, 016 | FR-16 | Check promo eligibility and repeated redemption. `services/promos.py` | Flag a duplicate and allow one eligible use. | Todo |
| RHC-043 | Optional | 2 | 011 | FR-02 | Detect surge and ETA anomalies by zone and time. `services/incidents.py` | Flag seeded deviations and suppress routine peak demand. | Todo |
| RHC-044 | Optional | 1.5 | 029 | NFR-01 | Compare evaluation scores across versioned prompts and policies. `tests/evaluation.py` | Reproduce a known score regression on an unchanged holdout. | Todo |
| RHC-045 | Optional | 2 | 029 | NFR-01 | Add tone and clarity judging on screened responses. `tests/tone.py` | Compare with human labels and publish disagreement counts. | Todo |
| RHC-046 | Optional | 1.5 | 014, 017 | FR-03 SEC-01 | Summarise GPS into protected segments. `services/routes.py` | Compare token counts and decisions with zero raw coordinates. | Todo |
| RHC-047 | Optional | 2 | 021, 029 | FR-04 | Capture refund overrides for offline review. `services/feedback.py` | Compare a proposed correction on held-out cases without changing live policy. | Todo |
| RHC-048 | Optional | 3 | 016, 027 | FR-17 FR-20 | Prototype asynchronous A2A updates to related disputes. `agents/handoff.py` | Accept a valid update once and reject stale, unrelated or revoked messages. | Todo |
| RHC-049 | Optional | 3 | 034, 035 | NFR-07 NFR-03 | Benchmark a partitioned GPS replay and PostgreSQL alternative. `tests/drills/scale.py` | Measure lag, throughput and record counts against the SQLite baseline. | Todo |
| RHC-050 | Optional | 2 | 032, 035 | NFR-08 NFR-04 | Exercise independent safety failover in an isolated environment. `tests/drills/failover.py` | Record recovery time and unique receipts without claiming annual availability. | Todo |
| RHC-051 | Optional | 2 | 035 | NFR-10 | Prototype regional retention and legal-hold controls on fixtures. `tests/retention.py` | Expire a record and its indexes while retaining the held record. | Todo |
| RHC-052 | Optional | 2 | 033 | NFR-05 | Low priority Week 7 canary experiment after mandatory recovery. `tests/drills/canary.py` | A sticky cohort rolls back to zero on confirmed overcharge. | Todo |
| RHC-053 | Optional | 2 | 010, 019 | FR-01 FR-06 FR-18 | Expand ingestion to the other trip format and licence PDFs. `services/ingest.py` | Match normalised trip fields across formats and route uncertain PDF extraction to review. | Todo |
