# Verification evidence

Use the [task list](../TASKS.md) and [PRD](../PRD.md) to trace each entry. Outcomes apply only to the listed scope and environment. Keep exact replay steps, input versions, limitations and sanitised records in each task directory. Add new suites and evidence as their tasks land.

See the [documentation review log](documentation-review.md) for editorial checks, the [backend workflow package verification](documentation-review.md#backend-workflow-packages--14-december-2026) for the router and service reorganisation, and the [delivery checkpoint history](delivery-checkpoints.md) for earlier forecasts and test results.

See the [assignment alignment review](assignment-alignment.md) for requirements coverage, the dated docs-to-code comparison and verification records.

| Task | Requirements | Check | Result | Record |
| --- | --- | --- | --- | --- |
| RHC-001 | EV-01, SEC-08 | Locked backend setup, loopback health, offline tests and exclusions | Passed locally | [Setup and prerequisites](tasks/RHC-001/README.md) |
| RHC-002 | FR-13, BR-13, SEC-04, SEC-07 | Role authentication, assignment, session invalidation and HTTPS lifecycle | Passed locally | [Access checks](tasks/RHC-002/README.md) |
| RHC-003 | FR-12, BR-12, BR-14, SEC-01, SEC-09 | Simulated intake, restricted routing, receipt privacy, audit and rollback | Passed locally | [Intake checks](tasks/RHC-003/README.md) |
| RHC-004 | FR-05, BR-08, NFR-02, SEC-09 | Offline S1 receipt, deadline, queue visibility, retries and rollback | Passed locally | [S1 checks](tasks/RHC-004/README.md) |
| RHC-005 | FR-03, FR-04, BR-02, NEG-01 | Cited fare recommendation, missing evidence, correction cap and audited refusals | Passed locally | [Dispute checks](tasks/RHC-005/README.md) |
| RHC-006 | EV-01, EV-03, SEC-08 | Broken health response, then restored response. Check process exits, build identity and suppression of fixture output. | Passed locally, including an expected failing run | [Replay steps](tasks/RHC-006/README.md) and [captured results](tasks/RHC-006/local-runs.txt) |
| RHC-006 | EV-03 | Hosted workflow invocation | Untested | [Workflow](../../.github/workflows/capstone-smoke.yml) |
| RHC-007 | FR-18, BR-10, SEC-04 | Record validation, four tool allowlists, pending assignment and denial contract | Passed locally | [Contracts and permissions](tasks/RHC-007/README.md) |
| RHC-008 | FR-11, FR-18, SEC-03 | Seeded public sampling, synthetic exercises and frozen holdouts | Passed locally | [Generation evidence](tasks/RHC-008/README.md) |
| RHC-008A | FR-11, FR-18, SEC-03 | Five monthly files, chronological split and holdout isolation | Passed locally | [Temporal sample](tasks/RHC-008A/README.md) |
| RHC-008B | FR-11, FR-18, SEC-03 | Monthly stratification, sampling quotas and frozen versions | Passed locally | [V3 sampling](tasks/RHC-008B/README.md) |
| RHC-008C | FR-03, FR-11, FR-18, SEC-03, BR-02, BR-04, BR-06, BR-07 | Evidence reconstruction and frozen v1–v4 verification | Passed locally | [V4 disputes](tasks/RHC-008C/README.md) |
| Operations dataset rebuild | FR-11, FR-18, SEC-03, BR-07 | One-month raw rebuild, counts, holdout isolation, privacy fixtures and SQLite replay | Passed locally | [Operations dataset verification](operations-dataset.md) |
| RHC-009 | SEC-01, SEC-02, SEC-03, SEC-06 | Local aliases, tool text, metadata and image protection | Passed locally | [Privacy checks](tasks/RHC-009/README.md) |
| RHC-010 | FR-01, FR-05, FR-18, BR-08, NFR-02, NFR-03, SEC-09 | Development ingestion, replay, direct safety routing and reviewer absence | Passed locally | [Reconciliation and replay](tasks/RHC-010/README.md) |
| RHC-011 | FR-02, BR-05 | Local incident groups, ranking, zone roll-up and late revisions | Passed locally | [Five development incidents](tasks/RHC-011/README.md) |
| RHC-011A | FR-01, FR-02, FR-05, FR-13, EV-03 | Consolidation and direct JSONL loading | Passed locally | [Regression evidence](tasks/RHC-011A/README.md) |
| RHC-012 | FR-02, BR-03, SEC-01 | Distinct settlements, corrections and affected rider aliases | Passed locally | [Payment reconciliation](tasks/RHC-012/README.md) |
| RHC-013 | FR-15, FR-20, SEC-04, SEC-09 | Five scoped read-only tools, isolation, revocation and version checks | Passed locally | [MCP evidence](tasks/RHC-013/README.md) |
| RHC-014 | FR-03, FR-04, BR-02, BR-03, BR-06, BR-07 | Measured routes, fare components, payment overlap and ten development decisions | Passed locally | [Fare evidence](tasks/RHC-014/README.md) |
| Deterministic fare review | FR-03, FR-04, FR-08, BR-02–04, BR-06–07, NFR-03 | Verified route, settlement and policy, explicit payment review, independent approval and retry | Passed locally | [Fare workflow verification](operations-dataset.md#deterministic-fare-dispute-workflow) |
| RHC-015 | FR-07, BR-04, SEC-09 | Scoped policy retrieval, RRF, citation checks, safety exclusion and BM25 fallback | Passed locally | [Retrieval evidence](tasks/RHC-015/README.md) |
| RHC-016 | FR-16, FR-20, SEC-04 | GPS handoff, restricted trace, clean control and rejected results | Passed locally | [GPS review evidence](tasks/RHC-016/README.md) |
| Rider evidence and Fraud review | FR-03, FR-04, FR-07, FR-15, FR-16, SEC-04 | Owned Rider links, Route analysis, scoped Fraud finding and unchanged refund rules | Passed locally with development cases. Classifier results are historical. | [Regression and development replay](tasks/RHC-016/classifier-evaluation.md#rider-evidence-links-route-analysis-and-fraud-shadow-replay) |
| TLC payment-dispute proxy evaluation | FR-03, FR-16, AI-quality | Real Yellow/Green Taxi codes, temporal October test and 75% threshold | Passed offline replay; no 75% positives; FHV applicability blocked | [Counts and limitations](tasks/RHC-016/classifier-evaluation.md#tlc-disputed-payment-proxy-evaluation) |
| RHC-016A | FR-03, FR-04, FR-07, SEC-04, EV-01 | SQLite demo seed, legacy setup, alternate IDs and missing evidence | Passed locally | [Seed evidence](tasks/RHC-016A/README.md) |
| RHC-016B | FR-03, FR-04, FR-07, FR-16, FR-20, SEC-04, SEC-09 | Retrieval, GPS reuse and shared batch ingestion | Passed locally | [Regression evidence](tasks/RHC-016B/README.md) |
| RHC-017 | FR-04, NFR-04, SEC-03, SEC-06 | Protected model assistance, provider fallback and usage limits | Passed offline. Live providers untested | [Generation evidence](tasks/RHC-017/README.md) |
| RHC-023 | FR-09, FR-10, FR-13, BR-10, NEG-01, NFR-04 | Model status, incident board, coarse trip map, scoped chat and category-specific ticket details | Passed locally | [Browser evidence](tasks/RHC-023/README.md) and [ticket details](tasks/RHC-023/README.md#ticket-details-by-category) |
| RHC-018 | FR-05, FR-15, FR-20, BR-08, BR-14, SEC-01, SEC-09 | S1–S4, post-commit advisory screening and assigned MCP guidance | Passed offline. Live providers and holdout untested | [Safety evidence](tasks/RHC-018/README.md) |
| RHC-019 | FR-06, FR-20, BR-11, SEC-02, SEC-04 | Scoped local licence OCR, expiry, identifier checks and portrait masking | Passed locally on synthetic fixtures | [Licence verification](tasks/RHC-019/README.md) |
| RHC-020 | FR-08, BR-01, BR-09, BR-15, SEC-10 | Both proposals, separate grants, stale evidence, replay, concurrent decisions and safe denial audits | Passed locally on synthetic fixtures | [Approval decisions](tasks/RHC-020/README.md) |
| RHC-021 | FR-08, FR-09, BR-09, NFR-03, SEC-08 | Ticket metadata, local refund and suspension execution, verification, simulated notices, idempotency and reversal | Passed locally on synthetic fixtures | [Simulator evidence](tasks/RHC-021/README.md) |
| RHC-022 | FR-09, FR-12, FR-13, SEC-04 | Browser receipts, login, role navigation and protected fare recommendation | Passed locally | [React workflow](tasks/RHC-022/README.md) |
| RHC-024 | FR-09, FR-10, SEC-05, SEC-09 | Restricted Safety, licence and approval screens, reviewer switching, LiteParse OCR and audited synthetic image reveals | Passed locally with OCRia-nano and Chrome | [Review screen evidence](tasks/RHC-024/README.md) |
| RHC-025 | FR-14, NEG-02, SEC-04 | Driver-owned trips and earnings, cross-driver concealment and denial audit | Passed locally through the API, SQLite and Chrome | [Driver records verification](tasks/RHC-025/README.md) |
| RHC-026 | NFR-09, EV-01, SEC-08 | Protected Audit page and ticket tracing from intake and evidence publication to verified action | Passed locally. OpenAI usage and cost verified with a mocked provider. | [Tracing, audit and backend simplification evidence](tasks/RHC-026/README.md) |
| RHC-027 | FR-10, FR-15, FR-20, SEC-04 | Six assignment examples, four specialists, scoped tool reads, human decisions and fallback | Passed locally with synthetic evidence and offline adapters. | [Assignment replay results](tasks/RHC-027/README.md) |
| RHC-028 | SEC-01–SEC-10, NEG-01–NEG-09 | Six local security checks for one build | Five passed. Dependency advisories block promotion. | [Security reports](tasks/RHC-028/README.md) |
| RHC-029 | NFR-01, FR-04–FR-07 | Golden Safety regression, archived S1 routing, grounded provider answers and OCR | Passed for the signed candidate. Provider prompts were revised and replayed on the same 70 questions. | [Signed quality evidence](tasks/RHC-030/ai-quality.md#signed-release-evidence--16-december-2026) |
| RHC-030 | EV-03 | Functional, Security and signed AI-quality gates | All three passed on the hosted branch run for `16ca688`. PR merge-checkout evidence and staging promotion remain outstanding. | [Commit and run history](tasks/RHC-030/README.md#release-branch-commit-and-run-history) · [Signed result](tasks/RHC-030/ai-quality.md#signed-release-evidence--16-december-2026) |
| RHC-032 | EV-04, NFR-03, NFR-04 | Provider and MCP outages, durable S1 routing, Chroma recovery and GPS catch-up | Passed locally with fault injection | [Drill results and timings](tasks/RHC-032/README.md) |
| RHC-031 | EV-02 | Panel issue remediation and verification | Blocked | Awaiting panel pack under PRD Q-01 |

The local smoke demonstration does not establish release promotion, production readiness or full security coverage.
