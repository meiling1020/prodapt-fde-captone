# Architecture decision records

[System architecture](ARCHITECTURES.md) · [Client decision log](CLIENTS.md)

| Record | Decision |
| --- | --- |
| [ADR 01](#adr-01--application-stack) | Application stack |
| [ADR 02](#adr-02--sqlite-with-sqlalchemy-locally-and-postgresql-in-production) | SQLite with SQLAlchemy locally and PostgreSQL in production |
| [ADR 03](#adr-03--privacy-boundary) | Privacy boundary |
| [ADR 04](#adr-04--access-and-approval) | Access and approval |
| [ADR 05](#adr-05--vector-search-bm25-and-reciprocal-rank-fusion) | Vector search, BM25 and Reciprocal Rank Fusion |
| [ADR 06](#adr-06--model-use-and-safety) | Model use and safety |
| [ADR 07](#adr-07--synthetic-fare-policy-and-deterministic-refunds) | Synthetic fare policy and deterministic refunds |
| [ADR 08](#adr-08--four-scoped-langgraph-agents) | Four scoped LangGraph agents |

### Implementation review · 16 December 2026

The [candidate scope](scope.md) records delivery limits. These checks preserve the approved decisions.

| ADR | Implementation checked | Boundary |
| --- | --- | --- |
| 01 | [FastAPI assembly](../backend/app/main.py) and [React](../frontend/package.json) | Single backend |
| 02 | [Database](../backend/app/database.py) and [event publication](../backend/app/services/operations/ingest.py) | SQLite locally. PostgreSQL remains a production target |
| 03 | [Protected projections](../backend/app/security/privacy.py) and [images](../backend/app/security/images.py) | File isolation depends on host controls |
| 04 | [Access](../backend/app/security/access.py) and [approvals](../backend/app/services/actions/approvals.py) | External effects simulated |
| 05 | [Retrieval](../backend/app/services/evidence/search.py) | See the current [ADR 05 implementation](#adr-05--vector-search-bm25-and-reciprocal-rank-fusion) |
| 06 | [Intake](../backend/app/services/tickets/intake.py) and [generation](../backend/app/services/generation.py) | Direct routing independent of inference. Provider tests offline |
| 07 | [Route checks](../backend/app/services/evidence/routes.py) and [fare rules](../backend/app/services/evidence/fares.py) | Synthetic policy decisions, no live settlement |
| 08 | [Support](../backend/app/agents/support.py), [Fraud](../backend/app/agents/fraud.py), [Safety](../backend/app/agents/safety.py) and [Compliance](../backend/app/agents/compliance.py) | Local LangGraph workflows with one internal investigation |

## ADR 01 · Application stack

[Architecture · Local prototype](ARCHITECTURES.md#local-prototype)

- **Status** Approved at Gate 2.
- **Context** Four days and five console views.
- **Alternatives** Server-rendered Python pages, React with FastAPI, independent services.
- **Decision** Use one modular FastAPI backend, thin React views and a typed Support–Fraud handoff. Reuse Python ingestion, OCR and evaluation code. [Project layout](ARCHITECTURES.md#approved-project-structure)
- **Trade-off** React adds a build step but supports maps and queue updates. Keep business rules on the server.

## ADR 02 · SQLite with SQLAlchemy locally and PostgreSQL in production

[Architecture · Production target](ARCHITECTURES.md#production-target)

**Status** Approved at Gate 2 on 12 December 2026.

**Context** The four-day prototype needs durable approvals, audit records and replay with minimal setup. Production requires concurrent operators, independent safety processing and regional failover.

**Alternatives** Direct SQLite access follows AskBoard. PostgreSQL everywhere reduces environment differences but adds a local service. SQLite with SQLAlchemy follows the SmartDesk midterm.

- **Prototype.** Use one SQLite database and a durable event table. Enable foreign keys, write-ahead logging and a bounded busy timeout.
- **Transactions.** Keep batches small and run OCR, embeddings and models outside writes. Commit urgent reports, deadlines, queue entries and audit together. Commit each simulated effect with its unique action ID and audit record.
- **Production.** Use regional PostgreSQL replicas, connection pooling, scoped grants and row locks for outbox jobs. Process GPS through the [partitioned stream](ARCHITECTURES.md#production-target). Rebuild indexes from authorised projections in both environments.
- **Verification.** Restrict direct database access and test denied reads. Measure SQLite lock waits and S1 queue latency. Repeat isolation, money, timestamp, rollback and replay checks on PostgreSQL.

## ADR 03 · Privacy boundary

[Architecture · Local privacy boundaries](ARCHITECTURES.md#local-privacy-boundaries)

- **Status** Approved at Gate 2.
- **Context** Precise evidence is needed for reconstruction and OCR.
- **Alternatives** Redact on display or transform inside restricted processing.
- **Decision** Keep originals isolated and export only approved projections with per-sink checks. Restrict the SQLite database, journal files and backups locally. Use PostgreSQL schema grants and isolated service identities in production.
- **Trade-off** Extra transformation work and reduced map detail limit disclosure and simplify leakage tests.

## ADR 04 · Access and approval

[Architecture · Sensitive action](ARCHITECTURES.md#sensitive-action)

- **Status** Approved at Gate 2.
- **Context** One Admin role covers distinct duties.
- **Alternatives** Broad Admin access, separate login roles or grant-based checks.
- **Decision** Combine grants, resource ownership, live revocation and independent approval bound to evidence versions.
- **Trade-off** More permission tests and database reads, with narrower access and auditable decisions.

## ADR 05 · Vector search, BM25 and Reciprocal Rank Fusion

**Current implementation · 17 December 2026.** Pinecone can score bundled PDF clauses and eligible incident-window tickets using separate indexes. The incident service scopes ticket vectors by city, service, window and zone and accepts hosted scores only for the complete authorised ID set. SQLite provides exact cosine scores for fallback and for prior incident symptoms and cause profiles. BM25 and RRF apply to the ranked evidence. General historical support-case search remains open under [FR-07](PRD.md#fr-07-implementation-status). See [verification and privacy boundaries](evidence/tasks/RHC-015-hybrid-policy-retrieval-and-citations/operational-vectors.md).

**Earlier 17 December configuration.** A three-index setup separated policy, incident symptom and similar-case traffic for metrics. The recorded results apply to revision `c6502de0`.

**Historical decision, 16 December 2026.** The prototype uses Pinecone for bundled synthetic policy PDF vectors, backed by exact cosine search in SQLite. Other evidence vectors stay in SQLite. BM25, RRF, scope checks and citation verification still apply. This replaces the embedded ChromaDB package and its transitive orjson dependency after the release audit reported unresolved advisories.

[Architecture · Hybrid search contract](ARCHITECTURES.md#52-hybrid-search-contract)

**Status** Approved at Gate 2. Ranking parameters remain subject to evaluation.

**Context** Exact policy identifiers and paraphrased complaints need complementary retrieval. Keyword search must survive vector outages.

**Alternatives** BM25 alone misses semantic matches. PostgreSQL with pgvector and full-text search consolidates storage. A hosted index adds an external dependency.

**Decision** Use scoped SQLite vectors with optional hosted scores for supported sources and independent BM25 for lexical candidates. RRF merges rankings without calibrating unlike scores. Apply the [hybrid search contract](ARCHITECTURES.md#52-hybrid-search-contract) to each implemented retrieval path.

**Trade-off** Local and hosted vector copies require consistent versioning, deletion and rebuild checks. Record separate branch latency, fallback status and citation quality. Validate candidate counts and the RRF constant on held-out questions.

## ADR 06 · Model use and safety

[Architecture · Model availability and fallback](ARCHITECTURES.md#51-model-availability-and-fallback)

- **Status** Approved at Gate 2.
- **Context** Urgent routing must survive combined outages.
- **Alternatives** Model-led routing, MCP-only triage or direct rules with optional assistance.
- **Decision** Commit rule-based routing first. Use scoped agents for evidence and guidance through read-only MCP. Use OpenAI for generation with a local SLM backup. Both share identical privacy and authorisation checks.
- **Trade-off** Versioned rules need maintenance. The backup adds local resource and evaluation costs. Test each model and the rules-only path separately from offline fixtures.

## ADR 07 · Synthetic fare policy and deterministic refunds

[Architecture · Dispute and optional investigation](ARCHITECTURES.md#dispute-and-optional-investigation)

**Status** Approved for the prototype on 13 December 2026. Client validation remains open for refund rules (Q-02) and route thresholds (Q-05) in the [decision log](CLIENTS.md).

**Context** The [assignment](../AI-Powered_Ride-Hailing_Trust_Safety_and_Support_Copilot.pdf) requires evidence and policy citations for fare disputes (p. 1), an authorised approver who cannot self-approve (p. 3), and generated policy documents (p. 4). It leaves the fare formula and route thresholds open. The assignment’s 80% accuracy target measures agreement with labelled dispute decisions. GPS coverage is a separate prototype assumption.

**Decision** Generate versioned synthetic policies and select the applicable city and fare policy at pickup time. Verify the full policy before calculating a recommendation in Python. Hybrid search ranks clauses for the explanation. Changing retrieval limits or model names in `.env` cannot change the financial rules. Missing, conflicting or unreliable evidence results in `needs_review`.

| Rule | Prototype assumption from [PRD §6](PRD.md) | Rationale |
| --- | --- | --- |
| Route deviation | Distance exceeds the plan by **both** more than 20% and more than 1 km. Adjust the baseline for verified rider or dispatch changes. | The absolute limit filters small detours on short trips. The percentage limit accounts for longer trips. |
| GPS quality | Require at least 80% of expected samples, no gap over 60 seconds and no implausible jump. | A high overall sample count can hide a missing segment. |
| Excessive delay | Refer for review when the trip exceeds planned time by **both** more than 30% and more than 300 seconds. | Traffic or stops can explain a delay. Duration alone cannot establish an overcharge. |
| Refund amount | Subtract the justified fare and prior corrections from the settled fare. Floor at zero and cap at the remaining refundable balance. | Avoid compensating for an estimate difference or paying twice. |

**Approval boundary** Require a different authorised human to approve every prototype refund before simulated execution. The assignment establishes independent approval. Applying it to every amount is the prototype choice while the production threshold remains open.

**Example** On a ₹380 estimate and ₹640 settlement, a reconstructed ₹500 fare leaves ₹140 in verified excess. A previous ₹40 correction leaves a ₹100 recommendation if funds permit. The estimate alone cannot justify a ₹260 refund.

**Alternatives and trade-offs** Commercial policies would require a verified source and applicable version. Model-led eligibility could vary across runs. Synthetic rules make decisions reproducible but require maintenance when policy changes. The chosen thresholds illustrate the workflow and have yet to be calibrated against client data.

**Change process** Record client confirmation in the decision log and update the PRD. Publish a new policy version with an effective date, preserve historical versions and update the [reviewed tariffs](../backend/app/services/evidence/fares.py), [route checks](../backend/app/services/evidence/routes.py) and [refund calculation](../backend/app/agents/support.py) together as applicable. Check boundary tickets and replay labelled disputes before adopting the revision.

## ADR 08 · Four scoped LangGraph agents

**Status** Approved on 14 December 2026. The Support to Fraud pilot preceded the four-agent rollout.

**Context** The four agents already have distinct responsibilities, scoped MCP tools and predictable decision points. The Support to Fraud pilot validated a bounded handoff before the same orchestration approach was applied to Safety and Compliance.

**Decision** Define a separate local LangGraph workflow in each existing agent module. Support collects fare evidence and calls the Fraud graph only for an implausible jump. Fraud uses the authorised ticket, trip and evidence version to check GPS reliability. Safety chooses between post-intake advisory screening and assigned review guidance. Driver Compliance compares protected OCR findings and rechecks assignment and evidence before disclosure. Keep session tokens, tool sessions and the route cache in request context.

**Trade-off** LangGraph adds dependencies and makes specialist routing and verification steps explicit. The OpenAI Agents SDK also supports model-directed handoffs. Here the application chooses which specialist and tool permissions apply.

**Boundary** Use the existing protected audit and compile the graphs without persistence. Disable automatic LangSmith tracing for invocations. Optional LangSmith summaries record workflow and node names, timing, completion status and random trace relationships. S1 routing stays in deterministic intake. Refunds and suspensions continue through the independent human approval service. OpenAI, local SLM and rules-only fallback retain their existing configuration. [LangGraph diagram](ARCHITECTURES.md#langgraph-agent-workflows) · [Replay verification](evidence/tasks/RHC-027-assignment-scenario-replay/README.md#four-langgraph-agent-replay)

**17 December routing update.** The [RideDesk Support Agent](ARCHITECTURES.md#ridedesk-support-agent) owns conversational routing and delegates specialist work. Keeping routing in Support gives the four-agent design a single conversational entry point. The model suggests an allowed task for the selected record. The server resolves the specialist and checks access before routing and again before dispatch. An out-of-context request asks the reviewer to select the correct record. This keeps restricted evidence out of Support and reserves direct Fraud investigation for verified GPS jumps. A model outage leaves the existing scoped workflows available. A rejected routing response prompts clarification.

**15 December implementation update.** Fraud uses one scoped GPS handoff for implausible jumps. Support checks the linked trip, the observed route, settlement and policy to reach a deterministic disposition. A separate authorised reviewer approves any refund. [Fare rules and approval](#adr-07--synthetic-fare-policy-and-deterministic-refunds)

**Proxy threshold** Require at least 0.75 calibrated probability of the Yellow/Green Taxi disputed-payment code for an offline positive proxy prediction. The October evaluation has no positives at this threshold. Do not use the proxy for FHV case decisions; keep the refund calculation in ADR 07 independent of it.
