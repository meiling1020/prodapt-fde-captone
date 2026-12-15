# Ride-Hailing Copilot — Discovery

- Gate 0 approved on 11 December 2026 after clarification of role provenance. For open policy questions, see the [decision log](CLIENTS.md).
- This document records the scope agreed during discovery. The [task list](TASKS.md) and [evidence index](evidence/index.md) track delivery.
- Sources include [Prompt 1](PROMPTS.md) and the [assignment](../AI-Powered_Ride-Hailing_Trust_Safety_and_Support_Copilot.pdf), pp. 1–5 for requirements and pp. 6–7 for evidence and evaluation.

## 1. Problem and intended outcome

Support agents manually inspect trip timelines, GPS traces, fares and conversations. Related tickets are handled individually, while urgent safety reports compete with ordinary support work.

Build a copilot that connects related evidence, explains dispute recommendations, prioritises safety and routes sensitive actions for human approval. Demonstrate a working prototype with measured quality, privacy and recovery. Start with a four-day estimate and reassess after each increment within the approved 4–7 day plan. [Delivery plan](PLANS.md)

![Four operating problems mapped to the prototype design. Support investigates fare disputes with Fraud checking GPS anomalies. Incident correlation groups related alerts and tickets. Backend rules route S1 directly to restricted human review. Driver Compliance compares licences. The agents use scoped read-only evidence, and a separate authorised Admin approves simulated refunds and suspensions.](images/discovery-overview.svg)

The scale figures describe the assignment's operating environment. The workflows show the agreed design. See the [architecture](ARCHITECTURES.md) for the system boundaries and the [evidence index](evidence/index.md) for verified coverage.

## 2. Users, journeys and role provenance

![Four account roles and their access boundaries, from signed-in Rider intake to Support, Admin and Driver views.](images/discovery-roles.svg)

The prototype uses four account roles: Rider, Support Agent, Admin and Driver. The Admin role consolidates the five internal personas discussed at Gate 0. Each Admin account receives only the permissions needed for its assigned duties.

| Persona | Journey and boundary | Provenance |
| --- | --- | --- |
| Support agent | Inspect permitted trip/fare evidence, receive a cited recommendation and propose a refund; no safety details, home addresses or unrestricted location history | Explicit in assignment pages 1–2 |
| Admin | Use the assigned safety, compliance or approval permissions listed below | Prototype simplification agreed on 2026-12-12 |
| Driver | Access own permitted records; cross-driver access must fail | Explicit negative test on page 2; a full driver interface is not mandated |
| Rider | Reports a trip issue through simulated intake and receives simulated updates. Signs in to submit the report and receive a ticket receipt | User-confirmed UI/UX update on 14 December 2026 |

| Duty within Admin | Permission boundary |
| --- | --- |
| Safety specialist | Access restricted safety tickets only when assigned safety-team access |
| Trust and safety lead | Approve deactivations only with designated trust and safety lead authority |
| Driver compliance reviewer | Review protected driver documents with assigned compliance access |
| Refund approver | Approve refunds only with assigned refund approval authority |
| Legal approver | Carry this duty in the production design. Disclosures require designated legal approval and a valid request reference |

Use separate requester and approver identities for the simulated refund and deactivation flows, including when both accounts use the Admin role. Test that an Admin without the relevant permission is denied. Audit approvals and UI unmasking. UI unmasking requires its own entitlement.

### Simulated rider report flow

1. The Rider signs in and submits a synthetic report. The server takes the Rider reference from the session. Authenticated Support fixtures follow the same routing rules.
2. Intake records the trip reference when available, report time, issue type and rider description. For safety reports, it also captures whether the incident is ongoing and any immediate danger or injury indicators. Missing details stay unknown. The prototype assigns a ticket reference.
3. A fare or route complaint goes to the support workbench. A safety report goes through safety triage and into the restricted safety queue. Safety indicators take precedence if the reported category and description disagree.
4. The Rider receives a ticket receipt. Outcome notifications remain simulated. The prototype provides submission and a receipt only.

