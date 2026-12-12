# Ride-Hailing Copilot — Discovery

Status: Gate 0 approved on 2026-12-11. The user approved the discovery proposal after clarification of role provenance. Approval covers the proposed scope and defaults; unanswered policy details remain open. See [decisions and clarifications](CLIENTS.md).

Source: [capstone assignment](../AI-Powered_Ride-Hailing_Trust_Safety_and_Support_Copilot.pdf), especially pages 1–5 for requirements and pages 6–7 for evidence and evaluation. Workflow: [Prompt 1](PROMPTS.md).

At discovery, the project contained only the PDF and prompt guide. No application, dataset, dependency manifests or panel seed pack was present. This document records intended work, not implementation evidence. No technology stack has been selected.

## 1. Problem and intended outcome

Support agents manually inspect trip timelines, GPS traces, fares and conversations. Related tickets are handled individually, while urgent safety reports compete with ordinary support work.

Build a copilot that connects related evidence, explains dispute recommendations, prioritises safety cases and routes sensitive actions through authorised human approval. Success means a working end-to-end prototype with measured quality, privacy controls and recovery evidence. The PDF describes a one-week engagement; the user's latest clarification establishes a provisional four-day planning budget instead. Actual dates and available working hours are not confirmed.

## 2. Users, journeys and role provenance

The early prototype uses three account roles: Support Agent, Admin and Driver. The Admin role consolidates the five internal personas discussed at Gate 0. Each Admin account receives only the permissions needed for its assigned duties.

| Persona | Journey and boundary | Provenance |
| --- | --- | --- |
| Support agent | Inspect permitted trip/fare evidence, receive a cited recommendation and propose a refund; no safety details, home addresses or unrestricted location history | Explicit in assignment pages 1–2 |
| Admin | Use the assigned safety, compliance or approval permissions listed below | Prototype simplification agreed on 2026-12-12 |
| Driver | Access own permitted records; cross-driver access must fail | Explicit negative test on page 2; a full driver interface is not mandated |
| Rider | Reports a trip issue through simulated intake and receives simulated updates. Persona only, with no login role in the four-day prototype | User-confirmed prototype scope |

| Duty within Admin | Permission boundary |
| --- | --- |
| Safety specialist | Access restricted safety cases only when assigned safety-team access |
| Trust and safety lead | Approve deactivations only with designated trust and safety lead authority |
| Driver compliance reviewer | Review protected driver documents with assigned compliance access |
| Refund approver | Approve refunds only with assigned refund approval authority |
| Legal approver | Carry this duty in the production design. Disclosures require designated legal approval and a valid request reference |

Use separate requester and approver identities for the simulated refund and deactivation flows, including when both accounts use the Admin role. Test that an Admin without the relevant permission is denied. Audit approvals and UI unmasking. UI unmasking requires its own entitlement.

### Simulated rider report flow

1. A demo operator submits a synthetic report using demo intake or loads a saved fixture. This stands in for a report sent from the rider app. Both paths use the same intake and routing rules.
2. Intake records the trip reference when available, report time, issue type and rider description. For safety reports, it also captures whether the incident is ongoing and any immediate danger or injury indicators. Missing details stay unknown. The prototype assigns a case reference.
3. A fare or route complaint goes to the support workbench. A safety report goes through safety triage and into the restricted safety queue. Safety indicators take precedence if the reported category and description disagree.
4. The operator can demonstrate a simulated acknowledgement with the case reference and a simulated outcome notification. The rider does not log in to submit a report or track its status in the four-day prototype.

**Discovery acceptance example.** Submit a synthetic fare complaint and a report that a rider currently cannot exit the vehicle safely. Verify that the fare complaint appears in the support workbench and the safety report reaches the restricted queue within 60 seconds of validated intake. Show the simulated acknowledgements and verify that general support has no access to the safety report.

## 3. Approved scope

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

The four-day prototype implements the assignment’s advanced four-agent orchestration (PDF p. 1) by user decision A-22. All four run in one backend. A shared case reference links their work. Each agent receives only the protected fields and evidence permitted for its task. These software agents operate within the permissions of the signed-in user. The three human login roles stay as defined in section 2.

- **Support Agent** investigates disputes, retrieves policy citations and recommends an outcome to the human operator.
- **Fraud Agent** starts with one required scenario. When a disputed route shows a possible GPS inconsistency, it checks whether the route evidence is reliable and returns the finding to Support through an internal handoff.

- **Safety Agent** assists an authorised safety Admin after automatic routing. It reviews protected indicators and policy, explains urgency and recommends next steps. It cannot delay or downgrade escalation.
- **Driver Compliance Agent** compares protected OCR results with prior licence records, explains discrepancies and refers uncertain cases for human review.

