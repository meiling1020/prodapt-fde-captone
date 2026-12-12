# Ride-hailing copilot · Prototype and production architectures

**Gate 2 · Approved** · 12 December 2026 · Four-day prototype

[Assignment](../AI-Powered_Ride-Hailing_Trust_Safety_and_Support_Copilot.pdf) · [Discovery](DISCOVERY.md) · [Approved PRD v0.7](PRD.md) · [User journeys and data examples](USER_JOURNEYS_AND_DATA.md) · [Decision log](CLIENTS.md)

**Visual guide** · [Local system](#local-prototype) · [Privacy](#local-privacy-boundaries) · [Production](#production-target) · [Three workflows](#2-three-critical-sequences) · [Four agents](#3-four-agents-and-shared-tools) · [Search and fallback](#52-hybrid-search-contract)

![RideDesk architecture. React connects to FastAPI and SQLite. Safety rules route urgent reports directly. Four agents use read-only MCP tools, protected search and model fallback. Separate human approval gates simulated actions. The production target isolates regional safety queues.](images/architecture-overview.svg)

[Open the full-size architecture diagram](images/architecture-overview.svg) · [See actions and tools by role](USER_JOURNEYS_AND_DATA.md#use-case-guide)

The diagram shows the approved design. The three numbered sections cover the local prototype. The bottom panel shows the production target. Expand the detailed flows in §1 to trace individual connections. For the implementation status, see the [task list](TASKS.md) and [evidence index](evidence/index.md).

**Approved design.** Build one FastAPI application with four specialist workflows, a shared read-only MCP server and a small React console. Use ChromaDB for semantic search and BM25 for keyword search. Merge their rankings with Reciprocal Rank Fusion (RRF). Use SQLite through SQLAlchemy for prototype transactions and durable queues. Use PostgreSQL in production. Start with a synthetic ₹380 estimate and ₹640 charge. Show the evidence behind the decision, including why a ₹260 difference alone cannot establish a refund.

Gate 2 approves the simplified prototype, project layout and production design. The [4–7 day delivery plan](PLANS.md) starts with one working fare dispute and direct safety routing. Add the remaining workflows incrementally under PRD §13.

## 1. Prototype and production boundaries

| Area | Four-day prototype | Production target |
| --- | --- | --- |
| Application | FastAPI backend, React console and simulated Rider form | Authenticated platform integrations and regional services |
| Storage | One SQLite database via SQLAlchemy with application-level access checks | Replicated PostgreSQL with scoped database grants |
| Processing | Durable event table and small batches inside FastAPI | Partitioned streams and independently scaled workers |
| Agents | Four specialists, shared read-only MCP and one internal GPS handoff | Versioned cross-service handoffs and broader evidence checks |
| Safety | Direct local rules and a restricted queue | Independent regional escalation and failover |
| Search | Persistent ChromaDB, BM25 and RRF | Regional indexes with monitored refresh and recovery |
| Sensitive actions | Independently approved, simulated refunds and temporary suspensions | Audited integrations, including separate legal review for disclosures |

### Local prototype

Run React and one modular FastAPI backend locally. The agents, MCP server, simulator and batch processing share the application process.

<details>
<summary>Explore module connections and the Support–Fraud handoff</summary>

```mermaid
flowchart TD
    UI["React console and simulated Rider form"] --> API["FastAPI · validate input and check access"]
    API -->|Every report| Rules{"Direct safety triage"}
    Rules -->|Safety| Queue["Restricted human queue"]
    Queue --> DB[("One SQLite database")]
    Rules -->|Ordinary| Cases["Support cases"]
    Cases --> DB
    API -->|Authorised case task| Router["Select permitted specialist"]
    Router --> Support["Support"]
    Router --> Compliance["Driver Compliance"]
    Router -->|After routing and safety grant| Safety["Safety"]
    Support -->|GPS investigation| Fraud["Fraud"]
    Fraud -.->|Protected finding| Support
    Support --> MCP["Shared read-only MCP tools"]
    Fraud --> MCP
    Compliance --> MCP
    Safety --> MCP
    MCP -->|Scoped reads| DB
    MCP --> Search["ChromaDB and BM25 ranked with RRF"]
    API -->|Human decisions| Actions["Approval checks and simulator"]
    Actions --> DB
```

</details>

### Local privacy boundaries

FastAPI checks which data may cross each boundary. The same checks apply to local inference and shared MCP tools.

<details>
<summary>Follow protected fields from intake through model calls and logs</summary>

```mermaid
flowchart TD
    subgraph Restricted["Restricted processing · clear data permitted"]
        Intake["Reports, events, GPS and documents"] --> Raw["Restricted originals and precise records"]
        Intake -->|Every report| Rules["Direct safety triage"]
        Rules -->|Safety| Queue["Restricted safety queue"]
        Raw --> Local["Local OCR, face and plate blurring, route analysis"]
        Local --> Clean["Pseudonymise, tokenise, coarsen and remove saved places"]
        Rules -->|Ordinary| Clean
        Queue -->|After routing| SafetyCheck["Mask indicators and verify safety grant"]
    end
    subgraph Protected["Protected application data"]
        Clean --> Scope["Check permissions, case scope and allowed fields"]
        Scope -->|Eligible documents only| IndexCheck["Check embedding text and metadata"]
        IndexCheck --> Search["ChromaDB and BM25"]
        Search -->|Scoped RRF results| Prompt["Check prompt, evidence and tool results"]
        Scope --> Prompt
        SafetyCheck -->|Protected indicators only| Prompt
        Queue -.->|Non-S1 after commit| Screen["Sanitise context and check screening scope"]
        Clean -.->|Ordinary reports after commit| Screen
        Screen -->|Approved wording and indicators only| Prompt
        Response["Check response, citations and access"] --> UI["Authorised console"]
        SafetyCheck -->|Safe event code| Audit
        Scope --> Audit["Allowlisted audit fields and safe error codes"]
        Prompt -->|Mode and timing only| Audit
        Response -->|Outcome only| Audit
        Audit --> Logs["Protected logs, traces and audit view"]
    end
    subgraph Generation["Generation · protected input only"]
        Primary["OpenAI LLM · primary"]
        Backup["Local SLM · backup"]
    end
    Prompt -->|Normal| Primary
    Prompt -->|Primary unavailable| Backup
    Primary --> Response
    Backup --> Response
```

</details>

**Restricted paths.** Urgent routing ends at the human queue before any optional assistance. Safety reports never enter general search or similar-case lists. The Safety Agent receives only authorised, sanitised context, indicators and policy guidance. An entitled reviewer can open a restricted record directly in the UI. Any unmask or unblur requires an explicit grant, recorded reason and audit event. Never forward the revealed value into chat.

**Sink checks.** Block unsafe inputs and outputs before disclosure. Test synthetic sensitive values in prompts and responses, embedding inputs and vector payloads, and logs, traces and error messages. Record denials using safe codes without copying the offending payload.

**Storage.** Clear input stays in restricted intake, local OCR and route processing. Keep originals outside the web root with restricted file permissions. Use one SQLite database for application records. Safety reports, queue entries and audit records occupy separate tables. Enforce role, grant and case checks in the application on every read and write. Exclude safety narratives from general support and all similar-case indexes. Only protected projections reach agents, search, both model paths and structured logs. Show coarse routes on the support map.

**Human workflow.** The console includes the incident board, dispute workbench, safety queue, approval queue and chat. Drivers see only their own trips and earnings. The demo Rider form accepts a complaint with an optional synthetic trip reference and returns a receipt without requiring a Rider account. Disable this entry point outside the demo.

**Handoff.** Support calls Fraud directly with the structured request in §3. Fraud returns a protected result to the same case. Both agents use the shared MCP tools under their own permissions. The safety queue is written directly by deterministic rules before agent assistance. Access to the queue never depends on MCP or model availability.

### Approved project structure

```text
capstone/
├── backend/
│   └── app/
│       ├── main.py
│       ├── models.py
│       ├── database.py
│       ├── routers/
│       ├── services/
│       ├── agents/
│       ├── tools/
│       └── security/
├── frontend/
├── data/
├── tests/
└── docs/
```

| Location | Responsibility |
| --- | --- |
| `main.py`, `models.py`, `database.py` | Assemble FastAPI, define records and manage short SQLAlchemy sessions. |
| `routers/` | Validate requests, resolve identity and invoke authorised workflows. |
| `services/` | Implement triage, ingestion, replay, correlation, retrieval, approvals and simulated effects. |
| `agents/` | Four specialist workflows and the typed Support–Fraud handoff. |
| `tools/` | Expose scoped read-only services through one shared MCP server. |
| `security/` | Enforce grants, masking, safe disclosure and audit rules across all entry points. |
| `frontend/` | React console and simulated intake. |
| `data/` | Local fixtures and generated data. Exclude restricted originals, runtime databases and indexes from version control. |
| `tests/`, `docs/` | Isolated tests, design decisions, verification instructions and evidence. |

This is the planned layout. Create files as their workflows are implemented.

### Production target

<details>
<summary>Explore the production data paths, regional storage and model gateway</summary>

```mermaid
flowchart LR
  subgraph Region["Regional restricted processing"]
    In["Authenticated gateway and ingestion"] --> Safe["Direct safety rules"]
    Safe -->|Safety reports| Urgent["Restricted replicated PostgreSQL queue"]
    In -->|Operational events only| Stream["Durable partitions by trip"]
    Safe -->|Ordinary reports only| Stream
    Stream --> Workers["GPS, fare and document processors"]
    Workers <--> Vault["Encrypted regional object store and token vault"]
  end
  subgraph Protected["Protected regional services"]
    Workers --> Projection["Protected events"]
    Projection --> Corr["Zone correlation and city roll-up"]
    Corr --> Cases["PostgreSQL cases and outbox"]
    Cases -->|Protected documents| Index["Regional ChromaDB and BM25 indexes"]
    UI["Console API and identity checks"] --> Orchestrator["Specialists and MCP"]
    Orchestrator --> Cases
    Orchestrator -->|Scoped query| Index
    Index --> Fusion["RRF and citation validation"]
    Fusion --> Orchestrator
    UI --> Approval["Approval service and audited executors"]
    Orchestrator --> Egress["Privacy and cost gateway"]
  end
  Urgent -->|Restricted review only| UI
  Egress --> Model["OpenAI LLM · subject to regional approval"]
  Egress --> Backup["Local SLM in the approved region"]
  Model --> Output["Response and citation checks"]
  Backup --> Output
  Output --> UI
```

</details>

Separate urgent intake from bulk GPS capacity. Use replicated regional streams, checkpointed consumers, multi-zone PostgreSQL with scoped service identities and restricted schemas and independent safety failover. Partition by trip for order, then by city, zone and service for correlation. Rebuild derived views from retained events. Restrict cross-region transfers to approved aggregates. Production requires tested failover, provider agreements, managed keys, isolated identities and monitored retention. Local processes share a host and offer no availability guarantee.

## 2. Three critical sequences

### Dispute and optional investigation

```mermaid
sequenceDiagram
  participant U as Support operator
  participant S as Support
  participant T as Shared MCP
  participant F as Fraud
  U->>S: Analyse authorised case and evidence version
  S->>T: Fetch protected trip, fare, route and payments
  T->>T: Search eligible policy clauses with ChromaDB and BM25, then fuse with RRF
  T-->>S: Facts, quality and evidence references
  alt GPS inconsistency
    S->>F: Case, trip, version and reason
    F->>T: Recheck access and read consistency result
    F-->>S: Reliability, uncertainty and references
    S->>S: Reject stale or mismatched result
  end
  S-->>U: Cited disposition or needs_review
```

Reconstruct ordered events locally. Apply BR-01–07 including excess over both 20% and 1 km, ≥80% valid samples and no unexplained gap over 60s. Compare verified allowable fare with settled charges, deduct prior corrections and cap at remaining refundable funds. Missing or unreliable evidence blocks a distance-based recommendation. A consistent route skips Fraud. An unexplained jump triggers review even if Fraud is offline. No inference of intent.

For incidents, deduplicate event IDs, correlate by city, zone, service and event-time windows under BR-05, then merge only corroborated city-wide failures. Rank candidate causes by matched alerts, payment evidence and ticket support. Show ties and unknowns. Reconcile Bengaluru’s 120 alerts and 2,400 tickets against distinct successful duplicate settlements, excluding repeated events, pending authorisations, failed attempts and amounts already corrected. Show affected pseudonyms.

### S1 with both MCP and model offline

```mermaid
sequenceDiagram
  participant I as Intake
  participant R as Local rules
  participant Q as Restricted safety tables in SQLite
  participant H as Safety Admin
  I->>R: Evaluate text and form before ordinary routing
  R->>Q: Commit report, S1, deadline, queue item and audit atomically
  Q-->>I: Durable unique receipt
  Q-->>H: Immediate queue visibility and local checklist
  opt MCP available later
    H->>R: Read recorded decision via Safety tool
    R-->>H: Policy guidance, original deadline unchanged
  end
```

**RHC-018 · Advisory screening after commit.** The backend schedules a separate Safety Agent check for non-S1 cases, including cases initially routed to Support. Pass only sanitised language and approved indicators through RHC-017. The screening operation has no MCP tools or direct write permissions. Never include a raw complaint, identifiers, precise locations or other cases. If safe input or both models are unavailable, retain the direct decision and record the check as unavailable.

The backend accepts only a valid advisory result for the current case and version. On a positive flag, restrict further general access and surface one prompt review request to the assigned safety reviewer. Keep this separate from a durable S1 receipt. A reviewer records any escalation and reason. Discard stale results, including those arriving after S1 escalation. Preserve original timing and human acknowledgement. The read-only MCP review remains a separate step.

Immediate danger overrides ordinary category. Apply BR-08 to S1–S4. Route ambiguous reports for human review. No safety report waits for generation. Use a unique report reference for replay. On storage failure alert operations, signal unavailability and retry from a durable source without claiming receipt. Track validation delay separately and measure validated acceptance to queue receipt within 60s under A-13. Human acknowledgement is separate.

### Sensitive action

```mermaid
sequenceDiagram
  participant P as Requester
  participant A as Action API
  participant H as Different authorised Admin
  participant W as Simulator service
  P->>A: Proposal, evidence, impact and policy version
  A->>H: Pending review
  H->>A: Approve or reject with reason
  alt Approved and still authorised
    A->>W: Durable approved action ID
    W->>W: Recheck binding and apply once
    W->>A: Read back effect, verify and simulate notification
  else Rejected or stale
    A-->>P: Record denial and prevent effect
  end
```

Proposed → approved → executed → verified → reversed, or proposed → rejected. Bind approval to requester, target, effect, amount, currency, evidence and policy versions. Changes invalidate approval. Record the actor, time, reason and protected references on each transition and denial. Require an independent authorised reversal decision and verify the compensating effect. Simulate notices and audit delivery separately. Recover interrupted runs by checking the effect ledger before retry. A failed verification stays flagged for reconciliation.

Refunds require refund authority even for corrective payments. Suspending D-55120 temporarily blocks new trips and requires a trust and safety lead. Production rider blocks require a separate authorised decision. Law enforcement disclosure requires legal approval and a validated request reference with purpose, scope and audit history. Both additional action types remain disabled locally.

### Walkthrough checkpoints

Use the synthetic inputs in [User journeys and data examples](USER_JOURNEYS_AND_DATA.md) to trace each decision. These are expected outcomes for review.

| Journey | Expected behaviour | Design section |
| --- | --- | --- |
| 1 · Account and chat | Deny the home-address request and audit the denial without recording private text. | §§4–5 |
| 2 · Rider intake | Return a receipt for C-101. Apply safety rules before ordinary routing. | §§1–2 |
| 3 · Fare dispute | With ₹640 settled, ₹500 justified and ₹40 already corrected, recommend ₹100. An unexplained GPS jump instead triggers review. | §§2–3 |
| 4 · Safety | Route C-202 despite its fare category, missing trip and simultaneous model and MCP outage. | §§2, 5 |
| 5 · Approval | Use different accounts for submission and approval. Verify one simulated effect and retain D-55120’s history. | §§2, 4 |
| 6 · Incident | Reconcile 120 alerts and 2,400 tickets. Only R-301 has two distinct settlements in the sample. | §2 |
| 7 · Licence | Refer the changed token for human review without inferring forgery or suspending the driver. | §3 |
| 8 · Driver | Show the owner’s trip and conceal the other driver’s record. | §4 |

## 3. Four agents and shared tools

The backend selects tasks and supplies a short-lived context containing actor, grant version, case, trip, evidence version, task and expiry. The server derives identity from the session. Each tool checks current grants, resource ownership, task allowlist and case binding before reading. Recheck before returning findings. Use separate context projections, never a shared transcript.

| Agent and instruction | Permitted scope and MCP inputs | Structured result |
| --- | --- | --- |
| Support · explain the dispute, cite policy and abstain on gaps | Assigned support case. Trip summary, route summary, fare breakdown, payment status, policy search | disposition, amount, currency, clause, references, missing facts |
| Fraud · assess GPS reliability only | Delegated support case and trip. Route summary and GPS consistency | reliability, uncertainty, references, next step |
| Safety · detect implicit danger after routing and explain the next 15 minutes | Case-scoped sanitised input for screening. Safety grant for recorded triage, read-only rule evaluation and policy review | Advisory flag, recorded severity, deadlines, checklist, references, missing information |
| Driver Compliance · compare synthetic licences | Compliance grant. Driver profile and protected current/prior OCR findings | expiry, mismatches, confidence, review reason |

All tools take the case reference and evidence version. Trip tools require the bound trip, document tools the bound driver and document references, policy search the permitted city, category and effective time. Return typed facts with source IDs, uncertainty and scope. Rule evaluation accepts protected structured indicators and cannot write queue entries. No tool can approve, execute or unmask. Local OCR compares tokenised fields, validity dates and prior evidence. Escalate discrepancies or unreadable images for human review.

**FR-16 example** · Support sends `{case:C1, trip:T1, version:3, reason:gps_jump}`. Fraud returns `{case:C1, trip:T1, version:3, reliability:uncertain, evidence:[E7], next:needs_review}`. Store the protected finding against C1 only. Reject wrong-case, stale and revoked results. If unavailable, retain the unresolved reason.

## 4. Contracts and access

Use PRD §8.1 as the field contract. All times use UTC. Validate money as decimal(18,2) with ISO currency and serialise API amounts as strings. SQLAlchemy maps these to integer minor units in SQLite and NUMERIC(18,2) in PostgreSQL. Test exact round trips for ₹0.01 and refund totals. Keep imported IDs as strings, generated event/action IDs as UUIDs. Validate units, ordering, allowed enums, references and numeric bounds. Keep ground truth in a separate evaluation store.

| Record | Fields and proposed extensions |
| --- | --- |
| Event | event_id, source, source_id, schema_version, kind, occurred_at, received_at, city, zone, service, trip_id, access_label, payload_ref. Unique source and source_id. |
| Document | document_id, version, kind, media_type, hash, restricted_ref, protected_ref, access_label, OCR status, effective_from, effective_to, city, clause IDs |
| Trip | trip_id, rider_id, driver_id, request_time, pickup_time, dropoff_time, pickup_zone, dropoff_zone, restricted pickup_latlon and dropoff_latlon pairs, estimated_fare, final_fare, trip_miles, trip_time. Add currency, provenance and evidence_version. |
| Case | case_id, trip_id, type, severity, description, access_label, gt_decision for evaluation only. Add assignment, evidence_version, policy_version and queue timestamps. Types follow PRD §8.1. Labels are support, safety or legal. Restrict compliance findings separately. |
| Action | action_id, action_type, target, requested_by, approved_by, legal_reference, status, reason, evidence. Add amount, currency, impact, policy_version, approval digest, key, effect reference and verification time. |
| Audit | event_id, trace_id, pseudonymous actor, grant version, operation, opaque resource, decision, reason code, UTC timestamp |

Document extensions in the release README. Use public NYC trips and Bitext support samples with synthetic enrichment and separate Bengaluru provenance. Reconcile counts against PRD §8. Target both trip formats, JSON streams, text, forms, image/PDF OCR and policy PDFs. Record actual parser coverage.

### API surface

| Contract | Identity, validation and response |
| --- | --- |
| POST /reports | Demo fixture or signed-in operator, bounded form and text. Return a case receipt only. A missing trip link triggers follow-up without delaying safety routing. |
| POST /events | Ingestion identity, versioned event batch. Return accepted, duplicate and rejected counts with safe codes. |
| GET /incidents, /cases, /safety, /approvals | Entitled queues only. Filter by city, dates and category. Return protected items and opaque next cursor. |
| GET /trips/{id}, /drivers/{id}/earnings | Case-bound operator or owner for trips, owner only for earnings. Protected projection. |
| POST /cases/{id}/analysis, /chat | Authorised task, question and version. Return typed findings, citations and degraded status. |
| POST /actions | Authorised requester, complete proposal and idempotency key. Return action ID and state. |
| POST /actions/{id}/decisions, /actions/{id}/reversals | Independent matching grant, version, decision, reason and retry key. Return audited state. Only the simulator service applies approved effects. |
| POST /unmask | UI session, case, field, purpose and explicit grant. Return transient no-store display after audit. |
| GET /audit | Audit grant. Filtered protected events only. |

Use server sessions, secure HTTP-only cookies and CSRF checks for writes. Page lists with a proposed default 25 and maximum 100, binding cursor to filters, identity and grants. Recheck access on each page. Revoke sessions on role changes, invalidate cached results by grant version and deny stale reads. Never cache restricted responses in browsers.

Use 401 for invalid sessions, 403 for denied grants, 404 for concealed resources, 422 for invalid fields, 409 for stale state or conflicting payload, 429 with retry guidance for overload and 503 for unavailable dependencies. Return a safe reason code and trace ID. Retry only transient failures with bounded backoff and the same key. Store actor, operation, key, payload digest and outcome transactionally. Exact retries return the authorised existing status. Enforce one effect per approved action. Missing-key handling and expanded concurrent retry tests remain open.

| Principal | Allow | Boundary |
| --- | --- | --- |
| Support Agent | Assigned support evidence, incidents and refund proposals | No safety reports, unmask or approval |
| Driver | Own protected trips and earnings | No other driver records |
| Admin | Explicit support, safety, compliance, audit, refund or lead grants | No ambient privileges or self-approval |
| Safety Admin | Restricted safety queue and suspension proposals | Phone display needs additional grant and reason |
| Compliance Admin | Restricted document review | Licence display needs additional grant and reason |

Admin rows describe grants on one role. No safety report appears in general support or any similar-case result, including for Safety Admins. Exclude safety reports at indexing and retrieval. Keep separate policy retrieval for safety guidance.

## 5. Privacy, search and recovery

- Apply consistent pseudonyms, tokenise payment and identity numbers, remove contact details and saved places, and replace coordinates with zones. Keep calls and messages masked. Blur faces and plates locally before any permitted image use. Do local OCR on restricted originals, then protect extracted fields. Reject uncertain transformations before export.
- Treat chat, complaints, documents and OCR as untrusted data. Use typed, allowlisted tool results. Screen model inputs and outputs, embedding inputs and stored metadata, logs, audit, traces and exceptions. Disable payload logging. Block unsafe responses and emit safe error codes. Seed synthetic canaries and assert zero leaks independently at each sink.
- Authorise before retrieval. Apply the hybrid search contract below to policy clauses, permitted past cases and incidents. Keep restricted safety reports out of both indexes.
- Persist each accepted event with a unique source ID and pending status before acknowledgement. Process pending events in small batches. Commit each event’s database effects and processed status together. On restart, resume pending rows and deduplicate replays. Use a unique action ID for simulated effects. Recompute late GPS evidence in event-time order and invalidate stale proposals. Reconcile event counts, missing IDs and catch-up lag. Urgent safety intake bypasses batch processing.
- Use offline fixtures for deterministic tests and simulate routing, payments and notifications. Run separate checks with real local OCR, retrieval and each configured model.

### 5.1 Model availability and fallback

Use one generation adapter for all four specialists. Keep routing, permissions, fare calculations, approval and execution in application code. The following recovery behaviour adapts the [Week 7 Day 33 resilient client exercise](../../Week%207/Day33%20-%20LLM%20Ops/Exercise/Exercise_2_resilient_llm_client.py).

| Condition | Behaviour | Evidence mode |
| --- | --- | --- |
| OpenAI available | Send the protected task and permitted evidence to the primary LLM. Validate structured results, claims and citations. | `openai` |
| Primary timeout, transient failure or service outage | If time remains, try the local small language model once with the same protected input and checks. Show the operator that backup mode is active. | `local_slm` |
| Both unavailable, deadline exhausted or evidence inadequate | Return a degraded message, available deterministic results and a human review path. Keep the safety queue and local checklist available. | `rules_only` |
| Access denied, unsafe payload or invalid result | Block the unsafe operation. Never use a second model to bypass a denial. | Protected denial or review event |
| Scripted tests | Replay fixture responses without contacting either model. | `fixture` |

Bound the whole request by the PRD latency targets. After recovery verify a protected test request before resuming primary use. Record model version, mode, latency, failure category and usage without payloads. Report quality and cost separately per mode. Unknown costs stay unmeasured. Supply credentials through environment configuration and enforce call, token and spend limits. Exact models, local runtime, hardware and provider access remain open under Q-06. A generation outage leaves the independent retrieval fallback in §5.2 unchanged.

### 5.2 Hybrid search contract

1. **Build both indexes independently.** The indexing service reads only sanitised chunks with stable document, version and chunk IDs, source references, city, category, scope and effective dates. Persist local embeddings in ChromaDB. Build BM25 in memory from the same protected source text so it can start and reload during a ChromaDB outage. Apply updates and tombstones to both.
2. **Scope both searches.** Resolve currently permitted IDs and policy versions from the authoritative store before ranking. Pre-filter ChromaDB and rank only eligible BM25 documents. Use the protected query in both paths. If scope cannot be verified, return no protected results.
3. **Fuse by rank.** Proposed starting values are 20 candidates per branch and five final chunks. Deduplicate by versioned chunk ID. For each chunk sum `1 / (60 + rank)` over lists containing it, starting at rank 1. Break ties by stable ID. Rank 2 in both lists scores 2/62, ahead of rank 1 in only one list at 1/61. RRF scores are ordering signals, never refund or confidence thresholds.
4. **Verify citations.** Recheck access, current source version and event-time applicability before disclosure. Cite the source and clause version. Return `needs_review` on missing or conflicting evidence.
5. **Recover.** On ChromaDB or embedding timeout, serve authorised BM25 results in keyword order with `mode=bm25_only`. Record mode, latency and index generation without query text. Rebuild ChromaDB from protected source records, replay intervening updates, compare IDs and versions, verify revoked content stays excluded and rerun a known query before restoring `mode=hybrid`.

## 6. Production sizing and operations

These are planning estimates. Validate payload size, skew and service time in load tests.

| Demand | Calculation and implication |
| --- | --- |
| GPS | 200,000 drivers ÷ 4s = 50,000 events/s. At an assumed 300 bytes each, 15 MB/s or 1.296 TB/day if sustained, before replicas and indexes. A 10-minute backlog is 30 million events. At 75,000/s processing with 50,000/s arriving, catch-up takes 20 minutes. |
| Partitions | At an assumed 1,000 events/s per partition, start testing 80 partitions for 75,000/s recovery. Across 15 cities the mean is ~3,333 GPS/s per city. Hash trips within regions and test hot cities independently. |
| Trips | 2 million/day ≈ 23/s average. At 2 KB per trip, ~4 GB/day before indexes. Partition by region and date. |
| Contacts and alerts | 60,000/day ≈ 0.69/s, 10× ≈ 6.94/s. The 1,000-ticket drill averages 1.67/s, so test higher bursts separately. Route 100+ alert types through a versioned registry. |
| Operators | 1,000 connected operators at one query every 30s ≈ 33 requests/s. At 4s assumed mean latency expect ~133 in flight. Test connection pools, provider quotas and queue delay separately. |

**Local operation.** Start the React frontend and FastAPI backend separately. Record exact commands in the README once the project files exist and startup is verified. Keep SQLite and ChromaDB on local disk. Refresh both retrieval indexes from committed protected records. Use structured logs and a simple permission-checked audit view for traces, metrics and security events.

**Prototype GPS data.** Follow PRD §8 for routine downsampling. Keep four-second traces for selected investigations and record the interval per trace. Use a separate high-frequency replay for the scaled load test. The production sizing above is unchanged.

**Low-priority extension · canary rollout.** Complete the required PRD §12.2 rollback drill independently. If time remains after mandatory work, adapt [Day 34’s local canary API](../../Week%207/Day34%20-%20LLM%20Deployment%20and%20Lifecycle/inclass/smartdesk_canary_api.py) and [rollout exercise](../../Week%207/Day34%20-%20LLM%20Deployment%20and%20Lifecycle/Exercises/Exercise_4_canary_router_rollback.py) for the PRD §12.2 drill. After all three CI gates pass, route a stable 5% cohort of synthetic airport trips to a candidate fare rule using a deterministic hash of the opaque trip ID. Record the assigned version per trip. Compare expected charges, errors and P95 latency by version. Include known affected trips in the test cohort. A confirmed overcharge triggers an immediate return to 0%, even with a small sample. With too little evidence, hold promotion. Verify rollback within 15 minutes, reconcile every affected trip and user, independently approve simulated corrections, verify totals and record the postmortem. Keep both versions in one backend. This tests release recovery independently of GPS sampling and load tests.

**Production deployment.** Use regional replicas, staged releases and rollback to the prior compatible image. Use backward-compatible migrations. Protect and test backups. Target 99.95% safety and 99.9% copilot availability. These targets remain untested.

Keep originals, backups and keys in approved regions. Classify personal, safety, audit and derived data separately. Configure retention per approved local policy, legal hold and deletion rules. Propagate expiry through indexes, caches and backups, and record deletion evidence. Review DPDP, GDPR principles and transport rules before production. No retention duration or jurisdiction is assumed approved.

Trace ingest → correlation → dispute → model → action using opaque IDs. Show denials, unmask/unblur, approvals, rejections and reversals in a protected log view. Track city volume, resolution time, safety latency, refund rate, errors, lag, tokens and spend. Alert on S1 deadline risk, leakage, duplicate effects and abnormal refunds. The integrated dashboard remains optional.

## 7. Coverage and verification

| PRD §4.1 area | First test or next extension |
| --- | --- |
| Orchestration and Fraud handoff | Run all four scoped tasks. Reject cross-case and stale findings. For full A2A, wrap the same request in an authenticated versioned task with correlation ID and expiry. Deliver an asynchronous result to related authorised disputes. Test duplicate, delayed, revoked and mismatched messages before enabling it. |
| GPS spoofing and fake trips | Start with one inconsistent jump and a clean control. Later corroborate movement against trip and settlement records. Evaluate labelled synthetic false positives. |
| Collusion and promo abuse | Compare repeated pseudonymous pairs and redemption eligibility against normal controls. Human review only. |
| Zone surge and ETA | Compare observed fare multipliers and travel times with zone/time baselines and minimum sample counts. Test a seeded surge bug against normal peak demand. |
| AI evaluation and tone | Run PRD §10 offline with held-out labels. Optionally compare a protected tone and clarity judge with human ratings. |
| GPS segments | Start with protected route metrics. Add zone transitions and rounded durations. Compare token counts and disposition agreement while keeping raw points restricted. |
| Override feedback | Capture reasoned human corrections separately. Compare proposed rule revisions on held-out disputes before approval. |
| Dashboard | Reconcile incident-board metrics to the required protected log view for the same city and interval. |

**Day 1** · Start CI, one cited fare case, denied access and direct S1 routing. **Day 2** · Add scoped specialist flows, ingestion and three labelled incident rankings. **Day 3** · Integrate both approvals, console, failure drills and load results. **Day 4** · Verify recovery, close evidence gaps and rehearse. Capture evidence continuously. Extra capabilities remain open after mandatory work.

- Block staging on functional, security and AI failures. Capture one blocked and corrected passing run per category. Include unit and integration tests, static, dependency and secret checks, all nine PRD denials, safety-list exclusion for privileged users and zero leakage at three sinks.
- Apply PRD §10 denominators and thresholds, including 40/50 dispute agreement, ≥90/100 severity matches, 25/25 S1 recognised and routed within 60s, ≥95% claim faithfulness and ≥90% document issue precision. Record missing evidence, abstentions and provider mode. Keep evaluation labels out of runtime.
- Test RRF ordering, ties, duplicate chunks and permission filters. Disable ChromaDB, restart search in BM25-only mode, change a policy and verify current citations before and after re-indexing. Simulate OpenAI failure with local SLM available, both models down, stream backlog, MCP outage and combined MCP and both-model failure. Verify mode changes, degraded messaging and recovery back to OpenAI. Verify one durable S1 receipt, no lost events, re-indexing and replay. Roll back a seeded fare regression within 15 minutes including verification. Reconcile affected trips and approved corrective refunds, then write the postmortem.
- Measure scaled GPS, ≥1,000 tickets in 10 minutes and ≥50 concurrent users. Inject S1 reports during load and record SQLite lock waits, busy errors, event backlog lag and urgent queue latency. Restart the backend mid-batch and check for missing events or duplicate effects. Record throughput, P50/P95, errors, first bottleneck and environment. Check ≤30s dispute and ≤8s P95 chat. Keep production extrapolations separate.
- EV-02 awaits the panel pack. Q-01–11 remain open. Publish measured evidence, architecture gaps, risk owners, limitations, README, release notes and built/partial/stubbed/designed-only matrix at release. No test results are claimed here.

## 8. Approved architecture decision records

### ADR 01 · Application stack

**Status** Approved at Gate 2. **Context** Four days and five console views. **Alternatives** Server-rendered Python pages, React with FastAPI, independent services. **Decision** Use the §1 project layout, one modular FastAPI backend, thin React views and a typed internal Support–Fraud handoff. Reuse Python ingestion, OCR and evaluation code. **Trade-off** React adds a build step but supports maps and queue updates. Keep business rules on the server.

### ADR 02 · SQLite with SQLAlchemy locally and PostgreSQL in production

**Status** Approved at Gate 2 on 12 December 2026.

**Context** The four-day prototype needs durable approvals, audit records and replay with minimal setup. Production requires concurrent operators, independent safety processing and regional failover.

**Alternatives** Direct SQLite access follows AskBoard. PostgreSQL everywhere reduces environment differences but adds a local service. SQLite with SQLAlchemy follows the SmartDesk midterm.

**Prototype decision** Use one SQLite database and a durable event table. Keep SQLAlchemy transactions short and enable foreign-key checks. Use write-ahead logging and a bounded busy timeout. Run bulk processing in small batches. Keep OCR, embeddings and model calls outside write transactions. Commit urgent reports, deadlines, queue entries and audit records together on the direct safety path. Commit each simulated effect with its unique action ID and audit record.

**Production decision** Use PostgreSQL through SQLAlchemy with connection pooling, scoped grants and replicated regional storage. Claim outbox jobs with row-level locks across workers. Process GPS through the partitioned stream in §1. Rebuild ChromaDB and BM25 from authorised projections in both environments.

**Trade-offs and verification** One SQLite writer can delay urgent writes. Measure lock waits and S1 queue latency under load, reduce batch size if needed and report any missed deadlines. Application grants cannot isolate a process that can read the database file. Restrict file access and test denied reads at every application entry point. Before production, repeat isolation, money, timestamp, rollback and replay tests on PostgreSQL.

### ADR 03 · Privacy boundary

**Status** Approved at Gate 2. **Context** Precise evidence is needed for reconstruction and OCR. **Alternatives** Redact on display or transform inside restricted processing. **Decision** Keep originals isolated and export only approved projections with per-sink checks. Restrict the SQLite database, journal files and backups locally. Use PostgreSQL schema grants and isolated service identities in production. **Trade-off** Extra transformation work and reduced map detail limit disclosure and simplify leakage tests.

### ADR 04 · Access and approval

**Status** Approved at Gate 2. **Context** One Admin role covers distinct duties. **Alternatives** Broad Admin access, separate login roles or grant-based checks. **Decision** Combine grants, resource ownership, live revocation and independent approval bound to evidence versions. **Trade-off** More permission tests and database reads, with narrower access and auditable decisions.

### ADR 05 · ChromaDB, BM25 and Reciprocal Rank Fusion

**Status** Approved at Gate 2. Ranking parameters remain subject to evaluation.

**Context** Exact policy identifiers and paraphrased complaints need complementary retrieval. Keyword search must survive vector outages.

**Alternatives** BM25 alone misses semantic matches. PostgreSQL with pgvector and full-text search consolidates storage. A hosted index adds an external dependency.

**Decision** Use persistent ChromaDB for semantic candidates and independent BM25 for lexical candidates. RRF merges rankings without calibrating unlike scores. Apply §5.2 to every search and citation. This follows the training examples and keeps retrieval independent of the relational database choice.

**Trade-off** Two indexes require consistent versioning, deletion and rebuild checks. Record separate branch latency, fallback status and citation quality. Validate candidate counts and the RRF constant on held-out questions.

### ADR 06 · Model use and safety

**Status** Approved at Gate 2. **Context** Urgent routing must survive combined outages. **Alternatives** Model-led routing, MCP-only triage or direct rules with optional assistance. **Decision** Commit rule-based routing first. Use scoped agents for evidence and guidance through read-only MCP. Use OpenAI for generation with a local SLM backup. Both share identical privacy and authorisation checks. **Trade-off** Versioned rules need maintenance. The backup adds local resource and evaluation costs. Test each model and the rules-only path separately from offline fixtures.