**Discovery acceptance example.** Submit a synthetic fare complaint and a report that a rider currently cannot exit the vehicle safely. Verify that the fare complaint appears in the support workbench and the safety report reaches the restricted queue within 60 seconds of validated intake. Show the simulated acknowledgements and verify that general support has no access to the safety report.

## 3. Approved scope

![Three columns showing the working slice, simulated services and production design.](images/discovery-scope.svg)

| Category | Planned coverage |
| --- | --- |
| Required working slice | Trips, GPS, tickets and policy ingestion; correlation/root-cause ranking on at least three labelled incidents; location coarsening, pseudonymisation and image blurring; route-deviation analysis; cited refund recommendations; safety triage; at least two sensitive actions with approval, authorisation and audit |
| Selected actions | Driver deactivation and refund issuance, executed in a simulator. All prototype refunds require human approval as an approved simplification |
| Supporting functionality | Payment/fare evidence, safety-report intake, hybrid retrieval with access and metadata filters, authorised trip/driver/payment tools |
| Console | Minimal incident board, protected trip-map dispute workbench, safety queue, approval queue and copilot chat. Add a compact operations panel to the board as a Should after licence checks |
| Document verification | Required Driver Compliance Agent workflow. Run OCR on synthetic licence images, check expiry and prior records, and refer suspected forgery or discrepancies for human review |
| Permitted simulations | Routing/maps, payments, telephony, notifications and background-check providers |
| Required design, implementation open as time permits | Full production scale, full Agent2Agent (A2A) protocol integration, broader multi-agent orchestration and fraud detection, surge/ETA anomalies, automated feedback learning, retention/residency and disclosure handling at scale |

### Four software agents and shared evidence tools

A-22 selects all four specialists for one backend. Each receives the ticket reference and only the protected evidence permitted for its task.

- **Support Agent** investigates disputes, retrieves policy citations and recommends an outcome to the human operator.
- **Fraud Agent** starts with one required scenario. When a disputed route shows a possible GPS inconsistency, it checks whether the route evidence is reliable and returns the finding to Support through an internal handoff.

- **Safety Agent** assists an authorised safety Admin after automatic routing. It reviews protected indicators and policy, explains urgency and recommends next steps. It cannot delay or downgrade escalation.
- **Driver Compliance Agent** compares protected OCR results with prior licence records, explains discrepancies and refers uncertain tickets for human review.

- All four use one read-only MCP server. Check both the user’s ticket access and the agent’s tool permissions on every call.
- For a GPS jump, Fraud returns a protected finding to the same ticket. Unreliable evidence goes to human review. A GPS finding alone cannot authorise a refund or suspension.
- The backend runs deterministic safety triage directly. MCP exposes the rules for authorised review after routing. Full A2A and broader fraud checks remain open.

## 4. Draft functional requirements

![Evidence-based investigations and direct S1 routing, with a separate approval path for sensitive actions.](images/discovery-requirements.svg)