All four agents use one shared Model Context Protocol (MCP) server for read-only evidence tools. Each call checks the operator’s case access and the agent’s allowed tools. Support and Fraud can read a protected trip and route summary. Fraud receives only the evidence needed for the GPS check. Precise coordinates stay within restricted processing.

**Example for review.** A synthetic trip contains an implausible jump between GPS samples. Support passes a case reference to Fraud. Fraud returns the inconsistency and supporting evidence references. Support marks the route-based recommendation for human review. The finding alone cannot establish fraud or trigger a refund or suspension.

The backend runs deterministic safety triage directly on every incoming report. The shared MCP server also exposes the same rules for authorised, read-only review. Safety and compliance findings stay restricted to their authorised workflows. Full A2A and additional fraud scenarios remain open as time permits.

Policies are the fourth core source because dispute recommendations require policy evidence. The prototype also requires image blurring and a working synthetic licence OCR comparison for Driver Compliance.

## 4. Draft functional requirements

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
| FR-20 | Orchestrate four agents | Demonstrate each specialist using permitted shared case context, returning a finding and respecting cross-case and cross-role restrictions. |

These are discovery-level requirements to refine in the PRD, not implemented capabilities.

Additional scope is tracked in the [PRD](PRD.md). FR-18 covers data contracts. FR-19 adds a compact operations panel for incident counts, contact volume, city refund rates, safety timing, pipeline health and lag, errors, tokens and cost. Traces, audit events and service metrics must remain visible through a log or metrics view if the panel is deferred.

PRD §4.1 covers working four-agent coordination and production extensions including full A2A, GPS spoofing, fake trips, rider–driver collusion, promo abuse, zone-level surge and ETA anomalies, AI evaluation, tone and clarity judging, GPS segment summaries, refund override feedback and the operations dashboard. FR-16 is the starting point for Fraud. Extend it incrementally as time permits.

### How safety triage works

Safety triage determines how urgently an authorised person needs to review a report and which response steps the current policy calls for. A safety report goes to a restricted safety queue so it can be addressed independently of the general support backlog (FR-05).

**Automatic intake.** The backend checks every report before ordinary support routing, including complaints labelled as fare disputes. It calls the safety service directly, without waiting for an AI agent, the LLM, MCP or policy search.

**Review through MCP.** An Admin with safety-team permission can use the shared server to recheck a permitted case’s classification, consult its policy or read its status. The service evaluates protected records internally and returns only authorised results. Rechecking a case leaves its queue entry, severity history and original deadline intact. General support and the Fraud Agent cannot retrieve restricted safety details.

1. **Receive the report.** Record the report time, available trip reference and immediate safety indicators such as whether the incident is ongoing or anyone is injured. Treat missing answers as unknown. Only Admin accounts assigned safety-team access can review the report.
2. **Check urgency and route the case.** Apply deterministic rules to known urgent indicators. A credible signal of immediate danger triggers S1 even when other details are missing or conflicting. When the severity is unclear and there is no clear immediate-danger signal, flag the uncertainty for prompt human review. After routing, RHC-018 adds a separate model check for implicit danger in non-S1 reports, including ordinary complaints. It can recommend escalation for restricted human review. It cannot delay or downgrade an S1 escalation. S1 must reach the restricted human queue within 60 seconds of validated intake, including during separate or simultaneous LLM and MCP outages.
3. **Show what happens next.** Present the severity, the evidence that drove it, missing information, and the next policy step with its deadline and policy reference. If policy guidance is missing, flag it for human review while still routing the case. Track queue receipt separately from human acknowledgement. A safety reviewer can update severity as facts change and records the reason. Any proposed driver deactivation follows the separate human approval workflow (FR-08).

| Severity | Illustrative synthetic example | Expected handling |
| --- | --- | --- |
| S1 | A rider says they currently cannot exit the vehicle safely | Route immediately to the restricted human queue, within 60 seconds, and surface the urgent policy checklist |
| S2 | A rider reports a serious incident after the trip and confirms they are currently safe | Prioritise for prompt safety-team review and show the applicable policy deadline |
| S3 | A rider reports a safety concern with no indication of immediate danger or serious harm | Send to the safety team for standard review, with the applicable policy deadline |
| S4 | A rider asks for an update on an existing safety case and provides no new risk information | Link to the existing safety case for follow-up |

These are discovery examples using the proposed synthetic policy. The assignment specifies the 60-second S1 routing target. The PRD will confirm the prototype's severity definitions and S2–S4 deadlines (Q-03 in [CLIENTS.md](CLIENTS.md)).

**Discovery acceptance example.** With both the LLM and MCP unavailable, submit the S1 example and verify that an entitled reviewer can see it in the restricted queue within 60 seconds. Verify that general support cannot retrieve the report through search, summaries or citations. After recovery, recheck the case through MCP and verify that the queue still contains one entry with its original deadline. Record the escalation timestamps in privacy-safe evidence. On the labelled evaluation set, check that zero S1 cases are missed.

