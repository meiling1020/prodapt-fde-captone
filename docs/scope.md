# RideDesk prototype and production scope

**16 December 2026 · RHC-035 · Reviewed against staged source `cf11d482`**

**Later Safety decision.** The [60-case golden regression](evidence/tasks/RHC-029-ai-quality-evaluation/README.md#release-decision) supersedes the independent sample requirement for subsequent prototype builds. The [FR-07 retrieval row](PRD.md#fr-07-implementation-status) also reflects the 17 December implementation review. Other results below describe the earlier candidate.

This review covers FR-17, NFR-07, NFR-08, NFR-10 and the architecture portion of EV-07. [Requirements](PRD.md) · [Architecture](ARCHITECTURES.md) · [Decision records](ADR.md) · [Test evidence](evidence/index.md)

**Built** means a local workflow has test evidence. **Partially built** identifies a working subset or unmet acceptance check. **Stubbed** means a simulator stands in for an external system. **Designed only** means the capability has no demonstrated runtime path. None of these ratings certifies production performance.

## Core workflows and controls

| Capability | Status | Local evidence or limit | Additional production work |
| --- | --- | --- | --- |
| Dataset, ingestion and replay | Built | [Public sample and synthetic enrichment](evidence/operations-dataset.md), SQLite event replay | Authenticate upstream feeds, reconcile per partition and isolate regional data |
| Incident correlation and payments | Built | [Five labelled incidents](evidence/tasks/RHC-011-incident-correlation-and-cause-ranking/README.md), [settlement reconciliation](evidence/tasks/RHC-012-duplicate-payment-detection/README.md) | Maintain an alert registry and validate ranking against unseen incidents |
| Route reconstruction and refunds | Built | [GPS deviation and cited fare decisions](evidence/tasks/RHC-014-route-and-fare-reconstruction/README.md) | Validate city policies, map versions and settlement feeds |

| Rider intake and safety | Built | [Golden regression](evidence/tasks/RHC-029-ai-quality-evaluation/README.md#release-decision) passed 60/60 with timely S1 receipts in both cohorts | Check unseen cases and exercise regional failover |
| Driver verification | Built | [Local OCR and prior licence comparison](evidence/tasks/RHC-024-restricted-admin-reviews/README.md) on synthetic images | Validate document variants and integrate authorised verification sources |
| Console, identity and tools | Built | [Role journeys](evidence/tasks/RHC-027-assignment-scenario-replay/README.md), [driver ownership](evidence/tasks/RHC-025-driver-trips-and-earnings/README.md), [scoped MCP](evidence/tasks/RHC-013-read-only-mcp-tools/README.md) | Federate identities and propagate revocation across services |
| Privacy and restricted reveals | Built | [Seeded sink, denial and image checks](evidence/tasks/RHC-028-security-and-privacy-checks/README.md) with mock model transport | Isolate storage identities, manage keys and repeat checks on deployed integrations |
| Hybrid retrieval and answers | Partially built | Scoped policy citations and incident analysis are implemented. Ticket vector refresh lag can affect suggested groups and cause evidence. General historical support-case search is pending. Earlier provider review found supported claims and incomplete fare overviews. [FR-07 status](PRD.md#fr-07-implementation-status) · [Vector freshness limitation](reference/INCIDENTS.md#ticket-vector-freshness-limitation) | Validate incident grouping and cause rankings at different refresh intervals. Add authorised historical case search with city, category and date filters. Test policy coverage on unseen questions. |
| Model assistance | Partially built | [OpenAI and Qwen](evidence/tasks/RHC-029-ai-quality-evaluation/README.md#release-decision) passed the scoped policy review. Runtime fallback tests use fixtures | Validate sustained latency, cost and privacy under regional load |
| Refund and temporary suspension approvals | Built | [Independent decisions and rechecks](evidence/tasks/RHC-020-refund-and-suspension-approvals/README.md) | Integrate authoritative entitlements and durable cross-service approvals |
| Payments, suspension effects and notifications | Stubbed | [Verified simulated effects and reversals](evidence/tasks/RHC-021-action-execution-and-reversal/README.md) | Reconcile idempotent provider receipts and masked delivery |
| Rider blocking and police disclosure | Designed only | No local execution | Require independent approval, legal review for disclosure and audited delivery |
| Resilience and capacity | Partially built | [Outages](evidence/tasks/RHC-032-outage-and-recovery-drills/README.md), [rollback](evidence/tasks/RHC-033-bad-release-rollback-and-refunds/README.md) and [local burst](evidence/tasks/RHC-034-load-and-scalability-testing/README.md) passed | Test sustained regional load, skew, backups and failover. Production throughput and availability untested |
| Release controls | Partially built | [Three local promotion pairs](evidence/tasks/RHC-030-release-gates-and-staging/README.md) passed | Verify hosted deployment and complete panel remediation |
| Residency and retention | Designed only | Local files share a host | Approve regional storage, hold and expiry rules and verify deletion across replicas and backups |

## Advanced capabilities

| PRD §4.1 capability | Status | Local evidence or limit | Additional production work |
| --- | --- | --- | --- |
| Multi-agent orchestration | Built | [Four scoped workflows](evidence/tasks/RHC-027-assignment-scenario-replay/README.md) | Reauthorise each service hop and isolate safety context |
| Fraud-to-support communication | Partially built | [One synchronous GPS handoff](evidence/tasks/RHC-016-support-to-fraud-gps-handoff/README.md) | Deliver later findings to each eligible dispute and invalidate stale proposals |
| GPS spoofing | Partially built | [Isolated spikes and separate jumps](evidence/tasks/RHC-039-gps-jump-patterns/README.md) trigger manual review. Intent remains unknown | Corroborate independent signals and measure false positives |
| Fake trips | Designed only | No validated detector | Cross-check movement, trip lifecycle and settlements |
| Rider–driver collusion | Designed only | No linked-party detector | Compare repeated pairs with local controls before human review |
| Promo abuse | Designed only | No eligibility workflow | Reconcile eligibility and repeated redemptions across tokenised accounts |
| Surge and ETA anomalies | Designed only | Incident grouping alone cannot detect baseline shifts | Compare zone and time cohorts with minimum sample sizes |
| AI evaluation | Partially built | [Offline results](evidence/tasks/RHC-029-ai-quality-evaluation/README.md) include 50/50 dispute decisions. Fresh safety score of 84/100 is provisional | Freeze independent labels and repeat gates per policy and model version |
| LLM-as-judge | Designed only | No validated tone score | Calibrate protected tone and clarity ratings against human review |
| GPS token optimisation | Partially built | Protected route metrics, token savings untested | Compare rounded segments against baseline token cost and decision agreement |
| Refund override feedback | Designed only | Approval history alone does not update rules | Review reasons, test revisions on held-out cases and require change approval |
| Operations dashboard | Partially built | [Grafana city totals and incident windows](evidence/monitoring.md), [protected traces](evidence/tasks/RHC-026-audit-and-end-to-end-tracing/README.md) | Validate live provider costs, regional capacity and shared identity |

## Verification

The [staged review](evidence/tasks/RHC-036-release-packaging-and-verification/README.md#staged-verification) covers the implementation references for eight ADRs and the twelve advanced capabilities. Earlier load measurements retain their original build limits. Panel remediation remains blocked. Production scale, availability and regulatory compliance remain untested.