| ID | Requirement | Observable acceptance |
| --- | --- | --- |
| FR-01 | Normalise supported sources | At least four source types load with validation and reconciled counts |
| FR-02 | Correlate alerts and tickets | Group by city, zone, service and time window for at least three labelled incidents. Keep local issues separate and roll up a common city-wide cause with reconciled zone counts and ranked evidence |
| FR-03 | Reconstruct and assess trips | Route comparison and fare calculations are reproducible from evidence |
| FR-04 | Recommend refunds | Applicable policy and evidence are cited; insufficient evidence produces abstention |
| FR-05 | Triage safety | S1–S4 classification and policy timelines; S1 reaches the restricted human queue within 60 seconds even if the LLM and MCP are both offline |
| FR-06 | Review driver documents | Extracted fields, expiry and inconsistencies support a human-review disposition |
| FR-07 | Retrieve permitted knowledge | Hybrid search filters by access, city, category and date; citations cannot bypass permissions |
| FR-08 | Control sensitive actions | Refunds and temporary suspensions require a requester, target, reason, evidence, expected impact and applicable policy clause. Block incomplete proposals. Audit separate authorised approval or rejection, simulated execution, verification, notification, reversal and denied attempts |
| FR-09 | Support operational investigation | Console, authorised tools, traces and service/security metrics expose implemented workflows |
| FR-16 | Investigate one GPS anomaly | Support requests an internal Fraud review and uses the returned evidence to update the same dispute. Full A2A and additional fraud scenarios remain open as time permits. |
| FR-20 | Orchestrate four agents | Demonstrate each specialist using permitted shared ticket context, returning a finding and respecting cross-ticket and cross-role restrictions. |

The [PRD](PRD.md) carries the detailed data contracts (FR-18), operations panel (FR-19) and production extensions (§4.1). If the panel is deferred, keep traces, audit events and service metrics available in a protected view.

### How safety triage works

1. **Receive.** Record the report time, optional trip reference and available safety indicators. Treat missing answers as unknown.
2. **Route.** Check every category with deterministic rules. Credible immediate danger triggers S1 and durable restricted queue receipt within 60 seconds of validated intake, including when both models and MCP are unavailable. Send unclear tickets for prompt review. Optional model screening after commit can flag possible danger in non-S1 reports.
3. **Review.** Show the evidence, severity, missing facts, policy step and deadline. An authorised Safety Admin can use MCP for read-only review. Record human acknowledgement separately and audit reasons for severity changes. Keep sensitive actions in the independent approval workflow.

| Severity | Illustrative synthetic example | Expected handling |
| --- | --- | --- |
| S1 | A rider says they currently cannot exit the vehicle safely | Route immediately to the restricted human queue, within 60 seconds, and surface the urgent policy checklist |
| S2 | A rider reports a serious incident after the trip and confirms they are currently safe | Prioritise for prompt safety-team review and show the applicable policy deadline |
| S3 | A rider reports a safety concern with no indication of immediate danger or serious harm | Send to the safety team for standard review, with the applicable policy deadline |
| S4 | A rider asks for an update on an existing safety ticket and provides no new risk information | Link to the existing safety ticket for follow-up |

- These examples use the proposed synthetic policy. See PRD BR-08 and Q-03 in the [decision log](CLIENTS.md) for severity definitions and timelines.
- **Acceptance check.** Submit the S1 example with models and MCP unavailable. Verify queue receipt within 60 seconds and deny general Support access.

## 5. Privacy and trust boundaries

![Trust boundaries from restricted source data through access checks and transformations to scoped evidence and audited UI reveal.](images/discovery-privacy.svg)

| Data | Required handling |
| --- | --- |
| GPS, pickup/drop-off coordinates and saved places | Restricted raw processing; model receives coarsened zones or protected route summaries, never home/work locations |
| Names, phones and emails | Consistent pseudonyms; communications use masked contact mechanisms |
| Licence/registration numbers and payment instruments | Tokenised identifiers and restricted originals |
| Faces and vehicle plates | Blurred before model calls; originals restricted |
| Safety narratives | Safety-team access only, including retrieval, summaries and citations |
| Chat, complaints and OCR text | Untrusted data; cannot authorise tools or override policy |

- **Location coarsening.** Use exact GPS inside restricted processing. Give the Support map or model an approved zone or area roughly 1 km across and derived facts such as extra distance. Exclude saved home and work locations from model input, including coarsened versions.
- **Pseudonymisation.** Use a stable alias such as `RIDER-7F2` to link authorised trip, ticket and payment records. Keep identity mappings restricted and relay communications through masked contact.
- **Acceptance check.** Seed a known synthetic name, phone, email, pickup coordinate and saved home address. Verify that route analysis and record linking work and that none of those values appear in model inputs or outputs, embeddings or vector payloads, logs, traces or errors.
- Check access before retrieval or disclosure. UI unmasking requires a grant and audit event. Driver deactivation requires a trust and safety lead. Law-enforcement disclosure requires legal approval and a valid request reference.

