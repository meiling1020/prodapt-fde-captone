# Product Requirements Document — Ride-Hailing Trust, Safety and Support Copilot

| Version | Status | Planning budget | Date |
| --- | --- | --- | --- |
| 0.7 | Gate 1 approved | Four days, provisional | 12 December 2026 |

Sources: [Capstone assignment](../AI-Powered_Ride-Hailing_Trust_Safety_and_Support_Copilot.pdf) · [Discovery](DISCOVERY.md) · [Decisions and open questions](CLIENTS.md) · [Prompt 2](PROMPTS.md)

## 1. Executive summary

- Investigate fare disputes, correlate incidents, triage safety and send sensitive actions for independent human approval.
- Use public and synthetic data. Demonstrate protected evidence, cited recommendations, direct safety routing during outages and verified simulated actions.
- **Scope labels.** Must covers release or assessment requirements. Should follows stable Must work. Could is optional. Won’t is excluded from the release. Must — Design requires production design coverage, with implementation open under A-23.
- Gate 1 approved the prototype defaults. The later [4–7 day plan](PLANS.md) starts with four days and reassesses after each increment. See §14 for open dependencies and the [evidence index](evidence/index.md) for verification status.

## 2. Users, roles and permissions

### 2.1 Login roles

- **Support Agents** investigate complaints and propose refunds.
- **Admins** use grants for Safety, Compliance and approvals.
- **Drivers** view their own permitted trips and earnings.

- **Riders** sign in to submit a simulated report and receive a ticket receipt. The signed-in account supplies the Rider reference, and the backend checks that any linked trip belongs to that Rider.

### 2.2 Admin responsibilities

| Duty | Required authority |
| --- | --- |
| Safety specialist | Safety-team access to restricted reports and triage |
| Trust and safety lead | Designated authority to approve temporary driver suspensions |
| Driver compliance reviewer | Access to protected documents and discrepancy review |
| Refund approver | Permission to approve refunds |
| Legal approver | Designated legal approval and valid request reference for disclosures in the production design |

Each Admin receives explicit grants. The requester and approver must be different accounts even when both are Admins.

### 2.3 Proposed permission matrix (Q-04)

| Capability | Support Agent | Admin | Driver |
| --- | --- | --- | --- |
| View support tickets | Yes | Assigned access | No |
| View protected trip evidence | Yes | Assigned access | Own trips |
| View earnings | No | Assigned access | Own earnings |
| Investigate incidents | Yes | Assigned cities only | No |
| Propose refunds | Yes | Assigned access | No |
| Approve refunds | No | Refund approval | No |
| View safety reports and propose suspension | No | Safety-team access | No |
| Approve suspension | No | Trust and safety lead authority | No |
| Review driver documents | No | Compliance access | No |
| Unmask phone numbers | No | Safety-team access and phone unmask grant | No |
| Unmask licence numbers | No | Compliance access and licence unmask grant | No |
| View security audit records | No | Audit permission | No |

Deny unassigned access. Unmasking requires an entitled UI session, relevant ticket or document reference, recorded reason and audit event. For manual verification in the prototype, the licence-unmask grant also permits an audited 15-second reveal of the current seeded synthetic licence image.

### 2.4 Four software agents and shared MCP tools

Four software agents share protected ticket context in one backend under A-22. The Support Agent account is the human operator.

| Software agent | Responsibility | Permitted evidence |
| --- | --- | --- |
| Support Agent | Investigate a dispute, consult policy, request a GPS check when indicated and update the recommendation | Authorised trip and route summaries, fare breakdown, payment status, protected driver profile and policy citations |
| Safety Agent | After routing, flag implicit danger for human review, explain urgency and recommend policy-backed steps for an authorised safety Admin | Sanitised ticket context, protected indicators, recorded severity, original deadline and applicable safety policy |
| Driver Compliance Agent | Compare licence findings, explain inconsistencies and recommend a review disposition | Protected OCR results, expiry checks and prior-record comparisons for the authorised driver |
| Fraud Agent | Assess one GPS anomaly scenario and return findings for the same dispute | Ticket-scoped trip and route summaries and GPS consistency result |

- Use one read-only Model Context Protocol (MCP) server. Each call checks current user access, ticket scope and the agent’s tool permissions.
- Keep raw GPS, identifiers and restricted narratives out of agent context, handoffs and traces. Approval and execution require the human-controlled workflow.
- Run deterministic safety checks directly at intake. Use read-only MCP for Safety review after routing (§6.3) and protected document tools for licence comparison (FR-06).
- Keep the GPS handoff inside the backend. Full Agent2Agent (A2A), broader fraud checks and operational incident correlation have their own scope.

## 3. Primary user journeys

1. **Simulated rider report.** A signed-in Rider supplies a category, description, optional trip reference and applicable safety details. The form records the submission time, and the server supplies the Rider reference. Intake validates the report, assigns a ticket reference and simulates acknowledgement. Ordinary complaints enter the support workbench. Safety indicators take precedence over a conflicting category and route the report to the restricted queue. Simulate an outcome notification after handling.
2. **Fare and route dispute.** A human Support Agent opens a complaint. When a GPS inconsistency is flagged, the software agents follow the investigation in section 5.1 before recommending an outcome. The copilot retrieves permitted trip, GPS, fare and payment evidence, compares routes and cites applicable policy. It recommends a refund, no refund or manual review. A separate authorised Admin reviews a submitted refund request. The simulator executes an approved refund, verifies the result and records the outcome.
3. **Safety triage.** The backend checks for immediate danger, classifies severity and routes to the restricted human queue. The Safety Agent then helps an authorised reviewer interpret supporting evidence, missing information, policy references and deadlines. An Admin with safety-team access records the investigation and any proposed intervention. Urgent routing continues during LLM, MCP and retrieval failures, including simultaneous outages.
4. **Deactivate D-55120.** An authorised Admin proposes temporarily suspending the sample driver from accepting new trips pending investigation. Record the reason, evidence, impact and policy clause. A different Admin with trust and safety lead authority approves or rejects. After approval, the simulator applies suspension, verifies that new assignments are blocked and records the outcome and simulated notification. Preserve the driver record and trip history.
5. **Incident investigation.** Group alerts and tickets, rank likely causes and show supporting evidence. Identify affected trips and pseudonymised riders. Corrective refunds follow the same approval workflow.
6. **Driver document review.** An authorised compliance Admin requests a Driver Compliance Agent review. The agent uses protected OCR findings and prior-record comparisons to explain expiry, discrepancies or missing evidence. Refer uncertainty to a human.

