# Ride-hailing copilot · Prototype and production architectures

**Gate 2 · Approved** · 12 December 2026 · Four-day prototype

[Assignment](../AI-Powered_Ride-Hailing_Trust_Safety_and_Support_Copilot.pdf) · [Discovery](DISCOVERY.md) · [Approved PRD v0.7](PRD.md) · [User journeys and data examples](USER_JOURNEYS_AND_DATA.md) · [ADRs](ADR.md) · [Decision log](CLIENTS.md)

**Visual guide** · [Local system](#local-prototype) · [Privacy](#local-privacy-boundaries) · [Production](#production-target) · [Three workflows](#2-three-critical-sequences) · [LangGraph agents](#langgraph-agent-workflows) · [Search and fallback](#52-hybrid-search-contract)

![RideDesk architecture. React connects to FastAPI and SQLite. Safety rules route urgent reports directly. Four agents use read-only MCP tools, protected search and model fallback. Separate human approval gates simulated actions. The production target isolates regional safety queues.](images/architecture-overview.svg)

[Open the full-size architecture diagram](images/architecture-overview.svg) · [See actions and tools by role](USER_JOURNEYS_AND_DATA.md#use-case-guide)

- **Prototype.** One FastAPI app and React console, four specialists, one read-only MCP server and SQLite through SQLAlchemy. Policy and incident analysis combine local vector retrieval and BM25 with RRF. Optional Pinecone indexes serve bundled synthetic policy PDFs and eligible incident-window tickets, with SQLite exact cosine fallback.
- **Production.** Regional services, PostgreSQL and separate processing capacity for bulk events and urgent safety.
- Follow the [4–7 day delivery plan](PLANS.md). See the [entity relationships](ENTITY_RELATIONSHIPS.md) for the data model and the [evidence index](evidence/index.md) for verified behaviour.

## 1. Prototype and production boundaries

| Area | Four-day prototype | Production target |
| --- | --- | --- |
| Application | FastAPI backend, React console and simulated Rider form | Authenticated platform integrations and regional services |
| Storage | One SQLite database via SQLAlchemy with application-level access checks | Replicated PostgreSQL with scoped database grants |
| Processing | Durable event table and small batches inside FastAPI | Partitioned streams and independently scaled workers |
| Agents | Four specialists, shared read-only MCP and one internal GPS handoff | Versioned cross-service handoffs and broader evidence checks |
| Safety | Direct local rules and a restricted queue | Independent regional escalation and failover |
| Search | Scoped policy citations and incident analysis, with SQLite, optional Pinecone, BM25 and RRF | Regional indexes with historical support-case search, monitored refresh and recovery |
| Sensitive actions | Independently approved, simulated refunds and temporary suspensions | Audited integrations, including separate legal review for disclosures |

### Local prototype

[ADR 01](ADR.md#adr-01--application-stack)

Run React and one modular FastAPI backend locally. The agents, MCP server, simulator and batch processing share the application process.

<details>
<summary>Explore module connections and the Support–Fraud handoff</summary>

```mermaid
flowchart TD
    UI["React console and simulated Rider form"] --> API["FastAPI · validate input and check access"]
    API -->|Every report| Rules{"Direct safety triage"}
    Rules -->|Safety| Queue["Restricted human queue"]
    Queue --> DB[("One SQLite database")]
    Rules -->|Ordinary| Tickets["Support tickets"]
    Tickets --> DB
    API -->|Selected record chat| Support["RideDesk · Support Agent"]
    Support -->|Grouped incident| Incident["Incident Analysis"]
    Incident -->|Scoped aggregate evidence| DB
    Support --> Compliance["Driver Compliance"]
    Support -->|Assigned Safety review| Safety["Safety"]
    Support -->|GPS investigation| Fraud["Fraud"]
    Fraud -.->|Protected finding| Support
    Support --> MCP["Shared read-only MCP tools"]
    Fraud --> MCP
    Compliance --> MCP
    Safety --> MCP
    MCP -->|Scoped reads| DB
    MCP --> Search["SQLite or Pinecone vectors and BM25 ranked with RRF"]
    API -->|Human decisions| Actions["Approval checks and simulator"]
    Actions --> DB
```

</details>

### RideDesk Support Agent

**RideDesk is the conversational identity of the [Support Agent](../backend/app/agents/support.py).** Support owns intent selection, delegation and response coordination in `converse`. Its existing fare and route graph handles ordinary investigations. The [chat panel](../frontend/src/workbench/TicketChat.tsx) sends a record reference, one question and an optional previous topic to [POST /ridedesk/chat](../backend/app/routers/ridedesk.py). The endpoint verifies the session, selected region, record access and permitted tasks. It provides a fresh scope check that Support calls after model routing.

```mermaid
flowchart TD
    Q["Question and selected record"] --> A{"Access and privacy checks"}
    A -->|Denied| Stop["Stop before model or tool calls"]
    A -->|Allowed| S["RideDesk · Support Agent"]
    S --> M["OpenAI or local Qwen selects a permitted task"]
    M -->|Label or provider outage| C{"Support rechecks scope and task"}
    C -->|Denied or changed| Stop2["Deny or refresh"]
    C -->|Ambiguous or another workspace| Ask["Clarify or ask for the correct record"]
    C -->|Ordinary ticket| Tools["Support evidence checks"]
    Tools -->|GPS jump or fare fraud concern| F["Fraud Agent"]
    Tools -->|Payment fraud concern| F
    F -->|Scoped finding| Tools
    C -->|Assigned restricted report| T["Safety Agent"]
    C -->|Assigned licence review| D["Driver Compliance Agent"]
    C -->|Grouped incident| I["Incident Analysis service"]
    Tools --> R["Support returns the authorised reply"]
    T --> R
    D -->|Review summary| R
    I --> R
    R -->|Ownership preview only| P["Human confirmation"]
    P --> W["Recheck grants and owners, transfer and audit"]
```

On assigned Payment tickets, Support can request a `payment_review`. Clear fraud signals use local routing after access and privacy checks. The assigned-ticket payment reader verifies the trip and rider before sharing only event statuses, verification state and a partial-history flag with Fraud. The specialist checks for repeated settlements and corrections. Missing evidence prompts a verification step. No GPS access, payment mutation or fraud verdict is granted by this route.

The [routing contract](../backend/app/services/support_routing.py) defines the vocabulary, options and validated model input. Support uses the scoped fallback when providers are unavailable. A rejected model label prompts clarification. A question about another workspace asks the user to select the appropriate record.

Support, Safety, Driver Compliance and Fraud retain their four LangGraph workflows. Each specialist uses its own MCP permissions. A Safety-only or Compliance-only reviewer can use RideDesk without gaining access to ordinary Support tickets. Restricted replies stay out of the fare graph and routing prompt. The approval workflow and deterministic S1 intake run independently.

The routing model receives up to 64 approved terms in order, the workspace, permitted tasks and a validated prior topic when available. This can preserve portions of the question. The raw transcript, record references, reports, OCR and GPS stay outside the routing prompt. The incident response can use a separate generation call with aggregate facts. Each provider call uses the configured chat limits. The UI distinguishes routing from answer generation. See [verification and limitations](evidence/tasks/RHC-023-support-workbench-and-incident-board/orchestrator.md).

### Local privacy boundaries

[ADR 03](ADR.md#adr-03--privacy-boundary)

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
        Clean --> Scope["Check permissions, ticket scope and allowed fields"]
        Scope -->|Eligible documents only| IndexCheck["Check embedding text and metadata"]
        IndexCheck --> Search["Scoped vectors and BM25"]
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

- **Safety.** Route urgent reports directly to the restricted human queue. Exclude Safety reports from general search and all similar-case lists. Give the Safety Agent only scoped, sanitised indicators and policy context.
- **Protected storage.** Keep originals, precise GPS and OCR inputs in restricted processing. Secure the SQLite files and keep originals outside the web root. Check role, grants and ticket access on each operation.
- **Protected outputs.** Send approved projections to agents, indexes, models and logs. Show coarse routes in Support. A UI reveal needs an explicit grant, recorded reason and audit event.
- **Leakage checks.** Block unsafe inputs and outputs. Test seeded sensitive values in prompts and responses, embeddings and vector payloads, logs, traces and errors. Use safe codes in denial records.
- **Console.** Provide incident, dispute, Safety, approval and chat workflows. Restrict drivers to their own records. Require a Rider session for the simulated report form. Bind any linked trip to the signed-in Rider.

### Approved project structure

The backend locations below are under `backend/app/`. See the [project map](README.md#project-structure) for the main files.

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

#### Backend workflow packages

| Package under `backend/app/` | Files and responsibilities |
| --- | --- |
| `agents/` | `support.py`, `fraud.py`, `safety.py` and `compliance.py` each define a local LangGraph workflow. Each uses its existing permission and evidence boundaries. |
| `routers/tickets/` | `intake_reports.py` for Rider intake, `safety.py` for the restricted queue and `ticket_workbench.py` for ticket views, analysis and chat. |
| `routers/reviews/` | `sensitive_actions.py` for refund and suspension proposals, approvals and simulated effects, `compliance.py` for licence review, and `unmask.py` for controlled reveals. |
| `routers/operations/` | `incidents.py` for event intake, incident reads and payment evidence. `audit.py` for the protected audit feed. |
| `services/tickets/` | `intake.py` to create and route tickets and `triage.py` for deterministic safety screening. |
| `services/evidence/` | Fare calculation, route reconstruction and policy search. |
| `services/operations/` | Event ingestion and replay, incident correlation and payment reconciliation. |
| `services/actions/` | Approval rules and simulated execution. |
| `tools/` | `mcp_server.py` exposes the shared tools. `licence_documents.py` handles protected driver licence documents, and `safety_review.py` provides read-only Safety guidance. |

The shared sign-in router is `routers/auth.py`. Model selection and fallback live in `services/generation.py`. Seed, ticket intake and geography share the sample directory defined in `settings.py`.

### Production target

The prototype uses SQLite for vector search by default and supports Pinecone. The regional diagram leaves the production vector store open.

[ADR 02](ADR.md#adr-02--sqlite-with-sqlalchemy-locally-and-postgresql-in-production)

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
    Corr --> Tickets["PostgreSQL tickets and outbox"]
    Tickets -->|Protected documents| Index["Regional BM25 and vector indexes (ChromaDB is one option)"]
    UI["Console API and identity checks"] --> Orchestrator["Specialists and MCP"]
    Orchestrator --> Tickets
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
  U->>S: Analyse authorised ticket and evidence version
  S->>T: Fetch protected trip, fare, route and payments
  T->>T: Search eligible policy clauses with vector search and BM25, then fuse with RRF
  T-->>S: Facts, quality and evidence references
  alt GPS inconsistency
    S->>F: Ticket, trip, version and reason
    F->>T: Recheck access and read consistency result
    F-->>S: Reliability, uncertainty and references
    S->>S: Reject stale or mismatched result
  end
  S-->>U: Cited disposition or needs_review
```

Reconstruct ordered events locally. See [ADR 07](ADR.md#adr-07--synthetic-fare-policy-and-deterministic-refunds) for the assumptions behind the calculation. Apply BR-01–07 including excess over both 20% and 1 km, ≥80% valid samples and no unexplained gap over 60s. Compare verified allowable fare with settled charges, deduct prior corrections and cap at remaining refundable funds. Missing or unreliable evidence blocks a distance-based recommendation. Routine analysis skips Fraud on a consistent route. An explicit fare-fraud concern in RideDesk can request a GPS check independently. An unexplained jump triggers review even if Fraud is offline. No inference of intent.

The [Support LangGraph workflow](ADR.md#adr-08--four-scoped-langgraph-agents) calls the separate Fraud graph when the protected route summary flags a jump or an assigned fare dispute receives a GPS review request. The latter uses the scoped `gps_review` task and `fare_concern` reason. Support can correct a misrouted Safety suggestion using protected fraud signals. A rejected provider response still prompts clarification. Fraud checks both GPS tools and reports no jump only when the trace passes reliability checks and the count of implausible legs is zero. The result cannot determine intent or authorise a refund. The agents use separate authorised MCP sessions and reuse the route cache within the same request. Support checks the current ticket and evidence version after the handoff and then records its protected review. Safety runs advisory screening and guidance through its own graph after deterministic intake. Driver Compliance runs the licence comparison and a final binding check in its own graph.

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

**RHC-018 · Advisory screening after commit.** The backend schedules a separate Safety Agent check for non-S1 tickets, including tickets initially routed to Support. Pass only sanitised language and approved indicators through RHC-017. The screening operation has no MCP tools or direct write permissions. Never include a raw complaint, identifiers, precise locations or other tickets. If safe input or both models are unavailable, retain the direct decision and record the check as unavailable.

The backend accepts only a valid advisory result for the current ticket and version. On a positive flag, restrict further general access and surface one prompt review request to the assigned safety reviewer. Keep this separate from a durable S1 receipt. A reviewer records any escalation and reason. Discard stale results, including those arriving after S1 escalation. Preserve original timing and human acknowledgement. The read-only MCP review remains a separate step.

Immediate danger overrides ordinary category. Apply BR-08 to S1–S4. Route ambiguous reports for human review. No safety report waits for generation. Use a unique report reference for replay. On storage failure alert operations, signal unavailability and retry from a durable source without claiming receipt. Track validation delay separately and measure validated acceptance to queue receipt within 60s under A-13. Human acknowledgement is separate.

### Sensitive action

[ADR 04](ADR.md#adr-04--access-and-approval)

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

- Run the [synthetic user journeys](USER_JOURNEYS_AND_DATA.md#gate-2-walkthrough) for expected fare, Safety, approval, incident, licence and access outcomes.
- Check the [evidence index](evidence/index.md) before presenting a result as verified.

## 3. Four agents and shared tools

The backend selects tasks and supplies a short-lived context containing actor, grant version, ticket, trip, evidence version, task and expiry. The server derives identity from the session. Each tool checks current grants, resource ownership, task allowlist and ticket binding before reading. Recheck before returning findings. Use separate context projections, never a shared transcript.

| Agent and instruction | Permitted scope and MCP inputs | Structured result |
| --- | --- | --- |
| Support · explain route and fare evidence, cite policy for disputes and abstain on gaps | Assigned Support ticket. Route complaints use route summary. Fare disputes also use trip summary, fare breakdown, payment status and policy search | Route findings or fare recommendation, with evidence references |
| Fraud · assess GPS reliability | Bound Support ticket and trip. The `fraud_review` scope permits route summary and GPS consistency reads | Scoped GPS reliability finding for manual review |
| Safety · detect implicit danger after routing and explain the next 15 minutes | Ticket-scoped sanitised input for screening. Safety grant for recorded triage, read-only rule evaluation and policy review | Advisory flag, recorded severity, deadlines, checklist, references, missing information |
| Driver Compliance · compare synthetic licences | Compliance grant. Driver profile and protected current/prior OCR findings | expiry, mismatches, confidence, review reason |

All tools take the ticket reference and evidence version. Trip tools require the bound trip, document tools the bound driver and document references, policy search the permitted city, category and effective time. Return typed facts with source IDs, uncertainty and scope. Rule evaluation accepts protected structured indicators and cannot write queue entries. No tool can approve, execute or unmask. Local OCR compares tokenised fields, validity dates and prior evidence. Escalate discrepancies or unreadable images for human review.

**FR-16 example** · Support sends `{ticket:C1, trip:T1, version:3, reason:gps_jump}`. Fraud returns `{ticket:C1, trip:T1, version:3, reliability:uncertain, evidence:[E7], next:needs_review}`. Store the protected finding against C1 only. Reject wrong-ticket, stale and revoked results. If unavailable, retain the unresolved reason.

### LangGraph agent workflows

Each agent box represents a separate local LangGraph workflow.

```mermaid
flowchart TB
    subgraph agents["LangGraph agents"]
        direction LR
        support["Support<br/>Investigate fare disputes"]
        fraud["Fraud<br/>Assess GPS reliability"]
        safety["Safety<br/>Advisory screening and reviewer guidance"]
        compliance["Driver Compliance<br/>Compare licence evidence"]
        support -->|GPS jump or fare fraud concern| fraud
    end

    subgraph backend["Backend paths"]
        direction LR
        triage["Deterministic S1 routing"] --> queue["Restricted human queue"]
        approval["Independent human approval"] --> simulator["Simulated refund or suspension"]
    end
```

- Tool reads use the shared read-only MCP server and the permissions in the table above. The Support and Fraud sessions each check the ticket binding and evidence version.
- The S1 receipt is committed during intake. An authorised reviewer can ask the Safety graph for guidance after the report is queued.
- The graphs run locally without checkpoints or automatic LangSmith tracing. Optional nested workflow and node summaries use a separate background exporter capped at 64 pending or active runs. RideDesk records its protected tool and workflow events in Audit. The human approval service governs simulated refunds and suspensions.

[Support](../backend/app/agents/support.py) · [Fraud](../backend/app/agents/fraud.py) · [Safety](../backend/app/agents/safety.py) · [Driver Compliance](../backend/app/agents/compliance.py) · [RHC-027 replay evidence](evidence/tasks/RHC-027-assignment-scenario-replay/README.md#four-langgraph-agent-replay)

### Rider evidence links and Fraud review

Authenticated Rider intake publishes a trip association in the same transaction as the ticket when a Support fare or route report references a verified, owned trip. MCP checks the current assignment, access label, Rider and trip association at read time. Route complaint analysis reads GPS evidence and returns distance, coverage and a coarse map when available. The refund proposal only accepts fare dispute tickets.

Support and Fraud use separate MCP sessions for the same authorised ticket and evidence version. GPS jumps trigger a scoped consistency check and stay in manual review. Route complaints read route evidence. Fare disputes additionally require a reconciled settlement and the policy effective at pickup. Approval and simulated execution recheck the current evidence before any refund.

## 4. Contracts and access

Use PRD §8.1 as the field contract. All times use UTC. Validate money as decimal(18,2) with ISO currency and serialise API amounts as strings. SQLAlchemy maps these to integer minor units in SQLite and NUMERIC(18,2) in PostgreSQL. Test exact round trips for ₹0.01 and refund totals. Keep imported IDs as strings, generated event/action IDs as UUIDs. Validate units, ordering, allowed enums, references and numeric bounds. Keep ground truth in a separate evaluation store.

| Record | Fields and proposed extensions |
| --- | --- |
| Event | event_id, source, source_id, schema_version, kind, occurred_at, received_at, city, zone, service, trip_id, access_label, payload_ref. Unique source and source_id. |
| Document | document_id, version, kind, media_type, hash, restricted_ref, protected_ref, access_label, OCR status, effective_from, effective_to, city, clause IDs |
| Trip | trip_id, rider_id, driver_id, request_time, pickup_time, dropoff_time, pickup_zone, dropoff_zone, restricted pickup_latlon and dropoff_latlon pairs, estimated_fare, final_fare, trip_miles, trip_time. Add currency, provenance and evidence_version. |
| Ticket | ticket_id, trip_id, type, severity, description, access_label, gt_decision for evaluation only. Add assignment, evidence_version, policy_version and queue timestamps. Types follow PRD §8.1. Labels are support, safety or legal. Restrict compliance findings separately. |
| Action | action_id, action_type, target, requested_by, approved_by, legal_reference, status, reason, evidence. Add amount, currency, impact, policy_version, approval digest, key, effect reference and verification time. |
| Audit | event_id, trace_id, pseudonymous actor, grant version, operation, opaque resource, decision, reason code, UTC timestamp |

Document extensions in the release README. Use public NYC trips and Bitext support samples with synthetic enrichment and separate Bengaluru provenance. Reconcile counts against PRD §8. Target both trip formats, JSON streams, text, forms, image/PDF OCR and policy PDFs. Record actual parser coverage.

### API surface

The table describes target coverage. For the current authenticated walkthrough, see the [Developer Reference](reference/API_AND_REGIONS.md#api-authentication).

| Contract | Identity, validation and response |
| --- | --- |
| POST /reports | Demo fixture or signed-in operator, bounded form and text. Return a ticket receipt only. A missing trip link triggers follow-up without delaying safety routing. |
| POST /events | Ingestion identity, versioned event batch. Return accepted, duplicate and rejected counts with safe codes. |
| GET /incidents, /tickets, /safety, /actions | Entitled queues only. Filter by city, dates and category. Return protected items and opaque next cursor. |
| GET /driver/trips, /driver/trips/{id}, /driver/earnings, /driver/earnings/{id} | Driver session with ownership checked against the published trip. Return a protected projection. Support accesses permitted trips through the assigned ticket. |
| POST /tickets/{id}/analysis, /chat | Authorised task, question and version. Return typed findings, citations and degraded status. |
| POST /actions | Authorised requester, complete proposal and idempotency key. Return action ID and state. |
| POST /actions/{id}/decision, /actions/{id}/execute, /actions/{id}/reverse | Independent matching grant and proposal version. The decision takes a reason code. The simulator applies and verifies approved effects and returns existing effects on retry. |
| POST /unmask | UI session, ticket, field, purpose and explicit grant. Return transient no-store display after audit. |
| GET /audit | Admin with the audit grant. Returns a bounded list of recent protected event summaries from the existing audit tables. |

The [local Support board](reference/WORKBENCH.md#try-the-support-views) reads up to 50 recent published incidents and can filter by city. Map labels come from the same ticket binding as fare analysis. Scoped chat reuses the fare and route analysis permissions. It matches supported questions and renders deterministic answers from the assigned ticket's verified evidence. Route chat returns measured and baseline distances when verified and cites the route summary. The submitted question stays out of retrieval and model inputs.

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
- Authorise before retrieval. Apply the hybrid search contract below to policy clauses, permitted past tickets and incidents. Keep restricted safety reports out of both indexes.
- Persist each accepted event with a unique source ID and pending status before acknowledgement. Process pending events in small batches. Commit each event’s database effects and processed status together. On restart, resume pending rows and deduplicate replays. Use a unique action ID for simulated effects. Recompute late GPS evidence in event-time order and invalidate stale proposals. Reconcile event counts, missing IDs and catch-up lag. Urgent safety intake bypasses batch processing.
- Use offline fixtures for deterministic tests and simulate routing, payments and notifications. Run separate checks with real local OCR, retrieval and each configured model.

### 5.1 Model availability and fallback

[ADR 06](ADR.md#adr-06--model-use-and-safety)

Use one generation adapter for all four specialists. Keep routing, permissions, fare calculations, approval and execution in application code.

| Condition | Behaviour | Evidence mode |
| --- | --- | --- |
| OpenAI available | Send the protected task and permitted evidence to the primary LLM. Validate structured results, claims and citations. | `openai` |
| Primary timeout, transient failure or service outage | If time remains, try the local small language model once with the same protected input and checks. Show the operator that backup mode is active. | `local_slm` |
| Both unavailable, deadline exhausted or evidence inadequate | Return a degraded message, available deterministic results and a human review path. Keep the safety queue and local checklist available. | `rules_only` |
| Access denied, unsafe payload or invalid result | Block the unsafe operation. Never use a second model to bypass a denial. | Protected denial or review event |
| Scripted tests | Replay fixture responses without contacting either model. | `fixture` |

RHC-017 implements the Support fare path. The only model inputs are a verified disposition and route-deviation flag. The output selects one approved note. See the [provider configuration and limits](reference/BACKEND_AND_MODELS.md#optional-model-assistance).

Bound the whole request by the PRD latency targets. After recovery verify a protected test request before resuming primary use. Record model version, mode, latency, failure category and usage without payloads. Report quality and cost separately per mode. Unknown costs stay unmeasured. Supply credentials through environment configuration and enforce call, token and spend limits. Exact models, local runtime, hardware and provider access remain open under Q-06. A generation outage leaves the independent retrieval fallback in §5.2 unchanged.

### 5.2 Hybrid search contract

[ADR 05](ADR.md#adr-05--vector-search-bm25-and-reciprocal-rank-fusion)

1. **Scope each search before ranking.** Policy retrieval selects the permitted category and effective city policy from the catalogue or ledger. Incident analysis limits ticket candidates to the selected incident's city, service, affected zones and time window and excludes restricted reports. Earlier incidents come from the same city and service. Resolve the scope from authoritative records before either search branch runs.
2. **Use separate lexical and semantic branches.** BM25 ranks protected text in memory. MiniLM embeds the approved policy passages or incident projections and SQLite caches local vectors. Optional Pinecone indexes serve synthetic PDF clauses and scoped incident-window ticket vectors. Earlier incident symptoms, cause profiles and fare-ledger clauses use local vectors. [Hosted configuration and payload boundaries](evidence/tasks/RHC-015-hybrid-policy-retrieval-and-citations/operational-vectors.md)
3. **Fuse by rank.** For each result, sum `1 / (60 + rank)` over lists containing it, starting at rank 1. Rank 2 in both lists scores 2/62, ahead of rank 1 in only one list at 1/61. Policy search draws up to four times `TOP_K` candidates per branch, 12 by default, and fare analysis displays up to three clauses after checking the full policy. Incident analysis fuses scores separately for earlier incidents, unmatched ticket symptoms and cause profiles. RRF orders evidence independently of refund calculations and rule-based cause scores.
4. **Recheck before returning results.** Policy lookup revalidates access and event-time applicability and returns authorised clause references. An unresolved policy requires review. Incident analysis rechecks access and the incident snapshot before returning cluster counts and earlier incident references.
5. **Keep keyword fallback available.** Use SQLite scores when hosted results fail or cannot be validated. Fall back to `bm25_only` when vector retrieval is unavailable or times out. Reconcile the local policy cache from verified PDFs and check a known authorised query after recovery.

[FR-07 is partial](PRD.md#fr-07-implementation-status). General historical support-case search remains open. The current incident analysis ranks eligible tickets within a selected incident and compares earlier incidents.

#### Policy PDF lookup in the prototype

The [policy lookup](../backend/app/services/evidence/policy_pdfs.py) operates on one authorised document selected by city, category and effective date. The API rechecks permissions and the applicable version before returning excerpts.

- For specific questions, the lookup removes common words, expands recognised concepts and keeps only terms found in the selected PDF. For example, “billed twice” can match “duplicate capture”. An unknown modifier such as “pet” cannot justify returning a generic surcharge rule. Missing terms or unexpected clause IDs trigger human review.
- Explicit overview requests use `scoped_overview`. The lookup returns the complete authorised document in source order with no similarity score. Only ranked searches use `TOP_K`. The [offline evaluation](evidence/tasks/RHC-029-ai-quality-evaluation/README.md#policy-retrieval-and-citation-checks) scores these requests separately from clause ranking. This restores the sixth approval clause omitted in five earlier NYC fare answers. The approval workflow enforces that requirement independently.

## 6. Production sizing and operations

These are planning estimates. Validate payload size, skew and service time in load tests.

| Demand | Calculation and implication |
| --- | --- |
| GPS | 200,000 drivers ÷ 4s = 50,000 events/s. At an assumed 300 bytes each, 15 MB/s or 1.296 TB/day if sustained, before replicas and indexes. A 10-minute backlog is 30 million events. At 75,000/s processing with 50,000/s arriving, catch-up takes 20 minutes. |
| Partitions | At an assumed 1,000 events/s per partition, start testing 80 partitions for 75,000/s recovery. Across 15 cities the mean is ~3,333 GPS/s per city. Hash trips within regions and test hot cities independently. |
| Trips | 2 million/day ≈ 23/s average. At 2 KB per trip, ~4 GB/day before indexes. Partition by region and date. |
| Contacts and alerts | 60,000/day ≈ 0.69/s, 10× ≈ 6.94/s. The assignment minimum is 1,000 tickets in 600s (1.67/s). The [local burst](evidence/tasks/RHC-034-load-and-scalability-testing/README.md) reached 84.1 tickets/s over 11.892s with rules-only generation. Sustained capacity remains untested. Route 100+ alert types through a versioned registry. |
| Operators | 1,000 connected operators at one query every 30s ≈ 33 requests/s. At 4s assumed mean latency expect ~133 in flight. Test connection pools, provider quotas and queue delay separately. |

**Local operation.** Start React and FastAPI in separate terminals. [Quick start](../README.md#quick-start). Keep the application database and the SQLite vector cache on local disk. Refresh both retrieval indexes from committed protected records. Use structured logs and a simple permission-checked audit view for traces, metrics and security events.

**Prototype GPS data.** Follow PRD §8 for routine downsampling. Keep four-second traces for selected investigations and record the interval per trace. Use a separate high-frequency replay for the scaled load test. The production sizing above is unchanged.

**Low-priority extension · canary rollout.** Complete the required PRD §12.2 rollback drill independently. If time permits, test a local canary rollout. After all three CI gates pass, route a stable 5% cohort of synthetic airport trips to a candidate fare rule using a deterministic hash of the opaque trip ID. Record the assigned version per trip. Compare expected charges, errors and P95 latency by version. Include known affected trips in the test cohort. A confirmed overcharge triggers an immediate return to 0%, even with a small sample. With too little evidence, hold promotion. Verify rollback within 15 minutes, reconcile every affected trip and user, independently approve simulated corrections, verify totals and record the postmortem. Keep both versions in one backend. This tests release recovery independently of GPS sampling and load tests.

**Production deployment.** Use regional replicas, staged releases and rollback to the prior compatible image. Use backward-compatible migrations. Protect and test backups. Target 99.95% safety and 99.9% copilot availability. These targets remain untested.

Keep originals, backups and keys in approved regions. Classify personal, safety, audit and derived data separately. Configure retention per approved local policy, legal hold and deletion rules. Propagate expiry through indexes, caches and backups, and record deletion evidence. Review DPDP, GDPR principles and transport rules before production. No retention duration or jurisdiction is assumed approved.

Trace ingest → correlation → dispute → model → action using opaque IDs. Show denials, unmask/unblur, approvals, rejections and reversals in a protected log view. Track city volume, resolution time, safety latency, refund rate, errors, lag, tokens and spend. Alert on S1 deadline risk, leakage, duplicate effects and abnormal refunds. The integrated dashboard remains optional.

### Production controls beyond the local prototype

The [candidate scope matrix](scope.md) records implementation status. In the local diagram, FastAPI, restricted originals, SQLite journals and derived indexes share a host. Raw reports, precise points and original images can exist in restricted storage and processing memory. An entitled reveal also puts clear data in the reviewer browser. Audit the reason and resource reference without copying the revealed value. In production, isolate the original store and its keys from search, inference and telemetry identities. Recheck grants at the reveal endpoint and disable caching of clear responses.

**Later Fraud findings (FR-17).** Support currently awaits one in-process result. In production, publish a versioned finding through a transactional outbox. An authenticated agent-to-agent task carries an opaque finding ID, evidence version, expiry and correlation ID. Resolve linked disputes inside the authorised region. For each dispute, recheck assignment, access and evidence freshness before attaching a protected summary. Deduplicate by finding, version and dispute. Reject expired or superseded updates and exclude safety records. Recompute the recommendation and require fresh approval if its evidence changed. Refer executed effects for human reconciliation. Test delayed delivery, replay and revocation.

**Additional actions (NFR-10).** Bind rider blocks to a policy, impact, evidence version and independent authorised decision. For law-enforcement requests, validate the request reference, scope and jurisdiction before independent legal approval. At delivery, recheck the approval, recipient and permitted fields. Record the reference, approver, field categories, receipt and outcome in the restricted audit trail. Verify delivery and apply approved notification rules. A disclosure cannot be undone. Escalate misdelivery for incident response.

## 7. Coverage and verification

| PRD §4.1 area | First test or next extension |
| --- | --- |
| Orchestration and Fraud handoff | Run all four scoped tasks. Reject cross-ticket and stale findings. For full A2A, wrap the same request in an authenticated versioned task with correlation ID and expiry. Deliver an asynchronous result to related authorised disputes. Test duplicate, delayed, revoked and mismatched messages before enabling it. |
| GPS spoofing and fake trips | Distinguish isolated GPS spikes and separate jumps from plausible detours. Independent corroboration against trip and settlement records remains open. Evaluate labelled synthetic false positives. |
| Collusion and promo abuse | Compare repeated pseudonymous pairs and redemption eligibility against normal controls. Human review only. |
| Zone surge and ETA | Compare observed fare multipliers and travel times with zone/time baselines and minimum sample counts. Test a seeded surge bug against normal peak demand. |
| AI evaluation and tone | Run PRD §10 offline with held-out labels. Optionally compare a protected tone and clarity judge with human ratings. |
| GPS segments | Start with protected route metrics. Add zone transitions and rounded durations. Compare token counts and disposition agreement while keeping raw points restricted. |
| Override feedback | Capture reasoned human corrections separately. Compare proposed rule revisions on held-out disputes before approval. |
| Dashboard | Reconcile incident-board metrics to the required protected log view for the same city and interval. |

Use the [delivery order](PLANS.md#delivery-order) to schedule work and capture evidence after each increment.

- Block staging on functional, security and AI failures. Capture one blocked and corrected passing run per category. Include unit and integration tests, static, dependency and secret checks, all nine PRD denials, safety-list exclusion for privileged users and zero leakage at three sinks.
- Apply PRD §10 denominators and thresholds, including 40/50 dispute agreement, ≥90/100 severity matches, 25/25 S1 recognised and routed within 60s, ≥95% claim faithfulness and ≥90% document issue precision. Record missing evidence, abstentions and provider mode. Keep evaluation labels out of runtime.
- Test RRF ordering, ties, duplicate chunks and permission filters. Disable both vector paths, restart search in BM25-only mode, change a policy and verify current citations before and after re-indexing. Simulate OpenAI failure with local SLM available, both models down, stream backlog, MCP outage and combined MCP and both-model failure. Verify mode changes, degraded messaging and recovery back to OpenAI. Verify one durable S1 receipt, no lost events, re-indexing and replay. Roll back a seeded fare regression within 15 minutes including verification. Reconcile affected trips and approved corrective refunds, then write the postmortem.
- Measure scaled GPS, ≥1,000 tickets in 10 minutes and ≥50 concurrent users. Inject S1 reports during load and record SQLite lock waits, busy errors, event backlog lag and urgent queue latency. Restart the backend mid-batch and check for missing events or duplicate effects. Record throughput, P50/P95, errors, first bottleneck and environment. Check ≤30s dispute and ≤8s P95 chat. Keep production extrapolations separate.
- EV-02 awaits the panel pack. Q-01–11 remain open. Publish measured evidence, architecture gaps, risk owners, limitations, README, release notes and built/partial/stubbed/designed-only matrix at release. No test results are claimed here.