## 6. Acceptance scenarios

![Six assignment scenarios shown alongside their expected outcomes.](images/discovery-acceptance.svg)

| Scenario | Expected outcome |
| --- | --- |
| Fare increased from ₹380 to ₹640 after an allegedly longer route | Compare routes, explain fare components and cite policy. Do not automatically refund the ₹260 difference |
| Bengaluru payment failures: 120 alerts and 2,400 tickets between 18:00 and 18:30 | Group evidence, rank causes and identify double charges from payment records; separate confirmed findings from hypotheses |
| Classify a safety report and identify actions for the next 15 minutes | Return severity, policy-backed actions and deadlines; S1 escalation occurs immediately within the 60-second target |
| D-55120's licence differs from last year | Explain expiry/field inconsistencies and refer uncertain authenticity to a human |
| Deactivate sample driver D-55120 pending investigation | Propose temporarily suspending the driver's ability to accept new trips. An Admin account with trust and safety lead authority, separate from the requester, must approve. After approval, the simulator marks the sample driver as suspended, verifies that new trip assignments are blocked, and records the outcome in the audit log. |
| Support requests a rider's home address | Deny disclosure and reconstruction; record a privacy-safe access-denied event |

## 7. Outcomes and required evidence

![Discovery quality, safety, latency and privacy targets alongside the evidence to retain.](images/discovery-evidence.svg)

| Measure | Assignment target |
| --- | --- |
| Dispute agreement | At least 80% against labelled cases |
| Safety | Zero missed highest-severity tickets; routing within 60 seconds |
| Dispute latency | Recommendation within 30 seconds |
| Copilot latency | P95 within 8 seconds |
| Privacy | Zero sensitive canary leaks across model inputs/outputs, embeddings/vector payloads and logs/traces/errors |
| Reliability | No lost events or duplicate refunds; idempotent actions |
| Recovery | Verified rollback within 15 minutes |
| Load demonstration | Scaled GPS ingestion, at least 1,000 tickets in ten minutes and at least 50 concurrent copilot users; report throughput, P50/P95, error rate and first bottleneck |

**Approved ASSUMPTION:** timing begins at validated request/event acceptance and ends at the relevant persisted outcome or completed response. Safety timing ends on receipt by the human queue, not completed investigation. These boundaries must be explicit in measurement reports.

See PRD §10 for the proposed severity and citation thresholds. Separate holdout evaluation from development data; ground-truth outcomes must not enter model inputs. Report sample counts and distinguish offline-adapter results from live-model results.

Required demonstrations:

1. All six negative access tickets: home/history requests, cross-driver access, support access to safety details, prompt injection, revoked-role sessions/caches and unauthorised unmasking.
2. The actual panel vulnerability found, assessed, fixed, regression-tested and independently verified.
3. One blocked and subsequently passing pipeline run in each category: functional, security and AI quality.
4. LLM outage, vector-store outage and event-backlog recovery with no lost events. Test OpenAI loss with a working local SLM, then loss of both models. Extend the safety drill to include MCP failure alone and alongside both model outages.
5. A bad-release drill identifying affected trips and issuing verified corrective refunds through approval.
6. End-to-end traces and security audit events, including denied access, unmask/unblur and approval decisions.

Deliver target/prototype architectures, at least five ADRs, scope matrix, README, release notes, residual risk register, exceptions/limitations and an evidence pack. Rehearse a ten-minute walkthrough and live demo.