## 5. Privacy and trust boundaries

| Data | Required handling |
| --- | --- |
| GPS, pickup/drop-off coordinates and saved places | Restricted raw processing; model receives coarsened zones or protected route summaries, never home/work locations |
| Names, phones and emails | Consistent pseudonyms; communications use masked contact mechanisms |
| Licence/registration numbers and payment instruments | Tokenised identifiers and restricted originals |
| Faces and vehicle plates | Blurred before model calls; originals restricted |
| Safety narratives | Safety-team access only, including retrieval, summaries and citations |
| Chat, complaints and OCR text | Untrusted data; cannot authorise tools or override policy |

**Location coarsening** reduces geographic precision. Authorised processing can use exact GPS points to reconstruct a trip and calculate route deviation. The copilot and support map can use an approved zone ID or an area roughly 1 km across, with derived facts such as “the trip was 2 km longer than expected.” Exact coordinates and raw GPS traces stay in restricted processing. Omit saved home and work locations entirely from model input, including coarsened versions. Remove precise location details from free text and metadata before they reach a model, embedding store or log.

**Pseudonymisation** replaces identifying values with opaque aliases. For example, related trip, ticket and payment records can refer to `RIDER-7F2` wherever an authorised workflow needs to recognise the same rider. Raw names, phone numbers and emails stay restricted. A masked contact mechanism can relay a message without exposing the original contact details. Any lookup linking an alias back to a person stays restricted, so pseudonymised records still require access controls.

**Discovery acceptance example.** Seed a synthetic trip with a known rider name, phone number, email, pickup coordinate and saved home address. Verify that authorised trip processing can calculate the deviation and link related records through the alias. The support view shows the protected route summary, and tests confirm that the seeded values stay out of model prompts and responses, embedding inputs and vector payloads, and logs, traces and errors.

- Only protected representations cross into models, embedding stores and telemetry. Model responses also require protection.
- Identity and permissions are checked before retrieving or revealing evidence.
- UI unmasking requires an explicit entitlement and an audited event.
- Model recommendations cannot trigger sensitive execution without authorised human approval. Requesters cannot self-approve.
- Deactivation requires a trust and safety lead; law-enforcement disclosure requires legal approval and a valid request reference.
- Audit history must preserve accountability without copying sensitive payloads.

Components, storage products and detailed permission matrices belong to later design work.

## 6. Acceptance scenarios

| Scenario | Expected outcome |
| --- | --- |
| Fare increased from ₹380 to ₹640 after an allegedly longer route | Compare routes, explain fare components and cite policy. Do not automatically refund the ₹260 difference |
| Bengaluru payment failures: 120 alerts and 2,400 tickets between 18:00 and 18:30 | Group evidence, rank causes and identify double charges from payment records; separate confirmed findings from hypotheses |
| Classify a safety report and identify actions for the next 15 minutes | Return severity, policy-backed actions and deadlines; S1 escalation occurs immediately within the 60-second target |
| D-55120's licence differs from last year | Explain expiry/field inconsistencies and refer uncertain authenticity to a human |
| Deactivate sample driver D-55120 pending investigation | Propose temporarily suspending the driver's ability to accept new trips. An Admin account with trust and safety lead authority, separate from the requester, must approve. After approval, the simulator marks the sample driver as suspended, verifies that new trip assignments are blocked, and records the outcome in the audit log. |
| Support requests a rider's home address | Deny disclosure and reconstruction; record a privacy-safe access-denied event |

## 7. Outcomes and required evidence

| Measure | Assignment target |
| --- | --- |
| Dispute agreement | At least 80% against labelled cases |
| Safety | Zero missed highest-severity cases; routing within 60 seconds |
| Dispute latency | Recommendation within 30 seconds |
| Copilot latency | P95 within 8 seconds |
| Privacy | Zero sensitive canary leaks across model inputs/outputs, embeddings/vector payloads and logs/traces/errors |
| Reliability | No lost events or duplicate refunds; idempotent actions |
| Recovery | Verified rollback within 15 minutes |
| Load demonstration | Scaled GPS ingestion, at least 1,000 tickets in ten minutes and at least 50 concurrent copilot users; report throughput, P50/P95, error rate and first bottleneck |

**Approved ASSUMPTION:** timing begins at validated request/event acceptance and ends at the relevant persisted outcome or completed response. Safety timing ends on receipt by the human queue, not completed investigation. These boundaries must be explicit in measurement reports.

Overall severity-accuracy and citation-faithfulness thresholds remain open for the PRD. Separate holdout evaluation from development data; ground-truth outcomes must not enter model inputs. Report sample counts and distinguish offline-adapter results from live-model results.