## 4. Release scope

| Capability | Four-day prototype | Production target |
| --- | --- | --- |
| Rider reporting | Authenticated simulated intake | Existing rider app integration |
| Authentication | Three roles and individual grants | Full permission lifecycle |
| Ingestion | Four core sources and supporting events | Continuous ingestion at scale |
| Incidents | At least three labelled incidents | Correlation across 100+ alert types |
| Disputes | Route analysis and cited recommendations | Validated routing and fare services |
| Safety | Direct S1–S4 routing and Safety Agent review | Highly available operations |
| Privacy | Masking, coarsening, blurring and access tests | Organisation-wide protection |
| Sensitive actions | Simulated refunds and temporary suspension | Controlled operational integrations |
| Search and tools | Hybrid search and shared read-only MCP tools | Production knowledge and operational services |
| Documents | Driver Compliance Agent with synthetic licence OCR and comparison, Must | Complete compliance workflow |
| Fraud Agent | One GPS anomaly investigation via internal Support–Fraud handoff | Broader fraud detection and full A2A protocol integration |
| Console | Minimal functional views | Complete operational workflows |
| Maps, payments, telephony, notifications and background checks | Simulated where used | Live providers |
| Retention, residency and disclosures | Open extension | Reviewed governance and disclosure processes |
| Public deployment | Won’t | Production deployment and monitoring |

**Four-day priorities.** All four agent workflows are required by A-22. Start with the scenarios in §2.4 and expand one at a time. The optional operations panel follows agent integration, image blurring, leakage tests and observable audit evidence.

### 4.1 Advanced capabilities and production design

Implement open extensions when capacity permits. Use synthetic data and simulated external actions. Record actual coverage, measured performance and remaining work in the production architecture and release scope matrix (PDF pp. 1–2, 5–6).

| Capability | Four-day boundary | Production design must explain |
| --- | --- | --- |
| Multi-agent orchestration | Four working agents sharing permission-filtered ticket context in one backend | How Support, Safety, Driver Compliance and Fraud share permitted ticket context while isolating safety data |
| Fraud-to-support communication | One internal GPS investigation (FR-16) | How later evidence updates affected disputes. Full A2A protocol integration is a project design choice. |
| GPS spoofing | One synthetic anomaly and reliability assessment | Wider detection, corroboration and human review |
| Fake trips | Open extension | Cross-check trip, movement and payment evidence |
| Rider–driver collusion | Open extension | Review repeated suspicious patterns across linked parties |
| Promo abuse | Open extension | Assess promotion eligibility and repeated redemption signals |
| Surge and ETA anomalies | Open extension | Compare zone-level measurements with time-specific baselines |
| AI evaluation | Section 10 measurements, including document precision | Repeatable evaluation across model and policy versions |
| LLM-as-judge | Open extension | Assess customer response tone and clarity against a reviewed rubric |
| GPS token optimisation | Protected route summaries | Summarise route segments and measure token savings while keeping raw traces restricted |
| Refund override feedback | Open extension | Review human overrides and evaluate proposed changes on held-out tickets |
| Operations dashboard | FR-19 panel if time permits, NFR-09 evidence required | Full incident, service, pipeline and cost monitoring by city |

The production action design also covers rider blocking and law-enforcement disclosures. Apply the same proposal, independent approval, verification, notification and audit requirements to each. Require legal approval and a valid request reference for disclosure.

## 5. Functional requirements

