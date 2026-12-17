# Implementation tasks

**Gate 3 · Approved** · [4–7 day plan](PLANS.md) · [PRD](PRD.md) · [Architecture](ARCHITECTURES.md) · [ADRs](ADR.md) · [Journeys and fixtures](USER_JOURNEYS_AND_DATA.md)

## Where to start

Follow the [delivery order](PLANS.md#delivery-order). In each row, **After** lists prerequisites and **Hours** includes verification and evidence.

## Record each increment

- Follow the [engineering guide](../AGENTS.md). Record requirement IDs, changed files, replay steps, mode, outcome and sanitised evidence under `docs/evidence/tasks/RHC-xxx/`.
- Use isolated data and rerun affected earlier journeys. Record incomplete checks and external blockers.
- Update actual effort, remaining mandatory hours, confirmed capacity, target day and next ticket. Reassess if the panel pack arrives. [Reassessment rule](PLANS.md#reassess-after-each-working-increment)

<a name="m0--first-protected-case"></a>

## M0 · First protected ticket

| Ticket | Block | Hours | After | PRD references | Objective and likely files | Acceptance test and evidence | Status |
| --- | --- | ---: | --- | --- | --- | --- | --- |
| RHC-001 | A | 1 | — | EV-01 SEC-08 | Check tools, data rights, CI access, model access and panel delivery. Set up isolated Python project and smoke test. `main.py`, `backend/pyproject.toml`, `tests/test_smoke.py` | Clean boot and offline smoke test. Record versions, missing inputs and secret exclusions. | [Done](evidence/tasks/RHC-001-project-setup-and-prerequisites/README.md) |
| RHC-002 | A | 1 | 001 | FR-13 BR-13 SEC-04 SEC-07 | Authenticate three roles and enforce individual grants on one seeded ticket in SQLite. `database.py`, `models.py`, `security/access.py` | Allow assigned operator, deny another identity and reject a revoked session on the next read. | [Done locally](evidence/tasks/RHC-002-authentication-and-access-grants/README.md) |
| RHC-003 | A | 1 | 002 | FR-12 BR-12 BR-14 SEC-01 SEC-09 | Accept simulated reports and fixtures through the same guarded intake. Persist a protected ticket and audit event. `routers/tickets/intake_reports.py`, `security/privacy.py` | A signed-in Rider receives a ticket receipt. Assert masked identifiers and no raw complaint in logs. | [Initial evidence](evidence/tasks/RHC-003-protected-report-intake/README.md) and [authenticated Rider follow-up](evidence/tasks/RHC-022-rider-intake-and-role-navigation/README.md) |
| RHC-004 | A | 1 | 003 | FR-05 BR-08 NFR-02 SEC-09 | Apply immediate danger rules before support routing. Commit restricted S1 queue item and deadline atomically. `services/tickets/triage.py`, `tests/tickets/test_intake.py` | Mislabelled TKT-202 with no trip reaches the queue once within 60s without models or MCP. Deny Support access. | [Done locally](evidence/tasks/RHC-004-immediate-s1-routing/README.md) |
| RHC-005 | A | 1.5 | 004 | FR-03 FR-04 BR-02 NEG-01 | Run one Support analysis via API with a fixture trip and policy. Return a cited disposition. `agents/support.py`, `routers/tickets/ticket_workbench.py`, `tests/tickets/test_dispute.py` | TKT-101 returns ₹100 from ₹640 settled, ₹500 justified and ₹40 corrected. Missing evidence yields review. Deny home address requests. | [Done locally](evidence/tasks/RHC-005-first-cited-fare-recommendation/README.md) |
| RHC-006 | A | 0.5 | 001 | EV-01 EV-03 SEC-08 | Start CI smoke checks, identify the build version and create a sanitised evidence index. Add each later suite as it lands. `../.github/workflows/capstone-smoke.yml`, `ci/smoke.py`, `ci/verify_smoke.py`, `docs/evidence/index.md` | Show an intentional smoke failure stops the job and preserve a corrected run. Record local-only limitations. | [Done locally](evidence/tasks/RHC-006-ci-smoke-checks/README.md) |

### Open findings from the 12 December 2026 review

RHC-010 closed the deterministic and import portions of A, C and G locally. See [regression evidence](evidence/tasks/RHC-010-development-data-ingestion/README.md). Other follow-ups remain with their linked tickets. Record regression evidence against the linked tickets before closing each finding.

#### A. Missed and overstated safety signals

**RHC-010 completed locally** · The deterministic routing regressions now pass. Both missed tickets were readable by Support (HTTP 200). Keep advisory detection in **RHC-018**. The [intake rules](../backend/app/services/tickets/triage.py) routed two synthetic fare complaints to Support and treated a resolved incident as current danger. Add deterministic regression tickets with both models and MCP offline.

- “The driver is refusing to let me out right now.” Route as S1 once within 60 seconds of validation, even with a conflicting category or checkbox.
- “The driver keeps driving even though I have repeatedly asked him to stop.” Restrict for prompt safety review even if severity is uncertain. Keep the narrative out of Support. Use a different, genuinely missed cue to exercise advisory detection after routing.
- “I was trapped earlier but I am safe now.” Consider the time context and current safety status. Keep the ticket restricted and preserve S1 if another credible immediate danger signal exists.

**RHC-029** · Track missed S1s, false positives and routing time separately. Keep these known regression examples outside the frozen holdout. A later model suggestion cannot repair a missed S1 score.

#### B. Missing access denial audits

**RHC-007** · [Defined a denial event](../backend/app/contracts.py) that works without a ticket ID. `access_audit` now handles read denials with or without a known actor. Capture UTC time, opaque actor ID when known, action, resource type, permitted reference and reason code. Exclude credentials, session tokens, raw questions and locations.

**RHC-026** · The [shared audit service](../backend/app/services/audit.py) records Driver ownership, Support assignment, Safety queue permission and invalid HTTP session denials. The protected Audit view includes those events and the existing ticket, action, tool and reveal history. The local trace connects intake through verified action. The broader cross-role denial matrix remains in RHC-028.

**RHC-028** · Test denied queue access, another operator’s ticket, revoked sessions and home-address requests. Verify one sanitised event per attempt in the protected audit view and no resource existence disclosure to the caller.

#### C. S1 delivery depends on one reviewer

**RHC-007** · [The ticket contract](../backend/app/contracts.py) allows restricted tickets to await assignment without granting general access. [Current intake](../backend/app/services/tickets/intake.py) requires ADM-01 to hold the safety grant before a report can be saved.

**RHC-010 completed locally** · An inactive ADM-01 previously caused HTTP 503 and no durable queue item. Intake now commits the restricted ticket, deadline, receipt and audit together with assignment pending and a local alert. [Failure checks](../tests/tickets/test_intake.py) distinguish reviewer absence from storage failure. Failed writes roll back without a receipt.

**RHC-024 and RHC-032** · Allow an eligible Safety Admin to claim the pending item through an authorised workflow. Test absent, inactive and revoked reviewers, then restore coverage and replay. Verify one durable receipt within 60 seconds, unchanged deadline, no Support access and no human acknowledgement until a person records it.

#### D. Dispute answers and missing evidence

Verified Rider trip links support deterministic route and fare analysis. Fraud provides scoped GPS reliability checks. Fare refunds use the reviewed policy, reconciled payment evidence and independent approval. RHC-029 still owns broader copilot evaluation.

**RHC-008** · In v1–v3 the four development disputes lacked matching payments, and the 50 test disputes lacked traces and exposed precomputed fares. The historical v4 run verified linked evidence and answer isolation. **RHC-014** reconstructs the standalone TKT-101/T-101 fare from synthetic observations and a tariff. Keep that INR regression separate from NYC. **RHC-029** uses the [current evaluation baseline](#evaluation-baseline-for-rhc-029) and locks predictions before reading answers.

#### E. Limited route variation

**RHC-008 and RHC-014** · Straight paths with a jump and gap cannot demonstrate route decisions. The operations export covers clean travel, unexplained detours, confirmed rider changes, approved alternatives, delays and unreliable GPS. Test the actual route service independently of offline dataset checks.

#### F. Licence realism

**RHC-019** · The synthetic licences lack a portrait. Separate face and plate fixtures do not exercise licence portrait masking. Add a synthetic placeholder in a new fixture and check masking and real OCR together.

#### G. Import contract differences

**RHC-010 completed locally** · Trip validation restores internal endpoints from zone anchors. Source forms receive server-controlled access labels and evidence versions. Unknown trip links fail ordinary validation and trigger follow-up for restricted intake.

## M1 · Data and access boundaries

| Ticket | Block | Hours | After | PRD references | Objective and likely files | Acceptance test and evidence | Status |
| --- | --- | ---: | --- | --- | --- | --- | --- |
| RHC-007 | B | 1 | 002 | FR-18 BR-10 SEC-04 | Define trip, ticket and action contracts and four agent tool allowlists. `models.py`, `security/scopes.py`, `tests/test_contracts.py` | Validate §8.1 types, UTC, money and labels. Reject cross-ticket reads and keep evaluation labels inaccessible. Define [denial events](#b-missing-access-denial-audits) and [pending safety assignment](#c-s1-delivery-depends-on-one-reviewer). | [Done locally](evidence/tasks/RHC-007-data-contracts-and-agent-permissions/README.md) |
| RHC-008 | B | 1.5 | 007 | FR-03 FR-11 FR-18 SEC-03 BR-02 BR-04 BR-06 BR-07 | Generate the January 2026 operations dataset with stratified sampling, chronological separation and linked dispute evidence. | Reproduce the manifest, verify source hashes and split isolation, reconstruct 60 decisions and replay development import. | [Passed locally](evidence/tasks/RHC-008-public-and-synthetic-data-generation/README.md) · [Decision log](evidence/tasks/RHC-008-public-and-synthetic-data-generation/DECISIONS.md) |
| RHC-009 | B | 1 | 007 | SEC-01 SEC-02 SEC-03 SEC-06 | Protect originals, blur faces and plates locally and sanitise tool text and outbound metadata. `security/privacy.py`, `tests/security/test_privacy.py` | Inspect masked synthetic image regions and assert seeded values absent from protected outputs. Reject unsafe transformations. | [Done locally](evidence/tasks/RHC-009-privacy-masking-and-sanitisation/README.md) |

## M2 · Ingestion and incident correlation

| Ticket | Block | Hours | After | PRD references | Objective and likely files | Acceptance test and evidence | Status |
| --- | --- | ---: | --- | --- | --- | --- | --- |
| RHC-010 | B | 1.5 | 008, 009 | FR-01 FR-05 FR-18 BR-08 NFR-02 NFR-03 SEC-09 | Address findings A, C and G. Import operations development data only, including sampled trips, streamed GPS, tickets and PDF policies plus alerts, payment and safety events. `services/operations/ingest.py`, `tests/operations/test_ingest.py` | Reconcile accepted, rejected and duplicate counts by source. Replay late and duplicate events without loss. Safety bypasses batches. Test [S1 delivery without a reviewer](#c-s1-delivery-depends-on-one-reviewer). | [Done locally](evidence/tasks/RHC-010-development-data-ingestion/README.md) |
| RHC-011 | B | 1 | 010 | FR-02 BR-05 | Rank causes by city, zone, service and event time. Roll up only shared failures. `services/operations/incidents.py`, `tests/operations/test_incidents.py` | Correct top cause for outage, map and fare-rule fixtures. Test window boundaries, isolated zones and Bengaluru totals of 120 alerts and 2,400 tickets. | [Done locally](evidence/tasks/RHC-011-incident-correlation-and-cause-ranking/README.md) |
| RHC-011A | B | 0.05 | 011 | FR-01 FR-02 FR-05 FR-13 EV-03 | Consolidate intake and pipeline checks, share login and smoke setup, move ticket summary and stream v4 JSONL directly. | Preserve access rules, intake, replay and incident results. Check CSV separately. | [Done locally](evidence/tasks/RHC-011A-intake-and-pipeline-test-consolidation/README.md) |
| RHC-012 | B | 0.5 | 011 | FR-02 BR-03 SEC-01 | Match distinct settlements for each obligation and expose pseudonymous affected parties. `services/operations/payments.py`, `tests/operations/test_payments.py` | Only R-301 in the three-group example qualifies. Exclude pending, replayed and corrected charges. Reconcile the full labelled ledger separately. | [Done locally](evidence/tasks/RHC-012-duplicate-payment-detection/README.md) |

## M3 · Dispute evidence, GPS handoff and Support workbench

| Ticket | Block | Hours | After | PRD references | Objective and likely files | Acceptance test and evidence | Status |
| --- | --- | ---: | --- | --- | --- | --- | --- |
| RHC-013 | C | 1 | 005, 009 | FR-15 FR-20 SEC-04 SEC-09 | Expose shared read-only MCP trip, route, fare, driver and payment tools with identity and version checks. `tools/mcp_server.py`, `tests/evidence/test_tools.py` | Deny stale versions, ungranted tools and unrelated resources. Confirm no tool can execute actions. | [Done locally](evidence/tasks/RHC-013-read-only-mcp-tools/README.md) |
| RHC-014 | C | 1.5 | 010, 013 | FR-03 FR-04 BR-02 BR-03 BR-06 BR-07 | Use the linked operations evidence for findings D and E. Reconstruct ordered routes and fare components. Replace the fixture calculation with verified evidence. `services/evidence/routes.py`, `services/evidence/fares.py` | Test PRD distance and duration boundaries, 80% coverage, gaps over 60s, prior corrections, refund cap and no overlapping compensation. | [Done locally](evidence/tasks/RHC-014-route-and-fare-reconstruction/README.md) |
| RHC-015 | C | 1.5 | 010, 013 | FR-07 BR-04 SEC-09 | Scope policy and incident evidence before BM25 and vector ranking, fuse by RRF and verify citations. `services/evidence/search.py`, `services/operations/incident_analysis.py` | Check policy scope, citations and abstention, incident-window scope, restricted-report exclusion and fallback. Historical case search still requires its own permission and relevance checks. | [Partial · policy and incident checks passed locally](evidence/tasks/RHC-015-hybrid-policy-retrieval-and-citations/operational-vectors.md) |
| RHC-016 | C | 1 | 014, 015 | FR-16 FR-20 SEC-04 | Send Support’s typed GPS request to Fraud and return reliability to the same dispute. `agents/support.py`, `agents/fraud.py` | Trace a clean control with no handoff and an unexplained jump yielding needs_review. Reject stale or mismatched results. | [Done locally](evidence/tasks/RHC-016-support-to-fraud-gps-handoff/README.md) |
| RHC-016A | C | 0.15 actual | 016 | FR-03 FR-04 FR-07 SEC-04 EV-01 | Load bundled JSON samples into SQLite and remove ticket-specific processing. | Verify fresh and legacy setup, alternate IDs, missing records, ₹100 demo and v4 replay. | [Done locally](evidence/tasks/RHC-016A-sqlite-demo-fixtures/README.md) |
| RHC-016B | C | Unmeasured | 016A | FR-03 FR-04 FR-07 FR-16 FR-20 SEC-04 SEC-09 | Simplify policy and related search, reuse GPS measurements and share batch ingestion. | Check fare outcomes, one reconstruction, stale reads, concurrent access changes and seed rollback. | [Done locally](evidence/tasks/RHC-016B-retrieval-and-gps-reuse/README.md) |
| RHC-017 | C | 1.5 | 009, 013 | FR-04 NFR-04 SEC-03 SEC-06 | Connect protected generation through OpenAI, local SLM and rules-only fallback with explicit limits. `services/generation.py`, `tests/evidence/test_generation.py` | Offline adapters exercise timeout, invalid output, unsafe text and budget exhaustion. Record configured live checks separately under Q-06. | [Done locally](evidence/tasks/RHC-017-model-assistance-and-fallback/README.md). Live providers pending Q-06. |
| RHC-023 | C | 1 | 012, 016, 017, 022 | FR-09 FR-10 FR-20 BR-10 NEG-01 NFR-04 | Show model status and wire incident board, coarse trip map and scoped chat into the workbench. `frontend/src/workbench/Workbench.tsx`, `frontend/src/Incidents.tsx` | Verify OpenAI, local SLM and rules-only display. Verify local time, masked affected set, GPS escalation and denied home address query. No precise points in browser results. | [Done locally](evidence/tasks/RHC-023-support-workbench-and-incident-board/README.md) · [Support orchestration](evidence/tasks/RHC-023-support-workbench-and-incident-board/orchestrator.md) |

## M4 · Safety, compliance and approvals

### RHC-018 detection checks

- Run RHC-004 first on every report. Block both models, MCP and retrieval together. TKT-202 must still reach the restricted queue once within 60 seconds of validation.
- Use the [implicit danger example](USER_JOURNEYS_AND_DATA.md#implicit-danger-after-routing) as a deterministic regression. Use a separate synthetic paraphrase that the rules miss to test advisory screening of an ordinary complaint. A protected model suggestion should reach only the assigned Safety Admin for prompt review. Test an ordinary fare complaint as a negative control.
- Reject stale, malformed or duplicate flags. Verify a conflicting or late response cannot change severity, duplicate the queue entry, reset its receipt or deadline, or acknowledge the ticket. Check that no raw text reaches either provider or logs.
- Record advisory detections, false positives, misses and unavailable checks separately from deterministic recognition and routing. Separate scripted, OpenAI, local SLM and rules-only results. Reassess the one-hour estimate after RHC-017.

### M4 tasks

| Ticket | Block | Hours | After | PRD references | Objective and likely files | Acceptance test and evidence | Status |
| --- | --- | ---: | --- | --- | --- | --- | --- |
| RHC-018 | D | 1 | 004, 013, 017 | FR-05 FR-15 FR-20 BR-08 BR-14 SEC-01 SEC-09 | Complete S1–S4 deadlines, LLM-assisted safety detection after routing and read-only guidance for the next 15 minutes. `agents/safety.py`, `tools/safety_review.py` | Verify four severities, uncertainty, grant denial and the [detection checks](#rhc-018-detection-checks). Cover [safety wording regressions](#a-missed-and-overstated-safety-signals). | [Done locally with offline providers](evidence/tasks/RHC-018-safety-triage-and-deadlines/README.md). Q-03 policy and Q-06 live providers remain open. |
| RHC-019 | D | 1.5 | 009, 013 | FR-06 FR-20 BR-11 SEC-02 | Address finding F. Run local OCR on synthetic licences and compare protected prior findings through Driver Compliance. `agents/compliance.py`, `tools/licence_documents.py` | Cover consistent, expired, changed D-55120 and unreadable inputs. Escalate uncertainty without asserting fraud or suspending. | [Done locally](evidence/tasks/RHC-019-licence-ocr-and-verification/README.md). Native macOS OCR and protected API verified. |
| RHC-020 | D | 1 | 007, 014 | FR-08 BR-01 BR-09 BR-15 SEC-10 | Validate and persist refund and suspension proposals. Bind evidence, impact and policy to a separate approver. `routers/reviews/sensitive_actions.py`, `services/actions/approvals.py` | Reject each missing field, self-approval, stale versions and wrong grants. Audit rejections before any effect. | [Done locally](evidence/tasks/RHC-020-refund-and-suspension-approvals/README.md). Execution and React review remain scheduled. |
| RHC-021 | D | 1.5 | 020, 018 | FR-08 BR-09 NFR-03 SEC-08 | Simulate approved actions, verify effects, notify and reverse with audit records. `services/actions/simulator.py`, `tests/reviews/test_actions.py` | One effect per approved action on retry. Verify ₹100 refund and blocked new trips for D-55120 with retained history. Test reversal and failed verification. | [Done locally](evidence/tasks/RHC-021-action-execution-and-reversal/README.md). Effects and notices are simulated. |

## M5 · Console and agent integration

| Ticket | Block | Hours | After | PRD references | Objective and likely files | Acceptance test and evidence | Status |
| --- | --- | ---: | --- | --- | --- | --- | --- |
| RHC-022 | A | 1 | 005 | FR-09 FR-12 FR-13 SEC-04 | Start React shell with demo report, login, role navigation and one protected workbench result. `frontend/src/App.tsx`, `frontend/src/Report.tsx` | Submit TKT-101 and view cited result as Support. Confirm Rider sees only a receipt and no restricted menu. | [Done locally](evidence/tasks/RHC-022-rider-intake-and-role-navigation/README.md) |
| RHC-024 | D | 1 | 018, 019, 021, 022 | FR-09 FR-10 SEC-05 SEC-09 | Add restricted safety, licence and approval views using shared ticket components. `frontend/src/Approvals.tsx`, `frontend/src/LicenceReviews.tsx`, `frontend/src/Reveal.tsx`, `routers/reviews/unmask.py` | Switch reviewer accounts and complete both decisions. Check entitled UI-only unmask with reason and audit, and denied attempts. Verify [restricted assignment](#c-s1-delivery-depends-on-one-reviewer). | [Done locally](evidence/tasks/RHC-024-restricted-admin-reviews/README.md). Reviewer switching, simulated actions, local OCRia-nano and the audited synthetic licence image reveal verified. |
| RHC-025 | D | 0.5 | 002, 022 | FR-14 NEG-02 SEC-04 | Expose driver-owned trip and earnings view. `routers/drivers.py`, `frontend/src/Driver.tsx` | Owner sees T-401. Changed trip or earnings reference reveals nothing and logs a denial. | [Done locally](evidence/tasks/RHC-025-driver-trips-and-earnings/README.md). Verified owned records, cross-driver and missing-reference denials, and protected audit records. |
| RHC-026 | E | 1 | 021, 023, 024 | NFR-09 EV-01 SEC-08 | Connect trace IDs across ingestion, analysis, models and actions. Add a protected audit view. `services/audit.py`, `frontend/src/Audit.tsx` | Trace a ticket end to end. Reconcile denials, unmask and approval events, city rates, latency, lag, errors, tokens and cost. Deny unauthorised audit reads. Close [denial recording gaps](#b-missing-access-denial-audits). | [Done locally](evidence/tasks/RHC-026-audit-and-end-to-end-tracing/README.md) using fixtures and a mocked provider. |
| RHC-027 | E | 0.5 | 023, 024, 025, 026 | FR-10 FR-20 FR-15 SEC-04 | Replay the six PDF questions and all four specialist workflows. `tests/test_journeys.py` | Capture tool traces, human decisions and fallback. Prove isolation across tickets, agents and grants. | [Done locally](evidence/tasks/RHC-027-assignment-scenario-replay/README.md) |

## M6 · Evaluation and release gates

| Ticket | Block | Hours | After | PRD references | Objective and likely files | Acceptance test and evidence | Status |
| --- | --- | ---: | --- | --- | --- | --- | --- |
| RHC-028 | E | 2 | 027 | SEC-01 SEC-02 SEC-03 SEC-04 SEC-05 SEC-06 SEC-07 SEC-08 SEC-09 SEC-10 NEG-01 NEG-02 NEG-03 NEG-04 NEG-05 NEG-06 NEG-07 NEG-08 NEG-09 | Consolidate six independently reported security checks into the blocking suite. `ci/security.py`, `tests/security/test_denials.py`, `tests/security/test_sinks.py` | Preserve all [six security reports](#security-evidence-for-rhc-028) for the tested version. A failed or missing check prevents a pass. Verify [denial evidence](#b-missing-access-denial-audits). | [Done locally · 6/6 passed on `c3cb996f`](evidence/tasks/RHC-028-security-and-privacy-checks/README.md#current-local-result) |
| RHC-029 | E | 1.5 | 008, 027 | NFR-01 FR-04 FR-05 FR-06 FR-07 | Freeze the [evaluation baseline](#evaluation-baseline-for-rhc-029) and score it under [PRD §10](PRD.md#10-ai-quality-and-evaluation). `scripts/evaluation/evaluate_quality.py`, `tests/evaluation.py`, `docs/evidence/tasks/RHC-029-ai-quality-evaluation/` | Record sample sizes, thresholds, versions, failures and abstentions. Report rules-only, fixture, OpenAI and local SLM results separately. Mark missing model runs untested and report [known safety regressions](#a-missed-and-overstated-safety-signals) separately. | [Passed · all seven quality checks on 3b7377b5](evidence/tasks/RHC-029-ai-quality-evaluation/README.md) |
| RHC-030 | E | 2 | 006, 028, 029 | EV-03 SEC-03 NFR-01 | Build a versioned artefact and gate promotion to simulated local staging on functional, security and AI results. [Local runner](../ci/release.py), `docs/evidence/tasks/RHC-030-release-gates-and-staging/README.md` | Verify [three blocked and corrected promotion pairs](#local-staging-for-rhc-030). Preserve checksums and run records. Mark missing hosted CI evidence blocked. | [Passed locally · three promotion pairs · hosted evidence blocked](evidence/tasks/RHC-030-release-gates-and-staging/README.md) |
| RHC-031 | On receipt | 2 | 001 | EV-02 | When the panel pack arrives, assess and remediate its actual issue in the supplied project scope. Panel files on receipt, `tests/panel/`, `docs/evidence/panel.md` | Q-01 blocked until supplied. Record severity, affected data, root cause, fix, regression and independent verification. Re-estimate after inspection. | Todo |

### Evaluation baseline for RHC-029

**16 December 2026 · [Golden-set replay](evidence/tasks/RHC-029-ai-quality-evaluation/README.md#release-decision).** Safety passed with 60/60 correct and all 14 golden and 25 archived S1 cases on time. [A-26](CLIENTS.md#approved-assumptions-and-scope-decisions) makes the separate 100-case study optional. The [provider reviews](evidence/tasks/RHC-029-ai-quality-evaluation/README.md#provider-reviews-on-3b7377b5) passed with 52/52 supported OpenAI claims and 50/50 supported Qwen claims. Both declined 20/20 unsupported questions.

- Use the January 2026 [operations dataset](DATA_GUIDE.md#generate-the-local-dataset) as the baseline. Its chronological holdout contains 8,000 trips and supplies 50 labelled disputes, 60 safety reports and 20 labelled licence comparisons from 40 images. Record the dataset manifest digest, selected case IDs, prompt and model versions before evaluation.
- Record [existing rules-only dispute results](evidence/operations-dataset.md#deterministic-fare-dispute-workflow) as prior evidence. Reserve an independent test set for any approach tuned on the existing holdout. Report NYC fare amounts in their recorded currency and the INR regression separately.
- Apply [PRD §10](PRD.md#10-ai-quality-and-evaluation). Verify both frozen 30-case batches before scoring. Require 54/60 exact labels and all 14 golden S1 cases recognised and routed on time. Preserve the separate archived S1 check and the 50-document OCR check.
- Keep labels in the offline scorer and lock predictions before opening the answers. Evaluate OpenAI and the local SLM independently on the same protected cases. Apply the [release thresholds](PLANS.md#evidence-and-release-decisions), including zero missed S1s and zero seeded leaks.

### Security evidence for RHC-028

**Done locally · 16 December 2026.** The initial run on `9367d7c1` blocked four synthetic fixture matches. After reviewing those exact lines, all six checks passed on `c3cb996f`. NEG-01–09 passed with audit evidence and all three leakage counts were zero. [Both runs](evidence/tasks/RHC-028-security-and-privacy-checks/README.md#current-local-result) were recorded in `8a816bb2`. Repeat the suite alongside the functional and quality gates for RHC-030.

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
| RHC-032 | F | 1 | 017, 018, 027 | NFR-04 NFR-03 EV-04 | Exercise primary loss, both models down, MCP alone and combined loss, ChromaDB outage and event backlog. `tests/drills/test_outages.py` | S1 routed once. Verify fallback labels, keyword search, restored citations after reindex, simulated primary recovery and replay counts and lag. Replay [reviewer unavailability](#c-s1-delivery-depends-on-one-reviewer). | [Passed locally with fault injection](evidence/tasks/RHC-032-outage-and-recovery-drills/README.md) |
| RHC-033 | F | 1.5 | 012, 021, 026 | NFR-05 EV-05 FR-08 | Inject an airport fare regression in one synthetic city and recover without canary infrastructure. `tests/drills/test_rollback.py` | Detect and verify rollback within 15 minutes. Identify every affected trip and rider, approve corrective refunds and reconcile final totals. | [Passed locally with simulated billing](evidence/tasks/RHC-033-bad-release-rollback-and-refunds/README.md) |
| RHC-034 | F | 1.5 | 026, 027 | NFR-02 NFR-06 EV-06 | Measure scaled GPS replay, ≥1,000 tickets in 10 minutes and ≥50 concurrent copilot users. `tests/drills/load.py` | Record environment, throughput, P50/P95, error rate, first bottleneck, SQLite contention and PRD timing results. Inject S1 under load. | [Passed locally with rules-only generation](evidence/tasks/RHC-034-load-and-scalability-testing/README.md) |
| RHC-035 | F | 1 | 027 | FR-17 NFR-07 NFR-08 NFR-10 EV-07 | Reconcile architecture, trust boundaries, all current ADRs and every §4.1 row with actual implementation. `docs/ARCHITECTURES.md`, `docs/ADR.md`, `docs/scope.md` | Show broader fraud and A2A updates, capacity assumptions, availability targets, retention, residency and legal approvals. Mark unmeasured targets untested. | [Passed local design review](scope.md) |
| RHC-036 | G | 2.5 | 030, 032, 033, 034, 035 | EV-01 EV-07 FR-18 | Package the README, release notes, evidence index, scope, exceptions and risk register. `README.md`, `docs/release.md`, `docs/evidence/` | Verify all [release checklist items](#release-checklist-for-rhc-035-and-rhc-036) against the staged version. Record unresolved gaps and panel status explicitly. | [Staged ZIP verified locally · cf11d482](release.md) |
| RHC-037 | G | 1 | 036 | EV-08 FR-10 | Rehearse a timed design walkthrough and live demonstration with labelled fallback. `docs/demo.md` | Finish within ten minutes. Show incident, dispute, urgent safety, denial, independent approval, blocked CI and recovery evidence or disclose gaps. | [Automated passes complete · presenter timing pending](evidence/tasks/RHC-037-demo-rehearsal/README.md) |

For RHC-032 and RHC-034, include ingress, validation and durable queue receipt timings in the protected S1 evidence. Report both ingress-to-receipt and validation-to-receipt elapsed times. Capture human acknowledgement separately when available.

### Release checklist for RHC-035 and RHC-036

RHC-035 owns the first three rows. RHC-036 checks the whole package against the same release version. If staging is blocked, identify the candidate build and document what remains unverified. Recheck affected evidence after any fix.

| Deliverable | Acceptance criteria |
| --- | --- |
| Architecture | Compare prototype and production diagrams, trust boundaries, locations of clear data, capacity assumptions and remaining production work. |
| ADRs | Verify all records in [ADR.md](ADR.md) against implementation. Retain at least five with context, options, decision and trade-offs. |
| Scope matrix | Cover every major capability and PRD §4.1 row. Mark built, partially built, stubbed or designed only and describe additional production needs. |
| Release notes | Name the version, features, per-feature verification steps, simulations, known issues and functional, security, AI, load, failure and recovery results. Include [current operations dataset counts](DATA_GUIDE.md#generate-the-local-dataset), the chronological split and any variance from [PRD §8](PRD.md#8-dataset-requirements). |
| Residual risks | For each risk give likelihood, impact, current mitigation, proposed mitigation and an owner. |
| Exceptions and limitations | List every unmet security requirement and NFR, the reason and closure plan. Mark unmeasured targets untested. |
| Evidence pack | Link test reports, all six security checks, gate runs, negative tests, load results, failure recovery and rollback postmortem. Include panel remediation and independent verification when available or record EV-02 blocked. Verify links and sanitisation. |
| README | Reproduce setup, startup, test suites and dataset regeneration from a clean environment. Document prerequisites, source provenance, tested formats and all schema extensions. Report any steps that could not be verified. |

## Open extensions

Outside the baseline. References show the related core requirement. These rows extend its scope. RHC-038 is the first Should candidate. RHC-035 still covers the required production design even if none of these experiments run. Use the selection rule in [PLANS.md](PLANS.md). Extra days first cover unfinished mandatory work, retests and release evidence.

| Ticket | Block | Hours | After | PRD references | Objective and likely files | Acceptance test and evidence | Status |
| --- | --- | ---: | --- | --- | --- | --- | --- |
| RHC-038 | Optional | 1 | 026 | FR-19 NFR-09 | Add an operations panel to the incident board. `frontend/src/Incidents.tsx` | City totals match the audit view for the same window. | [Passed locally · Grafana and incident filters](evidence/monitoring.md) |
| RHC-039 | Optional | 1.5 | 016 | FR-16 | Corroborate additional GPS spoofing patterns. `agents/fraud.py` | Distinguish a seeded jump from a valid detour without inferring intent. | [Passed locally · two GPS patterns](evidence/tasks/RHC-039-gps-jump-patterns/README.md) |
| RHC-040 | Optional | 1.5 | 012, 016 | FR-16 | Check fake trips using movement and payment evidence. `agents/fraud.py` | Flag a seeded mismatch and preserve a legitimate trip. | Todo |
| RHC-041 | Optional | 2 | 012, 016 | FR-16 | Review repeated rider–driver pairs for collusion. `services/patterns.py` | Separate a seeded ring from recurring commute controls. | Todo |
| RHC-042 | Optional | 1.5 | 012, 016 | FR-16 | Check promo eligibility and repeated redemption. `services/promos.py` | Flag a duplicate and allow one eligible use. | Todo |
| RHC-043 | Optional | 2 | 011 | FR-02 | Detect surge and ETA anomalies by zone and time. `services/operations/incidents.py` | Flag seeded deviations and suppress routine peak demand. | Todo |
| RHC-044 | Optional | 1.5 | 029 | NFR-01 | Compare evaluation scores across versioned prompts and policies. `tests/evaluation.py` | Reproduce a known score regression on an unchanged holdout. | Todo |
| RHC-045 | Optional | 2 | 029 | NFR-01 | Add tone and clarity judging on screened responses. `tests/tone.py` | Compare with human labels and publish disagreement counts. | Todo |
| RHC-046 | Optional | 1.5 | 014, 017 | FR-03 SEC-01 | Summarise GPS into protected segments. `services/evidence/routes.py` | Compare token counts and decisions with zero raw coordinates. | Todo |
| RHC-047 | Optional | 2 | 021, 029 | FR-04 | Capture refund overrides for offline review. `services/feedback.py` | Compare a proposed correction on held-out tickets without changing live policy. | Todo |
| RHC-048 | Optional | 3 | 016, 027 | FR-17 FR-20 | Prototype asynchronous A2A updates to related disputes. `agents/handoff.py` | Accept a valid update once and reject stale, unrelated or revoked messages. | Todo |
| RHC-049 | Optional | 3 | 034, 035 | NFR-07 NFR-03 | Benchmark a partitioned GPS replay and PostgreSQL alternative. `tests/drills/scale.py` | Measure lag, throughput and record counts against the SQLite baseline. | Todo |
| RHC-050 | Optional | 2 | 032, 035 | NFR-08 NFR-04 | Exercise independent safety failover in an isolated environment. `tests/drills/failover.py` | Record recovery time and unique receipts without claiming annual availability. | Todo |
| RHC-051 | Optional | 2 | 035 | NFR-10 | Prototype regional retention and legal-hold controls on fixtures. `tests/retention.py` | Expire a record and its indexes while retaining the held record. | Todo |
| RHC-052 | Optional | 2 | 033 | NFR-05 | Low-priority canary experiment after mandatory recovery. `tests/drills/canary.py` | A sticky cohort rolls back to zero on confirmed overcharge. | Todo |
| RHC-053 | Optional | 2 | 010, 019 | FR-01 FR-06 FR-18 | Expand ingestion to the other trip format and licence PDFs. `services/operations/ingest.py` | Match normalised trip fields across formats and route uncertain PDF extraction to review. | Todo |