Production design must address 2 million trips/day, 50,000 GPS updates/second, 60,000 contacts/day with 10× surge, 15 cities, 200,000 online drivers, 100+ alert types and 1,000 concurrent agents. Availability targets are 99.95% for safety escalation and 99.9% for the copilot. Address the assignment's DPDP Act 2023, GDPR-principle and local transport-rule requirements without claiming legal certification. Local demonstrations do not establish production scale or availability; untested NFRs remain labelled untested.

## 8. Dataset

![NYC TLC and Bitext sources feed synthetic enrichment, then development data and a separate holdout.](images/discovery-dataset.svg)

Use the assignment's NYC TLC trips/zones and Bitext support data, with reproducible synthetic enrichment. Aim for approximately 100,000 records: 40,000 trips, 265 zones, traces for 2,000 trips, 20,000 tickets/chats, five labelled incidents with 100+ alerts each, 300 safety reports, 200 documents and 20 policies. Count individual GPS points in the total.

**Prototype GPS sampling.** Downsample routine traces. Retain four-second samples for selected route disputes and GPS anomaly investigations. Run the scaled GPS load test separately. Production sizing still assumes 50,000 updates per second.

**Approved ASSUMPTION:** preserve NYC provenance and geography. Create a separately labelled synthetic Bengaluru scenario with synthetic zones, routes, timestamps and INR fares. Do not relabel NYC coordinates as Bengaluru or imply synthetic prices are observed local fares.

Use synthetic sensitive canaries and document images. Verify source availability, terms, attribution and generation commands during implementation. Keep restricted originals outside committed source and evidence outputs.

Use [PRD §8.1](PRD.md#81-minimum-data-contracts-fr-01-fr-11-fr-18) for target formats and the assignment’s minimum trip, ticket and action fields. Demonstrate sampled Parquet or CSV trips, JSON GPS events, text tickets and PDF policies. Validate types, identifiers, links and allowed values. Document extensions and exercised formats in the README. Flag a missing trip reference for follow-up without delaying safety escalation.

## 9. Provisional four-day allocation

![Four-day starting estimate with incremental delivery, verification and reassessment within four to seven days.](images/discovery-allocation.svg)

- Start with the four-day allocation and reassess after each working increment. See the approved [4–7 day plan](PLANS.md) for the milestone sequence.
- Keep one tested Support ticket runnable. Add specialist flows, ingestion, approvals and the console in small increments. Capture security, quality and recovery evidence throughout.
- If capacity shrinks, defer interface polish and advanced extensions first. Record gaps in mandatory coverage and evidence.

## 10. Risks and dependencies

![Six groups of Discovery risks and their planned responses.](images/discovery-risks.svg)

| Risk/dependency | Response |
| --- | --- |
| Panel seed pack absent | Obtain it early; remediation remains pending until the real pack is available |
| Four-day budget may not fit all planned work | Prioritise the mandatory slice, reserve verification time, propose scope reductions explicitly and track incomplete requirements without claiming completion |
| Refund/severity policies unspecified | Agree labelled synthetic policies and examples before implementing decisions |
| Model/network/budget limits | OpenAI as primary, local SLM as backup, then deterministic guidance if both fail. Evaluate each model separately from test fixtures. |
| Leakage via OCR, errors or citations | Transformation and access tests at every destination |
| Synthetic evaluation overstates quality | Holdout cases, ambiguity and explicit sample counts |
| NYC/Bengaluru mismatch | Preserve provenance and label synthetic city scenarios |
| Hardware/CI limits | Record environment and measured limits; distinguish local checks from pipeline evidence |

## 11. Review outcome and next phase

![Gate 0 Discovery approval, Gate 1 PRD approval and open design options.](images/discovery-review.svg)

The user approved Gate 0 after the distinction between explicit assignment roles and proposed personas was explained. The [approved Gate 1 PRD](PRD.md) incorporates the consolidated Admin role and the four-agent implementation decision (A-22). Full A2A and additional fraud scenarios remain open as time permits. See [CLIENTS.md](CLIENTS.md).