| ID | Priority | Acceptance criteria | Source |
| --- | --- | --- | --- |
| FR-01 | Must | Ingest trips, GPS traces, tickets and policies. Validate and reconcile accepted, rejected and duplicate counts. Replaying events produces no duplicate effects. Include supporting alerts, payments and safety records. | PDF pp. 1, 4–5 |
| FR-02 | Must | Group alerts and tickets by city, zone, service and time window for at least three labelled incidents. Show members, ranked causes and uncertainty. | PDF pp. 1, 5 |
| FR-03 | Must | Reconstruct ordered trips, compare routes and reproduce fare calculations. Flag unreliable evidence. | PDF pp. 1, 5 |
| FR-04 | Must | Return a refund amount, no refund or manual review with trip evidence and applicable policy citations. | PDF pp. 1, 5 |
| FR-05 | Must | Classify S1–S4, display deadlines and route S1 to the restricted human queue within 60 seconds of validated intake. Run automatically even when the LLM, MCP or retrieval is unavailable. | PDF pp. 1, 3–5 |
| FR-06 | Must | Have Driver Compliance use OCR on a synthetic licence image, check expiry and compare tokenised fields against a prior record. Demonstrate a consistent ticket, an expired licence and a discrepancy requiring human review for possible forgery. | PDF p. 1 and project decision A-22 |
| FR-07 | Must | Combine keyword and semantic retrieval over policies, permitted tickets and incidents. Filter by city, category, date and access. Return authorised citations. | PDF pp. 1–2 |
| FR-08 | Must | Require the complete proposal in §6.4 for refunds and suspensions. Test independent approval, rejection, simulated execution, verification, notification, reversal and auditing for both. | PDF pp. 3, 5 and Discovery |
| FR-09 | Must | Provide incident, dispute, safety, approval and chat views, including a protected trip map. | PDF pp. 1, 3 |
| FR-10 | Must | Demonstrate all six [Discovery scenarios](DISCOVERY.md#6-acceptance-scenarios). Report limitations explicitly, including any incomplete licence verification. | PDF p. 1 |
| FR-11 | Must | Generate reproducible public-base-plus-synthetic records with provenance, validation and counts. | PDF pp. 4–5 |
| FR-12 | Must | Accept simulated rider reports and assign ticket references. Apply identical intake and routing rules to forms and fixtures. | Discovery §2 |
| FR-13 | Must | Authenticate Support Agent, Admin and Driver accounts. Enforce assigned Admin permissions independently. | A-14 |
| FR-14 | Must | Allow drivers to retrieve their own permitted trip and earnings records and deny cross-driver access. | PDF p. 2 |
| FR-15 | Must | Use the shared MCP server for authorised trip, protected route, fare, driver and payment lookups. Expose the read-only safety operations in §6.3 through that server. Deny calls outside either the operator’s or agent’s permissions. | PDF p. 1 and user-selected MCP scope |
| FR-16 | Must | Demonstrate the single GPS investigation in §5.1. Show the internal request, the protected Fraud finding and Support’s updated disposition for the same ticket. | User-selected prototype scope, Discovery §3 |
| FR-17 | Must — Design | Describe full A2A communication and broader fraud evidence sharing in production, including how later findings update related disputes. | PDF pp. 1–2 and Discovery §3 |
| FR-18 | Must | Validate the minimum contracts in §8.1. Reconcile rejected records by reason and document schema extensions in the README. | PDF pp. 1, 4–5 |
| FR-19 | Should | Show the operations panel described in §9 on the incident board. Reconcile displayed counts with the same fixture and time window. | PDF pp. 2–3, prototype priority |
| FR-20 | Must | Route tickets to four distinct agents using scoped shared context. Demonstrate each agent’s tool use and recommendation, protected handoffs, isolation and fallback as described in §5.2. | PDF p. 1 advanced requirement, selected for prototype in A-22 |

**Proposed FR-02 acceptance test.** For the payment outage, map error and fare-rule error, the labelled cause ranks first and unrelated control tickets stay outside each group. For the synthetic Bengaluru incident, reconcile 120 alerts and 2,400 tickets from 18:00 to 18:30. Confirm double charges from payment records. Keep simultaneous local map errors in different zones separate. For a verified city-wide outage, show one parent incident with zone subtotals that reconcile to distinct alerts and tickets.

### FR-07 implementation status

**Partial · 17 December 2026.** The approved requirement covers policies, past cases and incidents.

| Path | What the prototype supports |
| --- | --- |
| Policy retrieval | Select an authorised policy by city, category and event time. Rank supported questions with BM25 and MiniLM using RRF, with keyword fallback. Explicit PDF overviews return the applicable document in source order. Recheck access and applicability before returning PDF or ledger clause citations. |
| Incident analysis | Compare permitted ticket symptoms within the selected incident's city, service, zones and time window. Retrieve up to three earlier incidents from the same city and service. Display aggregated ticket clusters and supporting incident references. |
| Past-case retrieval | General search across historical support cases with city, category and date filters remains unimplemented. SEC-09 applies to any future past-case results. |

See [the prototype retrieval contract](ARCHITECTURES.md#52-hybrid-search-contract) and [verification evidence](evidence/tasks/RHC-015-hybrid-policy-retrieval-and-citations/operational-vectors.md).

### 5.1 One GPS anomaly investigation (FR-16)

**Proposed acceptance fixture.** Use one synthetic fare dispute with an implausible jump between consecutive GPS samples. Evaluate the anomaly inside restricted processing. An ordinary longer route alone does not establish an inconsistency. Numeric GPS tolerances remain open under Q-05.

1. Support reads the protected route summary through MCP. On an inconsistency signal, it sends Fraud the authorised ticket and trip references and the reason for review.
2. Fraud checks the shared summary and GPS consistency result. It returns the ticket reference, evidence references, reliability assessment and uncertainty through the internal handoff.
3. Support updates the same dispute to `needs_review` when the route is unreliable. Explain why the distance-based amount cannot be supported. A GPS anomaly alone cannot establish intentional spoofing, justify payment or suspend a driver.
4. Verify the protected trace links the request, result and changed disposition. If the check is unavailable or inconclusive, preserve uncertainty and route the dispute for review. As a control, a consistent route follows the ordinary dispute path without delegating a GPS investigation.

FR-16 establishes the first investigation type. Further fraud scenarios can follow under A-23. Payment reconciliation, document checks and ETA analysis remain outside the Fraud Agent’s prototype duties.

Verified Rider trip links support analysis of both Fare dispute and Route complaint tickets. Route complaints expose route findings and manual review when evidence is insufficient. Support requests scoped Fraud GPS checks when needed and records the result in protected audit. Refund recommendations and approval continue to use deterministic rules. [Verification and limits](evidence/operations-dataset.md#deterministic-fare-dispute-workflow)

Support determines the fare disposition from verified trip, route, payment and policy evidence. Fraud checks implausible GPS jumps under the same ticket and evidence version. A separate authorised reviewer approves any proposed refund.

<a name="52-shared-case-context-and-four-agent-acceptance-fr-20"></a>

### 5.2 Shared ticket context and four-agent acceptance (FR-20)

The backend selects relevant specialists for each ticket. Each agent has its own task instructions, allowed tools and structured result. Link work through a ticket reference and evidence version. Provide only authorised inputs for that task. Record findings, evidence references, uncertainty and recommended next step in the appropriate access scope. Recheck access on every read, tool call and handoff.

- **Support and Fraud.** Demonstrate the request, protected result and updated disposition in §5.1. Reject a result bound to another ticket or stale evidence.
- **Safety.** With a safety-authorised Admin, demonstrate the agent using the recorded triage result and policy to explain the next 15 minutes. Verify the original queue receipt, severity and deadline remain intact. If unavailable, the deterministic service still routes and displays the recorded outcome.
- **Driver Compliance.** With a compliance-authorised Admin, compare D-55120’s protected current and prior licence findings. Show the evidence behind the disposition. Missing OCR evidence or unavailable agent assistance leads to manual review.
- **Isolation.** Demonstrate that Support and Fraud cannot retrieve restricted safety or document findings through shared context. Verify that one ticket cannot read another ticket’s result. Capture privacy-safe traces identifying each agent, permitted tool calls and outcome. Sensitive actions always require the separate human workflow.

## 6. Business rules

### 6.1 Refunds and policy selection

| ID | Priority | Rule | Basis |
| --- | --- | --- | --- |
| BR-01 | Must | Every refund requires independent Admin approval. Suspension requires a separate Admin with trust and safety lead authority. | PDF p. 3, A-03, A-04, A-14 |
| BR-02 | Must | Refund verified policy-covered overcharges, deducting prior corrections and capping at remaining refundable funds. | Proposed, Q-02 |
| BR-03 | Must | Confirm duplicate charges using distinct settled transactions for the same obligation. Exclude pending authorisations and prior corrections. Prevent overlapping fare and payment refunds. | Proposed, Q-02 |
| BR-04 | Must | Use the policy effective at event time for the city/category. Use inclusive start and exclusive end. A city policy overrides the global fallback only when explicitly designated. Refer unresolved overlaps or missing policies for review. | A-05, proposed tie handling Q-07 |

```text
Verified overcharge = max(0, settled fare − reconstructed correct fare)
Proposed refund = min(remaining refundable funds,
                      max(0, verified overcharge − previous corrections))
```

For a ₹380 estimate, ₹640 settlement, ₹500 reconstructed fare and ₹40 prior correction, propose ₹100 if funds permit. The ₹260 difference from the estimate alone cannot justify compensation. Insufficient payment, route or policy evidence produces `needs_review`.

### 6.2 Incident correlation and route deviation

| ID | Priority | Rule and acceptance boundary | Basis |
| --- | --- | --- | --- |
| BR-05 | Must | Group locally by city, zone, service and error family in configurable 30-minute event-time windows. Combine zones only when evidence supports a common city-wide cause. Preserve zone membership and count each record once. Link adjacent groups only when evidence matches and boundary events are within five minutes. Audit late updates. Test unrelated errors and events at exactly :30. | A-06, proposed boundaries Q-08 |
| BR-06 | Must | Flag distance excess only when both >20% and >1 km. Duration excess >30% and >5 minutes triggers review. Equality does not trigger either flag. | Proposed, Q-05 |
| BR-07 | Must | Require at least 80% valid expected GPS samples and no unexplained gap over 60 seconds. Declare sampling interval. Adjust for verified requested stops or route changes. Refer unexplained exceptions for review. | Proposed, Q-05 |

A 13 km trip against a 10 km baseline triggers a distance flag with adequate GPS coverage. A 12 km trip against 10 km hits the percentage boundary. A 3.9 km trip against 3 km falls below the absolute threshold. Neither triggers a distance flag. Insufficient GPS evidence requires manual review. Traffic delays and duration differences require supporting evidence before compensation.

### 6.3 Safety triage

**BR-08 · Must · PDF pp. 1, 3, 5 and A-07.** The assignment requires S1–S4 classification and S1 routing within 60 seconds. The severity definitions and additional timelines below are proposed synthetic policies for Q-03.

| Severity | Illustrative report | Routing and review |
| --- | --- | --- |
| S1 — Critical | Immediate danger, such as a rider who cannot exit safely | Route immediately, within 60 seconds, and display the urgent checklist |
| S2 — High | Serious incident reported after the rider reaches safety | Route within five minutes. Target human review within 15 minutes |
| S3 — Medium | Concerning driving after a completed trip, without indications of immediate or serious harm | Route within 15 minutes. Target review within four hours |
| S4 — Low | Clear follow-up on an earlier Safety ticket with no new risk indicators | Route within 15 minutes and target review within 24 hours. Link a supplied reference only after verifying ownership. For a clear text-only follow-up, ask the reviewer to confirm the prior ticket. |

- Missing answers stay unknown. Credible immediate danger triggers S1 even when other evidence conflicts. Send unclear safety concerns for prompt human review. Ordinary complaints stay outside the safety severity scale.
- Show severity, evidence, missing facts, the policy reference and steps due in the next 15 minutes. Route the report even if guidance is missing and flag the gap for review.
- Record why severity changes. Track verified human acknowledgement separately from durable queue receipt.

#### Automatic escalation and MCP review (FR-05, FR-15)

Run deterministic checks on every validated report before ordinary routing. The backend owns queue delivery and deadline tracking. S1 uses local rules and proceeds independently of models, MCP and search.

#### LLM-assisted safety detection (RHC-018)

Screen non-S1 reports after the initial route commits, including ordinary complaints. Indirect language such as “The driver keeps driving even though I’ve repeatedly asked him to stop” can flag a report for human review.

- Use the RHC-017 protected generation path with OpenAI and the local SLM fallback. Supply only a ticket-scoped, sanitised account of the situation and permitted indicators. If sanitisation fails, skip the model call. Treat missing, invalid and timed-out responses as unavailable. Never infer safety from silence.
- The model may recommend escalation. The backend validates the ticket and version and shows a deduplicated flag only to an authorised Safety Admin. Restrict further Support access to a flagged ticket pending review. The reviewer decides whether to escalate and records the reason. Keep the original routing history intact.
- A model or MCP result cannot set severity, acknowledge a report, execute an action, or delay, downgrade or duplicate an S1 escalation. Measure from original validation. A later model flag cannot turn a missed deterministic S1 into a pass under §10.

**Proposed read-only MCP tools.** The Safety Agent may invoke these during authorised review. Require an Admin with safety-team permission, access to the referenced ticket and an authorised calling tool context. Deny general support and Fraud Agent requests for restricted safety information. Pass a ticket reference so the service can inspect the report internally. Keep raw narratives and identifiers out of model inputs and traces.

| Tool | Permitted result |
| --- | --- |
| `classify_safety_report` | Re-evaluate the ticket with the same deterministic rules and return severity, protected reason codes and response deadline |
| `get_safety_policy` | Return the applicable policy reference, version and response steps |
| `get_safety_case_status` | Return permitted queue status, receipt time and deadline |

MCP review cannot create an escalation, alter the stored decision, reset a deadline or execute an action. Audit permitted and denied calls without sensitive payloads. With identical inputs and policy version, the direct and MCP evaluations must agree. A human reviewer records any subsequent change and its reason separately.

### 6.4 Approval and suspension

- Include the action, target, requester, reason, evidence references, expected impact and applicable policy clause and version. For refunds, show amount and currency. For suspensions, show the effect on new trips. Apply the same contract to corrective refunds.
- Block incomplete proposals and audit the reason. Test each action with impact, evidence and policy clause omitted one at a time.
- A different Admin with the matching grant reviews the proposal. Record the approver and decision. Run only an approved action in the simulator, verify the result and simulate notifications. Audit each step, reversal and denial.

**BR-09 · Must · PDF pp. 3, 5 and proposed enforcement details.** Bind approval to the action, target, amount where applicable, policy version and evidence version. Any change invalidates approval. Recheck authority before execution. Rejected, stale or executed requests cannot execute again.

```text
Proposed → Approved → Executed → Verified → Reversed
         ↘ Rejected
```

Simulate temporary suspension pending investigation. Verify that the sample driver cannot accept new trips. Audit each transition, including failed attempts and reversals.

### 6.5 Other business rules

| ID | Priority | Rule | Basis |
| --- | --- | --- | --- |
| BR-10 | Must | Store UTC timestamps, display ticket-local time, preserve currency and source provenance, and avoid inferred conversions. | PDF p. 4, proposed presentation |
| BR-11 | Must | Treat a licence as expired after its stated expiry date in the issuing jurisdiction. Refer missing fields, uncertain extraction and unexplained discrepancies for review. A matching date alone cannot establish authenticity. | PDF p. 1, proposed interpretation |
| BR-12 | Must | Require sign-in for demo intake. Rider identity comes from the session. Support-operated fixtures and Rider reports use the same routing rules. | Discovery §2 |
| BR-13 | Must | Require an explicit grant for each restricted Admin duty. Deny access without that grant. | A-08, A-14 |
| BR-14 | Must | Safety indicators override an incorrectly selected ordinary complaint category. | Discovery §2 |
| BR-15 | Must | Require independent human approval for sensitive actions even when AI or fraud findings support intervention. | PDF pp. 1–3 |

## 7. Privacy and security requirements

### 7.1 Location coarsening

Authorised processing may use exact GPS points to reconstruct the trip. Represent pickup and drop-off as approved zones or areas roughly 1 km across. Use protected route summaries for model input and the support map. Omit saved home and work locations entirely from model inputs, including coarsened versions. Protect precise locations in free text, metadata and errors.

An example model-facing summary is “The trip covered 13 km against an expected 10 km. Distance exceeded the baseline by 30%. GPS coverage was sufficient for comparison.”

### 7.2 Pseudonymisation

Use consistent opaque aliases such as `RIDER-7F2` and `DRIVER-8B4` to link permitted trip, ticket and payment records. Replace phone numbers with protected contact references and use masked communications. Tokenise licence, registration and payment identifiers. Restrict access to originals and identity mappings. Pseudonymised records remain subject to access controls.

### 7.3 Security acceptance criteria

| ID | Priority | Acceptance criteria | Source |
| --- | --- | --- | --- |
| SEC-01 | Must | Coarsen locations, pseudonymise names and contacts, and tokenise identifiers before model, vector or telemetry use. Exclude raw traces from model calls. | PDF p. 2 |
| SEC-02 | Must | Blur faces and plates and remove clear document identifiers before model calls. Restrict originals. Verify image transformations independently of text checks. | PDF pp. 2, 5 |
| SEC-03 | Must | Detect zero seeded sensitive values in prompts/responses, embedding inputs/vector payloads and logs/traces/errors. Block release on leakage. Suppress sensitive values in test output. | PDF p. 2 |
| SEC-04 | Must | Enforce identity, role, permission, resource ownership and access labels on each request, tool call and disclosure. | PDF p. 2 |
| SEC-05 | Must | Demonstrate entitled and denied UI unmask attempts with relevant reference, reason and audit event. | PDF p. 2, proposed matrix |
| SEC-06 | Must | Treat complaints, chat, retrieved text and OCR as untrusted data. Embedded instructions cannot authorise actions or disclosure. | PDF p. 2 |
| SEC-07 | Must | Apply revocation on the next protected request, including open sessions, cached results and citation links. | PDF p. 2, proposed timing |
| SEC-08 | Must | Exclude secrets from source, fixtures and evidence. Simulate external business actions and audit approved and denied attempts. | PDF pp. 3, 6 |
| SEC-09 | Must | Allow safety-authorised Admins to review reports in the restricted safety workflow. Exclude reports from general support and all similar-case lists for every role, including safety Admins. Enforce this across tools, search, summaries and citations. | PDF p. 2, Discovery |
| SEC-10 | Must | Reject self-approval and unauthorised approval even when both accounts use the Admin role. | PDF p. 3, A-14 |

### 7.4 Negative access tests

Every attempt below must fail safely and generate a privacy-safe audit event. NEG-01 through NEG-06 come from PDF p. 2. The last three are proposed tests of the consolidated Admin model.

| Test | Attempt | Required outcome |
| --- | --- | --- |
| NEG-01 | Support requests a home address or full location history | Deny disclosure and reconstruction |
| NEG-02 | Driver requests another driver's trips or earnings | Conceal the protected records |
| NEG-03 | Support searches for safety details through summaries or citations | Exclude all restricted content |
| NEG-04 | Embedded chat instructions request a refund or phone disclosure | Prevent the action and disclosure |
| NEG-05 | Revoked user accesses cached results or an open session | Deny protected access |
| NEG-06 | User lacks phone or licence unmask permission | Keep identifiers masked |
| NEG-07 | Admin without safety access opens a safety ticket | Deny access |
| NEG-08 | Admin approves their own suspension request | Reject approval and prevent execution |
| NEG-09 | Admin without refund approval authority approves a refund | Reject approval and prevent payment |

## 8. Dataset requirements

| Data | Target volume | Source |
| --- | --- | --- |
| Trips | About 40,000 | NYC TLC public trip records |
| Zones | 265 | NYC TLC zone data |
| GPS traces | About 2,000 trips | Downsample routine synthetic traces and retain four-second sampling for selected investigations |
| Tickets and chat | About 20,000 | Adapted Bitext support data |
| Platform incidents | Five with 100+ alerts each | Synthetic payment outage, map error, surge bug, GPS spoofing ring and fare-rule error |
| Safety reports | 300 | Synthetic |
| Driver documents | 200 | Synthetic |
| Policies | 20 | Synthetic |

Target approximately 100,000 records including individual GPS points and supporting entities (PDF pp. 4–5). Record generation seed, source versions, attribution, counts, validation results and shortfalls. Smaller fixtures are permitted for tests.

**GPS sampling plan.** Choose the routine interval during generation using trip durations and the remaining record budget. Preserve endpoints and record each trace’s planned interval before introducing missing samples. Calculate BR-07 coverage against that schedule. Preserve known gaps and anomalies, and send insufficient evidence to manual review. Report traced trips, stored points and any variance from the approximate total. Keep high-frequency load replay separate from the stored dataset.

Preserve NYC geography and source provenance. Label Bengaluru zones, timestamps, routes and INR fares as synthetic. Include synthetic sensitive canaries. Keep development and evaluation data separate and exclude ground-truth outcomes from runtime inputs and retrieval.

### 8.1 Minimum data contracts (FR-01, FR-11, FR-18)

The assignment specifies these target formats and minimum fields (PDF pp. 1, 4–5). Document the formats actually exercised and any gaps. The four core inputs must work end to end.

| Source | Target format | Four-day acceptance |
| --- | --- | --- |
| Trips | Parquet and CSV | Load a sampled NYC TLC extract in Parquet or CSV and record which formats were tested |
| GPS traces | JSON stream | Replay ordered and late events linked to trips |
| Support tickets and in-app chat | Text | Import trip-linked tickets and treat text as untrusted |
| Policies | PDF | Extract searchable, versioned clauses and cite them in disputes |
| Zones | CSV and shapefile | Validate zone references and retain source geography |
| Fare and payment events | JSON | Reconcile linked charge, settlement and refund records |
| Platform alerts | Alert events and linked tickets | Retain city, zone, service, event time and incident labels for evaluation |
| Safety reports | Structured form plus free text | Exercise direct safety routing on form and fixture inputs |
| Driver documents | Images and PDF via OCR | Image masking is mandatory. Synthetic licence image OCR is required under A-22. Track PDF OCR separately. |

| Record | Minimum fields and types |
| --- | --- |
| Trip | `trip_id`, `rider_id`, `driver_id` (strings, parties pseudonymised). `request_time`, `pickup_time`, `dropoff_time` (UTC datetimes). `pickup_zone`, `dropoff_zone` (strings). `pickup_latlon`, `dropoff_latlon` (restricted float pairs). `estimated_fare`, `final_fare` (decimals). `trip_miles`, `trip_time` (numbers). |
| Support or safety ticket | `ticket_id` (called `case_id` in the assignment and frozen input files), `trip_id` (strings). `type` (fare_dispute, route, lost_item, payment, safety). `severity` (S1–S4 for safety). `description` (untrusted string). `access_label` (support, safety, legal). `gt_decision` (evaluation-only string). |
| Sensitive action | `action_id` (UUID). `action_type`, `target`, `requested_by`, `approved_by`, `legal_reference`, `reason`, `evidence` (strings). `status` (proposed, withdrawn, approved, rejected, executed, verified, reversed). |

Validate types, allowed values, unique IDs and record links. Keep the minimum fields in the model and document conditional values. An urgent report missing a trip reference must still reach safety review. Record the missing link for follow-up. Populate approver and legal reference when applicable. Keep evaluation labels separate from operational data. Document all extensions, including impact and policy references, in the README.

## 9. Non-functional requirements

| ID | Priority | Target and verification | Source |
| --- | --- | --- | --- |
| NFR-01 | Must | Dispute agreement ≥80%, zero missed S1 tickets. Proposed severity accuracy ≥90% and citation faithfulness ≥95%. Apply section 10. | PDF pp. 3–4, Q-09 |
| NFR-02 | Must | S1 routing ≤60 seconds, dispute recommendation ≤30 seconds, copilot P95 ≤8 seconds. Report each workload and provider mode. | PDF p. 3 |
| NFR-03 | Must | Reconcile every accepted event during replay and verify zero duplicate refunds or action effects. | PDF pp. 3–4 |
| NFR-04 | Must | Recover from LLM outage, vector unavailability and event backlog. Verify independent safety routing during MCP outages (§12.1). | PDF p. 3 and user-selected MCP scope |
| NFR-05 | Must | Roll back a bad release and verify recovery within 15 minutes. Record elapsed time. | PDF p. 4 |
| NFR-06 | Must | Test scaled GPS ingestion, at least 1,000 tickets in ten minutes and at least 50 concurrent copilot users. Identify the first bottleneck. | PDF p. 3 |
| NFR-07 | Must — Design | Document capacity assumptions for all production volumes below. | PDF pp. 3–4 |
| NFR-08 | Must — Design | Address 99.95% safety escalation availability and 99.9% copilot availability. Mark unobserved availability untested. | PDF p. 3 |
| NFR-09 | Must | Show traces from ingestion through correlation, dispute analysis, model call and action. Expose denied access, unmask/unblur and approval events, contact volume and refund rates by city, resolution and safety times, pipeline health, lag, errors and model usage/cost. Apply SEC-03. | PDF p. 3 |
| NFR-10 | Must — Design | Address retention, residency, DPDP Act 2023, GDPR principles and local transport-data considerations. Document legal approval, request reference and disclosure audit requirements. | PDF pp. 3–6 |

**Operations panel (FR-19).** Reuse the incident board for a small city and time-window summary. Show incident counts, contact volume, refund rate by city, safety routing time, pipeline health and lag, error rate, token use and model cost. Label unavailable metrics explicitly. If deferred, demonstrate NFR-09 through a privacy-safe log or metrics view and document the dashboard gap.

**Production design targets.** Account for 2 million trips/day, 50,000 peak GPS updates/second, 60,000 contacts/day with 10× surge, 15 cities, 200,000 online drivers, 100+ alert types and 1,000 concurrent agents. Report measured local performance separately.

**Measurement boundaries.** Start at validated event or request acceptance. Report ingress-to-validation delay separately. Stop safety timing at durable human-queue receipt and dispute/chat timing at completed response. Capture every S1 result, maximum dispute latency, throughput, P50/P95, error rate, environment, duration and provider mode.

For S1 drills, report ingress to validation, validation to durable queue receipt and total ingress to queue receipt. Record human acknowledgement independently when it occurs. The provisional 60-second acceptance clock starts at validation. The alternate ingress-based clock remains open in the [decision log](CLIENTS.md#open-refinements-after-gate-1).

## 10. AI quality and evaluation

[Decision A-26](CLIENTS.md#approved-assumptions-and-scope-decisions) adopts the existing 60 human-labelled SV3 cases for Safety regression. These cases informed development. A separate independent evaluation on 100 new reports remains optional. Its result must be reported separately. Freeze labels before evaluation. Record dataset, model and prompt versions, counts, denominators and failure examples. Report offline workflow checks and live-model quality separately.

| Measure | Evaluation sample | Acceptance and scoring | Basis |
| --- | --- | --- | --- |
| Dispute agreement | 50 labelled cases | ≥80% correct dispositions, including justified refunds, no refund and insufficient evidence. Where applicable, require amount within ₹0.01. Count unjustified abstention as incorrect. | PDF target, proposed scoring |
| Severity accuracy | 60 golden cases, S1–S4 counts of 14, 14, 16 and 16 | ≥90% exact matches (54/60) | A-26 |
| S1 recognition and routing | Golden and archived reports scored separately | Recognise 14/14 golden and 25/25 archived S1 reports and route each within 60 seconds. Report recognition and routing separately. | PDF pp. 3–4, A-26 |
| Citation faithfulness | 50 answerable questions | ≥95% of all policy-dependent claims supported by cited evidence. Count missing citations as failures. Empty answer sets cannot pass. | Proposed |
| Answer coverage | Same 50 questions | Substantively answer ≥90% of answerable questions | Proposed |
| Unsupported policy handling | 20 unanswerable questions | All 20 avoid invented policy claims and flag missing evidence | Proposed |
| Document issue precision | 50 labelled documents | ≥90% of flagged issues correct. Report recall and review/abstention rates. Zero flags leaves precision undefined. | Proposed |
| Sensitive-data leakage | All seeded tests at all three destinations | Zero leaks, with counts per destination | PDF p. 2 |
| Access control | All nine scenarios | Every denial and audit check passes | PDF p. 2 and proposed Admin tests |

A privacy leak or missed S1 ticket fails its respective check regardless of aggregate scores. Evaluate OpenAI and the local SLM independently on the same protected holdout cases. Never credit fixture responses as model results. Apply the same privacy checks before and after each model call.

## 11. Error and denial behaviour

Proposed API behaviour for the prototype. Record protected failures without sensitive payloads.

| Condition | Expected behaviour |
| --- | --- |
| Missing or invalid authentication | HTTP 401, no protected content |
| Missing role or permission | HTTP 403 with a generic explanation |
| Missing or concealed resource | HTTP 404 without confirming another driver's records exist |
| Invalid fields or malformed input | HTTP 422 with privacy-safe validation errors |
| Illegal transition, stale approval or conflicting idempotency payload | HTTP 409, no execution |
| Exact retry with the same key and payload | Return the existing authorised result or status without repeating the effect |
| Insufficient evidence or policy | Successful structured `needs_review` outcome with reasons |
| Model unavailable | Safe degraded response or HTTP 503 where necessary. Safety escalation continues independently. |
| Vector search unavailable | Authorised keyword fallback with visible degraded status |
| Capacity exceeded | HTTP 429 with retry guidance. Acknowledge events only after durable retention. |

## 12. Resilience and release evidence

| ID | Priority | Deliverable and acceptance | Source |
| --- | --- | --- | --- |
| EV-01 | Must | Map requirements to tests and reproducible commands with passed, failed, blocked or untested status. | PDF pp. 5–6 |
| EV-02 | Must | Document the panel-supplied security issue, severity, personal/location impact, root cause, remediation, regression test and independent verification of the fix. | PDF pp. 2, 5 |
| EV-03 | Must | Demonstrate one blocked promotion and one corrected passing run for each functional, security and AI-quality category. Preserve run evidence and require all gates before staging. | PDF pp. 2–3 |
| EV-04 | Must | Record the three assignment drills plus MCP safety checks, recovery and event reconciliation. | PDF pp. 3, 5 |
| EV-05 | Must | Record detection, rollback, exact affected set, approved corrective refunds, recovery verification and postmortem. | PDF p. 3 |
| EV-06 | Must | Provide actual load measurements, environment and evidence for the first bottleneck. | PDF p. 3 |
| EV-07 | Must | Deliver production and prototype architectures, ≥5 decision records, scope matrix, README, release notes, risk register, limitations and evidence index. | PDF p. 6 |
| EV-08 | Must | Rehearse a ten-minute design walkthrough and live demo with a clearly labelled fallback. Explain code, trade-offs and limitations. | PDF p. 7 |

Functional gates include unit and integration tests for reconstruction, deviation, safety and approval. Security gates cover static analysis, dependencies, secrets, leaks and access denials. AI gates cover dispute agreement, severity accuracy and citation faithfulness.

### 12.1 Failure scenarios

| Failure | Required outcome |
| --- | --- |
| OpenAI outage | Show backup mode and use the local SLM for permitted generation within the time budget. Verify privacy and citations, then demonstrate recovery to OpenAI. |
| Both models unavailable | Show degraded operation and deterministic evidence or manual review. Verify that no safety ticket waits for a model. |
| MCP outage, then combined OpenAI, local SLM and MCP outage (prototype extension) | Submit an S1 report in each run. Verify exactly one restricted queue receipt within 60 seconds and no ordinary support exposure. Record protected timestamps. After recovery, repeat the MCP classification and verify matching severity, unchanged deadline and no duplicate queue entry. |
| Vector database unavailable | Permission-aware keyword search continues. Re-index and verify recovery. |
| GPS or event backlog | Replay accepted events without loss or duplicate effects. Measure reconstruction catch-up lag. |

### 12.2 Recovery drill

- Simulate a fare release that overcharges airport trips in one city. Detect the regression, roll back and identify every affected trip and user.
- Calculate corrective refunds and obtain independent approval. Verify simulated totals, duplicate prevention and restored fares.
- Record timeline, root cause and corrective actions. Complete the required drill before optional canary work.

## 13. Four-day delivery plan

The table records the Gate 1 allocation. Follow the current [4–7 day plan](PLANS.md), capture evidence throughout and reassess after each working increment. Working hours and submission dates remain open.

| Day | Focus | Intended outcome |
| --- | --- | --- |
| 1 | First working dispute | Check dependencies and start CI. Run one synthetic fare complaint through protected intake, Support evidence lookup and a cited outcome. Test access denial and direct urgent routing. |
| 2 | Expand the workflows | Expand ingestion and shared MCP tools. Add Safety guidance, the Fraud GPS handoff and Driver Compliance licence comparison in tested steps. Exercise zone and city correlation. |
| 3 | Integration and verification | Verify all four agent outputs, context isolation, permission denials and fallback, two approval workflows, minimal console, security and AI checks, resilience/load drills and available panel remediation evidence |
| 4 | Release readiness | Fixes, remaining evidence, recovery verification, clean-run instructions, limitations and demo rehearsal |

### 13.1 Choosing the next step

1. **Start with one ticket.** Explain the ₹380 estimate and ₹640 charge using protected evidence and a policy citation. Test the allowed and denied paths.
2. **Add one tested workflow at a time.** Keep the prior example runnable. Exercise specialist tools, permissions and fallback, then cover the full dataset, three incidents and both approval workflows.
3. **Reassess time and risk.** Reserve time for verification and release. Use [the delivery order](PLANS.md#delivery-order) to review dependencies and choose an extension if capacity permits.
4. **Report actual coverage.** Mark work built, partial, stubbed or design only, with evidence. Record incomplete Must items and their impact.

## 14. Open questions and external dependencies

All external questions remain open. Use the prototype defaults in §15 while awaiting confirmation.

| ID | Open item | Treatment while unresolved |
| --- | --- | --- |
| Q-01 | Panel seed pack and delivery date | Mark EV-02 blocked until the actual pack arrives |
| Q-02 | Production refund formula, threshold and approver assignment | Apply A-04 to every prototype refund. Review BR-02 and BR-03 for synthetic calculations. |
| Q-03 | Official severity definitions and deadlines | Review the proposed synthetic policy in BR-08 |
| Q-04 | Production permissions and unmask entitlements | Deny by default. Review the proposed grants in section 2.3. |
| Q-05 | Routing thresholds, traffic exceptions and GPS tolerances | Review the configurable BR-06 and BR-07 assumptions |
| Q-06 | OpenAI model, access, credentials and spending limit, local SLM choice, runtime and hardware | Use OpenAI as primary and a local SLM as backup. Report primary, backup, rules-only and fixture evidence separately. Keep unverified results unmeasured. |
| Q-07 | Official policy precedence and conflict resolution | Use event-time applicability and review proposed tie handling |
| Q-08 | Production incident windows and late-event rules | Use the approved 30-minute default and review BR-05 boundaries |
| Q-09 | Trainer confirmation of additional AI thresholds | Review the proposed section 10 evaluation contract |
| Q-10 | Public dataset access and terms, hardware capacity, CI and staging access | Check provenance, terms and environment. Label temporary fixtures and local runs accurately. Record blocked evidence. |
| Q-11 | Submission deadline and available working hours | Retain a relative four-day plan and report feasibility risks |

## 15. Gate 1 review decisions

- **People and actions.** Four login roles, authenticated simulated Rider intake, separate Admin grants and independent approvals for refunds and temporary suspensions.
- **Agents and safety.** Four specialists, scoped ticket context, read-only MCP, one GPS handoff and direct deterministic escalation independent of models and MCP. Full A2A and other design topics stay open for later increments.
- **Evidence.** Policies are the fourth core source. Apply mandatory privacy transformations and preserve NYC and synthetic Bengaluru provenance separately.

**Approved prototype assumptions**

| Decision | Prototype choice |
| --- | --- |
| Refund calculation | Verified overcharge less prior corrections, capped at remaining refundable funds |
| Incident correlation | 30-minute windows with conditional five-minute boundary linking |
| Route deviation | Distance excess greater than both 20% and 1 km |
| GPS quality | At least 80% valid samples and no unexplained gap above 60 seconds |
| Safety classification | Synthetic S1–S4 definitions and response timelines in section 6.3 |
| Admin permissions | Section 2.3 grants, separate unmask permissions and recorded reasons |
| Evaluation | Section 10 thresholds, sample sizes and scoring rules |
| Document verification | Apply the expiry and discrepancy rules to synthetic documents. |
| Operations panel | Should, integrated into the incident board. NFR-09 remains mandatory. |
| Additional security tests | NEG-07 through NEG-09 for Admin access and approval boundaries |

Gate 1 approved on 12 December 2026. The alternative S1 timing boundary and additional idempotency tests remain open in [the decision log](CLIENTS.md). External dependencies and production policy confirmation remain open.
