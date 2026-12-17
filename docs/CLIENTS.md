# Client decisions and clarifications

## Status and authority

- **11 December 2026.** Gate 0 approved after the user reviewed role provenance. [Discovery](DISCOVERY.md)
- **12 December 2026.** Gates 1–3 approved for the PRD, architecture and task plan. [PRD](PRD.md) · [Architecture](ARCHITECTURES.md) · [Plan](PLANS.md)
- Start with four days and reassess after each working increment within the approved 4–7 day plan. The calendar deadline and available hours remain open.
- The decisions below record project assumptions. See the [assignment](../AI-Powered_Ride-Hailing_Trust_Safety_and_Support_Copilot.pdf) for supplied requirements and [prompt workflow](PROMPTS.md) for the review process.

## Role provenance clarification

| Role/persona | Evidence and status |
| --- | --- |
| Support agent/general support | Explicit in sample queries and access tests, assignment pages 1–2 |
| Safety team | Explicit restricted audience on page 2; “safety specialist” is a proposed persona name |
| Trust and safety lead | Explicit deactivation approver on page 3 |
| Legal approver | Page 3 requires legal approval and a valid disclosure request reference; the persona name is an interpretation |
| Driver | Explicit cross-driver access test on page 2; does not mandate a full driver UI |
| Driver compliance reviewer | Proposed persona derived from document verification/human review; not a prescribed role |
| Refund approver | Proposed entitlement; page 3 requires an authorised approver but does not name a refund role |

A-14 maps these duties to grants on the prototype Admin role.

## Approved assumptions and scope decisions

The user approved these defaults for the prototype. See the open questions below for policy decisions that still need confirmation.