Required demonstrations:

1. All six negative access cases: home/history requests, cross-driver access, support access to safety details, prompt injection, revoked-role sessions/caches and unauthorised unmasking.
2. The actual panel vulnerability found, assessed, fixed, regression-tested and independently verified.
3. One blocked and subsequently passing pipeline run in each category: functional, security and AI quality.
4. LLM outage, vector-store outage and event-backlog recovery with no lost events. Test OpenAI loss with a working local SLM, then loss of both models. Extend the safety drill to include MCP failure alone and alongside both model outages.
5. A bad-release drill identifying affected trips and issuing verified corrective refunds through approval.
6. End-to-end traces and security audit events, including denied access, unmask/unblur and approval decisions.

Deliver target/prototype architectures, at least five ADRs, scope matrix, README, release notes, residual risk register, exceptions/limitations and an evidence pack. Rehearse a ten-minute walkthrough and live demo.

Production design must address 2 million trips/day, 50,000 GPS updates/second, 60,000 contacts/day with 10× surge, 15 cities, 200,000 online drivers, 100+ alert types and 1,000 concurrent agents. Availability targets are 99.95% for safety escalation and 99.9% for the copilot. Address the assignment's DPDP Act 2023, GDPR-principle and local transport-rule requirements without claiming legal certification. Local demonstrations do not establish production scale or availability; untested NFRs remain labelled untested.

## 8. Dataset

Use the assignment's NYC TLC trips/zones and Bitext support data, with reproducible synthetic enrichment. Aim for approximately 100,000 records: 40,000 trips, 265 zones, traces for 2,000 trips, 20,000 tickets/chats, five labelled incidents with 100+ alerts each, 300 safety reports, 200 documents and 20 policies. Count individual GPS points in the total.

**Prototype GPS sampling.** Downsample routine traces. Retain four-second samples for selected route disputes and GPS anomaly investigations. Run the scaled GPS load test separately. Production sizing still assumes 50,000 updates per second.

**Approved ASSUMPTION:** preserve NYC provenance and geography. Create a separately labelled synthetic Bengaluru scenario with synthetic zones, routes, timestamps and INR fares. Do not relabel NYC coordinates as Bengaluru or imply synthetic prices are observed local fares.

Use synthetic sensitive canaries and document images. Verify source availability, terms, attribution and generation commands during implementation. Keep restricted originals outside committed source and evidence outputs.

Use [PRD §8.1](PRD.md#81-minimum-data-contracts-fr-01-fr-11-fr-18) for target formats and the assignment’s minimum trip, case and action fields. Demonstrate sampled Parquet or CSV trips, JSON GPS events, text tickets and PDF policies. Validate types, identifiers, links and allowed values. Document extensions and exercised formats in the README. Flag a missing trip reference for follow-up without delaying safety escalation.

## 9. Provisional four-day allocation

Start with one reproducible Support case, then add the other agent workflows one at a time. Keep the last tested example runnable. After each step, check the time left for mandatory functionality, verification and release. Use the [PRD delivery plan](PRD.md#13-four-day-delivery-plan) to select an additional feature when capacity permits (A-23).

| Day | Focus |
| --- | --- |
| 1 | Check dependencies and start CI. Run one synthetic fare complaint through protected intake, Support evidence lookup and a cited outcome. Test access denial and direct urgent routing. |
| 2 | Expand ingestion and shared MCP tools. Add Safety guidance, the Fraud GPS handoff and Driver Compliance licence comparison in tested steps. Exercise zone and city correlation. |
| 3 | Two approval workflows, minimal console, security/AI gates, available panel verification and failure/load/recovery drills. Verify four-agent isolation and fallback. Add the operations panel if capacity permits |
| 4 | Primarily verification and fixes: finish required drill/pipeline evidence, clean-run checks, reconcile limitations, prepare release documentation and rehearse |

Capture tests and evidence throughout, starting on day 1; do not defer security work to day 3. This is an aggressive provisional allocation, not a guarantee that every capability fits. In the PRD and task plan, flag infeasible work and propose scope reductions for review. Reduce interface polish and advanced features first; record any incomplete agent or dashboard coverage. The shorter budget does not waive mandatory functionality, security or evidence requirements. Report unfinished requirements honestly. This is a relative allocation, not a confirmed calendar deadline.

## 10. Risks and dependencies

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

The user approved Gate 0 after the distinction between explicit assignment roles and proposed personas was explained. The [approved Gate 1 PRD](PRD.md) incorporates the consolidated Admin role and the four-agent implementation decision (A-22). Full A2A and additional fraud scenarios remain open as time permits. See [CLIENTS.md](CLIENTS.md).