| ID | Decision/default | Rationale and acceptance example |
| --- | --- | --- |
| A-01 | Local prototype with a provisional four-day planning budget; no full rider-facing application | Latest user correction supersedes the one-week budget; focus on operational journeys and evidence, with simulated rider notifications |
| A-02 | Policies are the fourth core ingestion source alongside trips, GPS and tickets | Refund explanations require policy evidence; image blurring still works independently of OCR coverage |
| A-03 | Implement driver deactivation and refund issuance as the two sensitive actions | Covers intervention and corrective refunds; actions execute only in a simulator |
| A-04 | All prototype refunds require independent human approval | Safe simplification while the production threshold remains unspecified; a proposed refund cannot execute before approval |
| A-05 | Resolve policy applicability by event-time effective policy with relevant city/category | Missing or conflicting applicable policies result in manual review, not an invented refund |
| A-06 | Configurable 30-minute incident windows, supported by city/service/error evidence | Fits the payment example; unrelated tickets and window-boundary tickets must be tested |
| A-07 | Explicitly synthetic S1–S4 policy with conservative escalation of uncertain high-risk tickets | Enables labelled evaluation; exact severity definitions and timelines still need specification |
| A-08 | Deny access/unmask by default unless explicitly entitled | Support cannot retrieve home/history or safety details; persona names alone grant no privileges |
| A-09 | Configurable distance/time deviation rules with exceptions and an insufficient-data outcome | GPS gaps or legitimate stops must not automatically imply a refund; numeric thresholds remain open |
| A-10 | Deterministic offline tests and explicitly configured live evaluation using protected data | Reproducible checks do not depend on network access; offline results are not represented as live-model quality |
| A-11 | Limited synthetic-document OCR, expiry and prior-document comparison | A mismatch is flagged for review, not declared forgery; unfinished coverage is disclosed |
| A-12 | Preserve NYC provenance; separately label synthetic Bengaluru zones/routes and INR fares | Never claim NYC coordinates or source fares are Bengaluru observations |
| A-13 | Measure latency from validated acceptance to persisted outcome/completed response; safety ends at human-queue receipt | Reports expose timing boundaries; escalation latency is not the duration of human investigation |
| A-14 | Use Support Agent, Admin and Driver as early prototype account roles. Consolidate the five internal personas as Admin duties | Grant safety-team access, trust and safety lead authority, compliance access, refund approval and UI unmasking explicitly. An Admin without the relevant grant is denied. Use distinct requester and approver identities. Carry legal approval and a valid disclosure reference in production design |
| A-15 | Riders sign in to submit simulated reports and receive a receipt. Support can run authenticated API fixtures. Updated 14 December 2026. | Apply the same routing to both paths. Safety signals override a conflicting complaint category. |
| A-16 | Deactivating D-55120 temporarily suspends new trips pending investigation | A different Admin with lead authority approves. Verify the simulated block and preserve history. |
| A-17 | Support and Fraud share one read-only MCP server with Safety and Driver Compliance under A-22. Support asks Fraud to investigate one GPS anomaly and uses the result in the dispute. | Use an internal handoff with ticket and tool permissions. Full A2A and additional fraud scenarios remain open as time permits. |
| A-18 | The backend runs deterministic safety checks directly at intake. Shared MCP exposes read-only review for authorised safety Admins. | S1 reaches the restricted queue within 60 seconds even during simultaneous LLM and MCP failure. Rechecks cannot duplicate escalation or change deadlines. |
| A-19 | Group incidents locally by city, zone, service and time window. Combine zones only for an evidenced common cause. | Separate unrelated local map errors. Reconcile city-wide payment totals without double counting. Window boundary details remain proposed. |
| A-20 | Apply one proposal contract to refunds and suspensions | Require target, requester, reason, evidence, expected impact and policy clause. Reject incomplete proposals and verify independently approved simulated effects. |
| A-21 | Preserve the four-day budget. The incident-board operations panel remains a Should. A-22 supersedes the earlier optional priority for licence checks. | Image blurring, privacy tests, traces, audit and metrics remain mandatory. Record deferred scope explicitly. |
| A-22 | Implement Support, Safety, Driver Compliance and Fraud with permission-filtered shared ticket context in one backend. This supersedes the earlier two-agent limit. | Demonstrate the GPS handoff, post-routing safety guidance and a working synthetic licence check. Preserve A-18, one shared read-only MCP server, independent approval and the four-day budget. Full A2A and additional fraud scenarios remain open as time permits. |
| A-23 | Start with one working ticket and add one tested workflow at a time. Keep every production design topic open for implementation as time permits. | Preserve the four-agent baseline, required evidence and four-day budget. Select feasible extensions by value, dependencies and effort. Report actual coverage at release. |
| A-24 | Historical v2 decision. Use October 2025 and January, April and July 2026 for v2 development, sampling 10,000 NYC HVFHV trips per month. Reserve 10,000 October 2026 trips for temporal testing. | Keep the 80/20 split chronological. Freeze configuration before testing and exclude October 2026 from tuning and retrieval indexes. Preserve v1. [Local v2 generation and split verification](evidence/tasks/RHC-008-public-and-synthetic-data-generation/DECISIONS.md#v2) completed on 12 December 2026. |
| A-25 | Historical v3 decision. Stratify each NYC month by peak hours, day type, pickup-zone demand, distance and fare. Preserve 40,000 development and 10,000 testing trips. | The [current generator](evidence/tasks/RHC-008-public-and-synthetic-data-generation/README.md) retains the strata and uses January 2026 only. See the [v3 decision and allocation comparison](evidence/tasks/RHC-008-public-and-synthetic-data-generation/DECISIONS.md#v3). |
| A-26 | Use the existing 60 human-labelled SV3 cases for the prototype Safety release gate. | 16 December 2026. Require ≥54 correct and all 14 S1 cases on time. Keep all 25 archived S1 checks. The optional 100-case blind study measures generalisation separately. |

The [PRD](PRD.md) records target formats and minimum schemas in §8.1, including README documentation of extensions. Its §4.1 matrix tracks production coverage for each advanced capability. Keep policy search, the five console views and authorised lookups in the planned prototype. A-23 supersedes earlier implementation cutoffs. Required production design coverage still applies.

## Open questions and dependencies

Keep these items open for client or trainer confirmation. See [PRD §14](PRD.md#14-open-questions-and-external-dependencies) for prototype defaults.

| ID | Priority | Open item | Current position |
| --- | --- | --- | --- |
| Q-01 | High | Panel seed-pack delivery location and date | Not present at discovery; required remediation cannot be claimed complete |
| Q-02 | High | Refund calculation, production approval threshold and approver assignment | All prototype refunds require approval. BR-02 and BR-03 provide synthetic calculation rules. |
| Q-03 | High | S1–S4 definitions, response timelines and labelled examples | BR-08 provides proposed synthetic definitions and deadlines. |
| Q-04 | High | Exact Admin permission assignments, raw-evidence access and UI unmask entitlements | Shared Admin role approved for the prototype. Safety access, approval authority and unmasking remain separately granted and denied by default |
| Q-05 | High | Route distance/time thresholds and traffic, stops and GPS-gap treatment | BR-06 and BR-07 provide configurable prototype criteria. |
| Q-06 | High | OpenAI model and access, local SLM model/runtime, hardware and budget | OpenAI is primary and a local SLM is the backup. Verify both separately from fixtures. |
| Q-07 | Medium | Policy version/effective-date ties, precedence and exceptions | Event-time applicability and manual review for conflicts approved |
| Q-08 | Medium | Incident window boundary, late-event and multi-window behavior | Use the 30-minute default and BR-05 boundaries in the prototype. |
| Q-09 | Medium | Overall severity-accuracy and citation-faithfulness gate thresholds, holdout size and document precision | Assignment requires gates; only dispute agreement >=80% and zero missed highest-severity tickets have supplied accuracy targets |
| Q-10 | Medium | Dataset access/terms, local capacity and CI execution environment | See the data guide for provenance and the evidence index for measured local checks. Production capacity and CI environment remain open. |
| Q-11 | High | Calendar deadline and available hours | Reassess the 4–7 day plan after every working increment. |

## Approval history

| Date | Event | Effect |
| --- | --- | --- |
| 2026-12-11 | Discovery proposal presented under Prompt 1 | Scope, defaults, risks and unanswered decisions available for review |
| 2026-12-11 | User asked where the roles came from | Explicit PDF roles/permissions distinguished from proposed personas |
| 2026-12-11 | User: “okay understood approved” | Gate 0 approved; discovery and decision records may be saved |
| 2026-12-11 | User rejected the one-week assumption and corrected the shorter budget to “sorry 4 days” | Use four days provisionally; retain mandatory requirements and surface feasibility risks |
| 2026-12-12 | User requested a shared Admin role for the five internal personas | Update discovery and the PRD. Preserve role-specific permissions and independent approval |
| 2026-12-12 | User confirmed simulated intake, temporary suspension, the two-agent scope, shared MCP and independent safety escalation, then requested the alignment updates | Apply A-15 through A-21 within the four-day budget |
| 2026-12-12 | User selected implementation of all four specialist agents with shared ticket context | A-22 replaces the two-agent scope. The original budget still applies. |
| 2026-12-12 | User requested incremental delivery and maximum feasible coverage | A-23 keeps further implementation open as time permits. |
| 2026-12-12 | User confirmed the safety access distinction and approved Gate 1 | Use [PRD v0.7](PRD.md) defaults for the prototype and proceed to Prompt 3. Safety Admins can view restricted reports. No role sees them in similar-case lists or general support. |
| 2026-12-12 | User selected ChromaDB and BM25 with Reciprocal Rank Fusion (RRF) for hybrid search | Apply to Gate 2 retrieval and keep BM25 available during vector outages. |
| 2026-12-12 | User selected SQLite with SQLAlchemy for the four-day prototype and PostgreSQL for production | Apply to Gate 2 architecture and ADR-02. Keep ChromaDB, BM25 and RRF in both environments. |
| 2026-12-12 | User approved the simplified Gate 2 architecture and project structure, keeping agent handoff and production scalability | Use one modular FastAPI backend, React, one SQLite database, batch event processing and structured logs with an audit view. Preserve the four agents, typed Support–Fraud handoff, shared MCP and direct safety routing. Keep PostgreSQL and distributed scaling in the production design. |
| 2026-12-12 | User requested explicit privacy boundaries and selected OpenAI with local SLM backup | Apply the same controls to both paths. Keep direct safety triage independent of both models and MCP. |
| 2026-12-12 | User approved GPS downsampling for the prototype and assigned lower priority to canary releases | Downsample routine trips, retain four-second samples for selected investigations and run scaled GPS replay separately. Keep the bad-release drill mandatory. Canary rollout is an optional extension after required work. |
| 2026-12-12 | User approved [AGENTS.md](../AGENTS.md) and requested Prompt 5 | Prepared the roadmap and task list for review. |
| 2026-12-12 | User approved Gate 3 and requested Prompt 6 | Follow the [4–7 day plan](PLANS.md) and [task list](TASKS.md), starting with RHC-001. |
| 2026-12-12 | User requested LLM-assisted safety detection in RHC-018 | Add advisory checks for implicit danger after routing. Preserve direct S1 escalation without waiting for either model or MCP. Keep human review and read-only MCP permissions. |
| 2026-12-12 | User approved the five-month temporal split in A-24 | Recorded as the v2 milestone within RHC-008. Verify the October 2026 HVFHV file before using it. |
| 2026-12-14 | User requested a dedicated sign-in page and a Rider account for report submission | Seed R-101, require authentication for intake and route each validated report into a persisted ticket. |
| 2026-12-16 | User requested operational incident access for authorised Admins | Apply PRD §2.3 assigned access by city. ADM-01 covers Bengaluru and NYC. Support retains both cities. Incident access grants no extra ticket, safety, unmasking or approval rights. |

### Open refinements after Gate 1

- Keep A-13 for now. Revisit starting the S1 clock at initial receipt, including validation delay.
- Keep existing keyed retries and duplicate prevention. Revisit missing-key rejection and explicit concurrent retry tests.
- Production rules and external dependencies in PRD §14 remain open.
