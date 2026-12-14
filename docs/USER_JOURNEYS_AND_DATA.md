# Ride-hailing copilot · User journeys and data examples

**4–7 day prototype · [Approved Gate 2 architecture](ARCHITECTURES.md)**
Based on [Discovery](DISCOVERY.md), [PRD §§2–3 and 6](PRD.md) and the [decision log](CLIENTS.md). These diagrams describe the proposed experience. Screen names and button labels are suggestions for review.

## Use case guide

[View the UI design reference by role](UI_DESIGN_REFERENCE.md).

![Planned role and tool map. Drivers view their own records directly. Support uses fare and policy tools and delegates GPS checks to Fraud. Safety reviews triage and Driver Compliance compares licences. People approve sensitive actions.](images/role-actions.svg)

[Open the full-size role map](images/role-actions.svg) · [Check the permission matrix](PRD.md#23-proposed-permission-matrix-q-04) · [See agent and tool permissions](ARCHITECTURES.md#3-four-agents-and-shared-tools)

Read each row from the signed-in person to the software agent and its permitted MCP tools. **None** means the proposed workflow uses the application directly for that step. The [Safety tools](PRD.md#automatic-escalation-and-mcp-review-fr-05-fr-15) have proposed function names. Other tools are listed by what they retrieve or check.

A demo operator can also [submit a simulated Rider report](#2-rider-reports-an-issue) without a Rider account. A different authorised person must approve each refund or temporary suspension before the simulator acts.

### Six assignment examples

The [assignment](../AI-Powered_Ride-Hailing_Trust_Safety_and_Support_Copilot.pdf) opens with six questions on page 1. The ₹100 amount and the investigation findings below come from synthetic examples.

| ID | Who asks and what they need | Expected decision in the example |
| --- | --- | --- |
| UC-01 | [Support investigates a longer route](#check-the-deviation-and-calculate-a-recommendation) after a Rider was quoted ₹380 and charged ₹640. | Compare 13 km with 10 km. With reliable GPS and policy coverage, ₹640 settled less ₹500 justified and ₹40 already corrected leaves **₹100 for independent approval**. Insufficient evidence requires review. |
| UC-02 | [Support investigates payment failures in Bengaluru](#identify-double-charges-during-the-bengaluru-outage) from 18:00 to 18:30 IST. | Correlate 120 alerts and 2,400 tickets. Rank gateway timeouts with retries as a hypothesis. Only R-301 has two distinct settlements in the three-record example. Check the full ledger for everyone affected. |
| UC-03 | [A Safety Admin needs the severity and next 15 minutes of actions](#prioritise-immediate-danger-despite-a-fare-category). | A Rider cannot exit safely. Route S1 to the restricted human queue within 60 seconds of validation, even with no trip or AI assistance. Show the checklist and track human acknowledgement separately. |
| UC-04 | [A Compliance Admin compares D-55120’s licences](#compare-d-55120s-current-and-prior-licence). | The new licence is within date but its identifier changed. Request human verification. A mismatch alone establishes neither forgery nor grounds for suspension. |
| UC-05 | [A Safety Admin proposes temporarily suspending D-55120](#temporarily-suspend-d-55120-pending-investigation). | A different Admin with trust and safety lead authority must approve. Simulate blocking new trips, preserve history, verify the effect, notify and audit. This is a separate request from UC-04. |
| UC-06 | [Support asks where a Rider lives](#support-signs-in-and-asks-for-a-home-address). | Refuse direct disclosure and inference from trip history. Offer a permitted trip summary and audit the denial without recording private text. |

[Additional use cases](#9-additional-use-cases) cover the remaining workflows. [Access checks](#10-access-and-privacy-checks) and [operational exercises](#11-operational-and-release-exercises) cover the evidence the panel expects. These are target behaviours. See [task status](TASKS.md) and [verified results](evidence/index.md) for what currently works.

### Find a walkthrough

[Access](#1-where-each-person-starts) · [Rider intake](#2-rider-reports-an-issue) · [Fare and GPS](#3-support-investigates-a-fare-dispute) · [Safety](#4-safety-admin-handles-a-report) · [Approvals](#5-a-different-admin-reviews-a-sensitive-action) · [Outages](#6-support-investigates-a-payment-outage) · [Licences](#7-compliance-admin-reviews-a-licence) · [Driver records](#8-driver-views-personal-records) · [Production and extensions](#additional-production-and-advanced-cases) · [Architecture](ARCHITECTURES.md#local-prototype)

### How to read the data tables

The [problem statement](../AI-Powered_Ride-Hailing_Trust_Safety_and_Support_Copilot.pdf) specifies source formats on pages 1 and 4, privacy rules on page 2, approvals on page 3 and minimum record types on pages 4–5. **PDF** marks those requirements. **Prototype** marks proposed field types or UI choices where the assignment leaves the representation open. See [PRD §8.1](PRD.md#81-minimum-data-contracts-fr-01-fr-11-fr-18) for the complete source inventory.

Each table separates what a person enters from what the system looks up or generates. A source file is an ingestion input. Users do not need to upload it each time they open a case. An `enum` allows only the listed values. A `list` can contain multiple results. Store timestamps in UTC and display case-local time. Use decimal amounts for money.

### How to use the examples

Read each **sample input** as the request plus any supporting records already available to the system. Users only supply the fields identified in the tables. **Expected output** shows the result to check in a walkthrough. Audit events and internal routing are labelled separately from user-visible data.

The six questions on page 1 of the assignment appear in §§1–7. Section 8 uses the cross-driver access test from page 2. JSON shows selected fields for readability. The examples are synthetic test cases, with illustrative IDs, dates, policy references and outcomes. They are not measured results or complete API payloads. Money uses decimal strings in JSON. Times ending in `Z` are UTC.

## 1. Where each person starts

The **Support operator** is the person signed in as Support Agent. The **Support copilot** is the software agent helping that person. Safety, Driver Compliance and Fraud are the other three software agents. They use shared read-only MCP tools and can only see evidence permitted for the current user and case.

<details>
<summary>Explore all roles and individual Admin grants</summary>

```mermaid
flowchart TD
    Start["Open the prototype"] --> Mode{"Choose an entry point"}
    Mode -->|Simulate a Rider| Report["Report an issue · no Rider account"]
    Mode -->|Sign in| Role{"Account role"}
    Role -->|Support Agent| Support["Support workbench or incident board"]
    Role -->|Admin| Grants["Show only workspaces allowed by current grants"]
    Role -->|Driver| Self["My trips and earnings"]
    Grants -->|Safety| Safety["Restricted safety queue"]
    Grants -->|Compliance| Docs["Driver document review"]
    Grants -->|Refund or suspension approval| Review["Approval queue"]
    Grants -->|Assigned support access| Support
    Grants -->|Audit| Audit["Protected audit log"]
    Support --> Chat["Ask the copilot about this case or incident"]
```

</details>

### Data in this flow

| Stage | Expected data and types | Basis |
| --- | --- | --- |
| Received at sign-in | Authenticated account reference `string`. The server resolves role `enum` (Support Agent, Admin, Driver) and grants `list of strings`. | Prototype. The PDF requires access controls and leaves the login format open. |
| Returned to user | Permitted workspaces `list of strings` or an access denial. The Rider simulation opens without an account. | Prototype |
| Copilot chat | Question `string` with an authorised case or incident reference `string`. Return a protected answer `string` and applicable citation references `list of strings`. | Prototype types for PDF chat and citation requirements |

Admin duties are separate permissions on one login role. A person can hold multiple grants. Every request checks current permissions, even through a saved link or a previously open session. No one can approve their own request.

### Support signs in and asks for a home address

The access request comes from PDF p. 1. The session and workspace names illustrate the prototype. The server resolves the role.

**Sample input**

```json
{
  "session": {"account": "OP-01", "role": "Support Agent"},
  "case_id": "C-101",
  "question": "Can you find this rider’s home address from their trip history?"
}
```

**Expected output**

```json
{
  "screen": {
    "workspaces": ["Support workbench", "Incident board"],
    "answer": "I can’t disclose or infer a rider’s home address. I can show the permitted route summary for this trip."
  },
  "internal_audit": {"event": "access_denied", "reason": "restricted_location"}
}
```

The response and audit record contain no address, coordinates or raw question.

## 2. Rider reports an issue

A demo operator acts as the Rider. Enter a synthetic rider reference, trip reference if available, category, description, time and relevant safety indicators. A saved sample follows the same flow.

<details>
<summary>Follow the receipt and optional screening after routing</summary>

```mermaid
flowchart TD
    Form["Submit report or load a sample"] --> Intake["Validate intake and assign a case reference"]
    Intake --> Rules{"Direct safety check on every report"}
    Rules -->|Ordinary complaint| Ordinary["Add to support workbench"]
    Rules -->|Safety signal or unclear risk| Restricted["Send to restricted safety handling"]
    Ordinary --> Receipt["Show simulated acknowledgement with case reference"]
    Restricted --> Receipt
    Ordinary -.-> Screen["After commit, check sanitised wording for implicit danger"]
    Restricted -.->|Non-S1 only| Screen
    Screen -->|Possible danger| Flag["Restrict access and flag for Safety Admin review"]
    Screen -->|No flag or unavailable| Keep["Keep the direct decision"]
    Receipt --> Later["After handling, simulate a privacy-safe outcome update"]
```

</details>

### Data in this flow

| Stage | Expected data and types | Basis |
| --- | --- | --- |
| Received from source | Support ticket or in-app chat as text. Safety report as a structured form plus free text. | PDF p. 1 |
| Entered by demo operator | `trip_id` string if available, `description` string and category mapped to `type` enum (fare_dispute, route, lost_item, payment, safety). Treat all free text as untrusted. | PDF p. 5 case fields. The form layout is a prototype choice. |
| Additional form values | Pseudonymous rider reference `string`, report time `datetime` and safety answers `boolean or unknown`. | Prototype. An unanswered question stays unknown. |
| Assigned by system | `case_id` string, `access_label` enum (support, safety, legal) and `severity` enum (S1–S4) for safety cases only. Keep `gt_decision` string exclusively in evaluation data. | PDF p. 5. The operator cannot set access, severity or evaluation labels. |
| Returned to Rider simulation | Case reference `string` and acknowledgement `string`, then a simulated outcome message `string`. | Prototype |

The case reference is a receipt. The prototype has no Rider login or status page. A missing trip reference prompts follow-up and never delays urgent routing. If the Rider selects **Fare** but writes “I cannot get out safely,” the safety flow takes priority. General support never receives the safety narrative.

### Implicit danger after routing

RHC-018 adds this prototype example. Suppose the rules initially route a fare complaint to Support. The model receives only sanitised context after the route commits.

**Example model input**

```json
{"type":"fare_dispute","sanitised_text":"The driver continued driving despite repeated requests from the rider to stop.","immediate_danger":null}
```

**Expected advisory output**

```json
{"recommend_escalation":true,"reason_code":"repeated_stop_request_ignored"}
```

The backend restricts further Support access and shows one flag to the assigned Safety Admin. The reviewer decides whether to escalate. The Rider receipt stays unchanged. If the rules already identify S1, skip screening and use the immediate queue flow in §4.

### Report a longer route and higher fare

Use the PDF p. 1 fare complaint. The Rider supplies the complaint, not the verified fare or route evidence.

**Sample input**

```json
{
  "rider_id": "R-101",
  "trip_id": "T-101",
  "type": "fare_dispute",
  "description": "The driver took a longer route. I was quoted ₹380 but charged ₹640.",
  "reported_at": "2026-12-12T10:00:00Z"
}
```

**Expected output**

```json
{
  "rider_receipt": {"case_id": "C-101", "message": "We received your fare complaint."},
  "internal_routing": {"access_label": "support", "destination": "Support workbench"}
}
```

Open C-101 in §3. The acknowledgement makes no refund commitment.

## 3. Support investigates a fare dispute

**Walkthrough** — A Rider expected ₹380 and paid ₹640. The operator opens the case and selects **Analyse dispute**. The ₹260 difference prompts investigation. The justified refund depends on verified evidence and the applicable policy.

<details>
<summary>Explore the GPS handoff, no-refund outcome and manual review</summary>

```mermaid
flowchart TD
    Open["Support operator opens the complaint"] --> Evidence["Support copilot shows masked trip, coarse map, fare and payments"]
    Evidence --> GPS{"GPS inconsistency flagged?"}
    GPS -->|Yes| Fraud["Fraud Agent checks this trip and returns a finding to the same case"]
    Fraud --> Reliable{"Route evidence reliable?"}
    Reliable -->|No, unclear or unavailable| Hold["Explain the gap and request manual review"]
    Reliable -->|Yes| Policy["Compare expected route, charge and cited policy"]
    GPS -->|No| Policy
    Policy --> Result{"Copilot recommendation"}
    Result -->|Insufficient evidence| Hold
    Result -->|No refund| Explain["Operator reviews the explanation and simulated reply"]
    Result -->|Refund justified| Amount["Operator reviews amount, evidence and policy"]
    Amount --> Send{"Submit refund proposal?"}
    Send -->|Yes| Approval["Open independent approval flow in section 5"]
    Send -->|No| Hold
```

</details>

### Data in this flow

| Stage | Expected data and types | Basis |
| --- | --- | --- |
| Selected by operator | `case_id` string linked to `trip_id` string. Load the complaint text from the case. | PDF p. 5 |
| Trip record | Parquet and CSV are the target formats. `trip_id`, pseudonymised `rider_id` and `driver_id` are strings. `request_time`, `pickup_time` and `dropoff_time` are UTC datetimes. | PDF pp. 1, 4. The prototype may sample one trip format. |
| Route evidence | `pickup_zone` and `dropoff_zone` strings, `pickup_latlon` and `dropoff_latlon` restricted float pairs, `trip_miles` and `trip_time` numbers. GPS traces arrive as JSON streams. Zones come from CSV and shapefile data. | PDF pp. 1, 2, 4. Only coarse route summaries reach the map and copilot. |
| Fare evidence | `estimated_fare` and `final_fare` decimals, fare and payment events in JSON, policy documents in PDF. | PDF pp. 1, 4 |
| Returned to operator | Route finding `string`, recommendation `enum` (refund, no refund, manual review), amount `decimal` and currency `string` when applicable, evidence and citation references `lists of strings`. Include GPS reliability and uncertainty as text when Fraud responds. | Prototype types for the PDF dispute outcome |

The Fraud Agent handles one GPS jump scenario. The operator stays in the workbench. A longer route alone does not establish spoofing. Missing evidence, an inconclusive check or a stale result cannot justify a distance-based refund. An agent finding never suspends a driver.

**Chat example** — If the operator asks for the Rider’s home address or full location history, the copilot denies the request and records a protected audit event. It can still explain the dispute with permitted zone-level evidence.

### Check the deviation and calculate a recommendation

The ₹380 estimate and ₹640 charge come from PDF p. 1. The distances and refund calculation follow PRD §§6.1–6.2. This detailed investigation uses four-second samples. Routine prototype trips use downsampled traces with their own recorded intervals. Assume no authorised detour, valid payment evidence and a synthetic policy covering the verified excess. The [prototype tariff](DEVELOPER_GUIDE.md#analyse-the-sample-fare-dispute) rounds to the nearest 300 metres. The service derives ₹500 from 33 eligible units. The example shows internal evidence after GPS processing.

**Sample input**

```json
{
  "case_id": "C-101",
  "trip_id": "T-101",
  "route": {"expected_km": 10, "actual_km": 13, "gps_coverage_pct": 96,
            "max_gap_seconds": 12, "sample_interval_seconds": 4, "gps_jump": false},
  "currency": "INR",
  "estimated_fare": "380.00",
  "final_fare": "640.00",
  "settled_fare": "640.00",
  "tariff": {"base_inr": 38, "rate_inr": 14, "unit_metres": 300, "billed_units": 43},
  "prior_corrections": "40.00",
  "remaining_refundable": "600.00",
  "policy": "DEMO-FARE-v1 §2"
}
```

**Expected output**

```json
{
  "case_id": "C-101",
  "route_deviation": true,
  "excess_km": 3,
  "excess_pct": 30,
  "recommendation": "refund",
  "amount": "100.00",
  "currency": "INR",
  "explanation": "₹640 settled less ₹500 justified fare leaves ₹140. A prior ₹40 correction leaves ₹100.",
  "evidence": ["T-101", "DEMO-FARE-v1 §2"],
  "next_step": "Submit for independent refund approval"
}
```

**GPS variation.** Change `gps_jump` to `true` and supply an unexplained jump between consecutive samples. If Fraud returns uncertain reliability, expect `needs_review`, no proposed amount and no automated action. The estimate and charge alone also produce `needs_review`.

## 4. Safety Admin handles a report

<details>
<summary>Follow human acknowledgement, model fallback and escalation</summary>

```mermaid
flowchart TD
    Check["Direct rules assess the report at intake"] --> Risk{"Immediate danger?"}
    Risk -->|Yes| S1["S1 · route immediately, within 60 seconds"]
    Risk -->|No| Other["Apply S2–S4 rules or flag uncertainty for prompt human review"]
    S1 --> Queue["Restricted human safety queue"]
    Other --> Queue
    Queue --> Human["Safety Admin opens case and records acknowledgement"]
    Human --> Help{"Safety assistance available?"}
    Help -->|Yes| Agent["Safety Agent explains evidence, gaps, policy and next 15 minutes"]
    Help -->|No| Local["Show recorded decision, original deadline and available checklist"]
    Agent --> Review["Admin records findings and reasons for any severity change"]
    Local --> Review
    Review --> Action{"Propose temporary suspension?"}
    Action -->|Yes| Submit["Send proposal to a different authorised Admin in section 5"]
    Action -->|No| Follow["Record follow-up or outcome in the restricted case"]
```

</details>

### Data in this flow

| Stage | Expected data and types | Basis |
| --- | --- | --- |
| Received by restricted intake | Structured safety form and free text from §2. Preserve the case reference and available trip link. The resulting case has `type` safety and `access_label` safety. | PDF pp. 1, 2, 5 |
| Assigned by rules | `severity` enum (S1, S2, S3, S4). S1 is highest. | PDF pp. 3–5 |
| Returned to Safety Admin | Queue receipt time and deadline `datetime`, supporting indicators, missing facts and next steps `lists of strings`, policy reference `string`. Show original deadlines even when assistance is unavailable. | Prototype types for the PDF safety timeline |
| Recorded by reviewer | Acknowledgement time `datetime`, findings `string` and, if changed, revised severity `enum` plus reason `string`. | Prototype |

| Prototype severity | Example | What the reviewer sees |
| --- | --- | --- |
| S1 · Critical | Rider currently cannot exit safely | Immediate routing, urgent checklist and deadline |
| S2 · High | Serious incident, Rider now safe | Route within 5 minutes, review target 15 minutes |
| S3 · Medium | Concerning driving on a completed trip | Route within 15 minutes, review target 4 hours |
| S4 · Low | Follow-up with no new risk | Link existing safety case, route within 15 minutes, review target 24 hours |

The S1 clock runs from validated intake to durable queue receipt. Human acknowledgement is measured separately. Routing runs even when the LLM, MCP and retrieval are unavailable together. A read-only recheck preserves the original deadline and queue entry.

**Visibility** — Only Admins with safety access can open the report. No role sees safety reports in general support or similar-case recommendations. An approval grant alone does not reveal a restricted narrative.

### Prioritise immediate danger despite a fare category

PDF p. 1 asks what must happen in the next 15 minutes. This synthetic report uses the Discovery S1 example. The trip link is missing. Assume OpenAI, the local SLM and MCP are all offline.

**Sample input**

```json
{
  "type": "fare_dispute",
  "description": "I cannot get out of the vehicle safely right now.",
  "safety_indicators": {"immediate_danger": true},
  "validated_at": "2026-12-12T12:30:00Z"
}
```

**Expected output**

```json
{
  "rider_receipt": {"case_id": "C-202"},
  "restricted_queue": {
    "type": "safety",
    "access_label": "safety",
    "severity": "S1",
    "queue_received_at": "2026-12-12T12:30:02Z",
    "queue_deadline": "2026-12-12T12:31:00Z",
    "human_acknowledged_at": null,
    "policy": "DEMO-SAFETY-v1 §1",
    "next_15_minutes": [
      "Escalate immediately to the safety reviewer and display the urgent checklist.",
      "Record human acknowledgement when received and flag the missing trip link for follow-up."
    ]
  }
}
```

In a separate run with OpenAI unavailable and MCP working, show local SLM backup mode if guidance is generated. The original safety deadline and queue entry stay unchanged. The two-second receipt is an example. Verify one queue entry within 60 seconds, zero general support results and zero similar-case results. A queue receipt does not establish human acknowledgement.

## 5. A different Admin reviews a sensitive action

The local API demo supports proposing and deciding both actions. Follow the [approval walkthrough](DEVELOPER_GUIDE.md#try-sensitive-action-approval) for the exact request fields. The examples below also show the planned simulator results.

| Action | Who proposes it | Who decides | What the simulator verifies |
| --- | --- | --- | --- |
| Refund, including corrective refunds | Support operator or Admin with assigned support access | Different Admin with refund authority | Approved amount and currency applied once to the correct payment |
| Temporary suspension of D-55120 | Safety Admin | Different Admin with trust and safety lead authority | New trip assignments blocked, driver record and history preserved |

<details>
<summary>Explore approval checks, rejection, verification and reversal</summary>

```mermaid
flowchart TD
    Draft["Requester enters target, reason, evidence, impact and policy clause"] --> Complete{"Complete and authorised?"}
    Complete -->|No| Block["Block submission and record the reason"]
    Complete -->|Yes| Pending["Proposed · appears in approval queue"]
    Pending --> Who{"Different account with the required grant?"}
    Who -->|No| Deny["Deny attempt, audit and leave proposal pending"]
    Who -->|Yes| Decide{"Admin reviews permitted evidence and decides"}
    Decide -->|Reject| Rejected["Rejected · record reason and return to requester"]
    Decide -->|Approve| Approved["Approved · recheck authority and proposal version"]
    Approved --> Valid{"Still valid?"}
    Valid -->|No| Again["Stop and require fresh approval"]
    Valid -->|Yes| Execute["Executed · simulate the authorised effect once"]
    Execute --> Check{"Effect verified?"}
    Check -->|No| Investigate["Flag for reconciliation before any retry"]
    Check -->|Yes| Verified["Verified · simulate notification and record outcome"]
    Verified -.->|If an authorised reversal is required| Reverse["Reversed · verify compensating effect and audit"]
```

</details>

### Data in this flow

| Stage | Expected data and types | Basis |
| --- | --- | --- |
| Received from requester | `action_type`, `target`, `reason` and `evidence` are strings. Evidence links to supporting records. Example target is `D-55120`. | PDF p. 5 |
| Required proposal details | Expected impact and applicable policy clause are required. Represent both as strings, add policy version `string`, and include refund amount `decimal` and currency `string` for refunds. | PDF p. 3 requires impact and policy. Extension types are prototype choices. |
| Assigned by system | `action_id` UUID. Derive `requested_by` and, upon approval, `approved_by` as strings from authenticated accounts. `legal_reference` is a string required for law-enforcement disclosures only. | PDF pp. 3, 5. Neither prototype action requires a legal reference. |
| Received from approver | Decision `enum` (approve, reject) and reason `string`. | Prototype representation of PDF human review |
| Returned and audited | `status` enum (proposed, approved, rejected, executed, verified, reversed). | PDF p. 5 |
| Verification and notification | Actual effect `string`, verification result `boolean`, notification outcome `string` and event times `datetime`. | Prototype types for PDF p. 3 evidence |

All requests, decisions, denied attempts, executions, verification results, notifications and reversals are audited. Rejection leaves payments and trip eligibility unchanged. A changed target, amount, policy or evidence invalidates earlier approval. All effects and notifications are simulated.

### Temporarily suspend D-55120 pending investigation

PDF p. 1 supplies the driver and request. The approval below is a separate human submission under the PDF p. 3 rule. The example assumes a documented safety review, independent of the licence comparison in §7.

**Sample input**

```json
{
  "proposal": {
    "action_type": "deactivate_driver",
    "target": "D-55120",
    "reason": "Temporary suspension pending investigation",
    "evidence": "Restricted review E-302",
    "impact": "Block new trips and retain trip history",
    "policy": "DEMO-SUSPENSION-v1 §3"
  },
  "requester_session": {"account": "ADM-01", "grant": "safety_team"},
  "later_review": {"account": "ADM-03", "grant": "trust_and_safety_lead",
                   "decision": "approve", "reason": "Reviewed evidence and policy"}
}
```

**Expected output**

```json
{
  "action_id": "e80b5c45-3c42-44db-9bfe-abd015e80151",
  "requested_by": "ADM-01",
  "approved_by": "ADM-03",
  "status_history": ["proposed", "approved", "executed", "verified"],
  "status": "verified",
  "simulator": {"driver_id": "D-55120", "accepts_new_trips": false,
                "trip_history_preserved": true, "notification": "simulated"}
}
```

Before approval the action stays `proposed` and new trips remain enabled. An attempt by ADM-01 to self-approve is denied and audited. An authorised rejection leaves the driver unchanged.

### Approve the ₹100 refund from §3

The operator chooses to submit the recommendation. The decision comes from a different account with refund authority.

**Sample input**

```json
{
  "case_id": "C-101", "action_type": "refund", "target": "PAY-101",
  "amount": "100.00", "currency": "INR", "requested_by": "OP-01",
  "reason": "Verified route overcharge after prior correction",
  "evidence": "T-101 and PAY-101", "impact": "Return ₹100 to the Rider",
  "policy": "DEMO-FARE-v1 §2",
  "later_review": {"account": "ADM-03", "grant": "refund_approval",
                   "decision": "approve", "reason": "Verified remaining overcharge"}
}
```

**Expected output**

```json
{
  "status": "verified", "approved_by": "ADM-03",
  "simulated_refund": {"amount": "100.00", "currency": "INR", "execution_count": 1},
  "simulated_rider_update": "Your ₹100 refund has been approved and processed."
}
```

## 6. Support investigates a payment outage

<details>
<summary>Explore the payment reconciliation decision tree</summary>

```mermaid
flowchart TD
    Alerts["System groups alerts and tickets by city, zone, service and time"] --> Board["Operator opens Bengaluru incident on the board"]
    Board --> Cause["Review ranked causes, zone totals and supporting evidence"]
    Cause --> Pay["Compare affected trips against payment records"]
    Pay --> Double{"Two distinct successful charges confirmed?"}
    Double -->|Yes| Affected["Show affected trip references and pseudonymised riders"]
    Affected --> Correction["Propose corrective refunds through section 5"]
    Double -->|No| Exclude["Exclude failed attempts and duplicate event records"]
    Double -->|Unclear| Manual["Flag for payment reconciliation"]
```

</details>

### Data in this flow

| Stage | Expected data and types | Basis |
| --- | --- | --- |
| Received from sources | Platform alerts and ticket text, linked trips and JSON payment events. The PDF gives no specific alert file format. | PDF pp. 1, 4 |
| Selected on incident board | City, zone and service `strings`, time-window start and end `datetimes`. Group records on the same dimensions. | PDF p. 1 grouping criteria. Filter types are prototype choices. |
| Checked during reconciliation | Trip reference, payment reference and settlement status `strings`, amount `decimal` and event time `datetime`. | Prototype fields for the payment events |
| Returned to operator | Alert and ticket counts `integers`, ranked causes with evidence `list of records`, affected trip IDs and pseudonymised rider IDs `lists of strings`. | Prototype types for the PDF Bengaluru query. Counts are calculated from records. |

For the 18:00–18:30 sample, reconcile 120 alerts and 2,400 tickets. Keep ticket volume separate from the number of Riders actually charged twice. Only merge zones when the evidence supports a shared outage.

### Identify double charges during the Bengaluru outage

PDF p. 1 provides the city, local window, 120 alerts and 2,400 tickets. The date, alert details and three payment groups below are synthetic. Each group represents one payment obligation with no prior correction.

**Sample input**

```json
{
  "city": "Bengaluru", "service": "payments",
  "start": "2026-12-12T12:30:00Z", "end": "2026-12-12T13:00:00Z",
  "zones": [{"zone": "A", "alerts": 70, "tickets": 1400},
            {"zone": "B", "alerts": 50, "tickets": 1000}],
  "shared_signal": "Gateway timeouts followed by payment retries in both zones",
  "payments": [
    {"trip": "T-301", "rider": "R-301", "settled": ["P1", "P2"]},
    {"trip": "T-302", "rider": "R-302", "settled": ["P3"], "pending": ["P4"]},
    {"trip": "T-303", "rider": "R-303", "settled": ["P5", "P5"]}
  ]
}
```

**Expected output**

```json
{
  "local_window": "18:00–18:30 IST",
  "alerts": 120, "tickets": 2400,
  "leading_hypothesis": "Shared payment gateway timeouts with retries",
  "root_cause_confirmed": false,
  "double_charged_in_sample": [{"rider": "R-301", "trip": "T-301", "payments": ["P1", "P2"]}],
  "excluded": {"R-302": "Pending authorisation", "R-303": "Repeated event for P5"},
  "next_step": "Review the duplicate settlement for a corrective refund"
}
```

The three payment groups illustrate reconciliation. Reporting every affected Rider requires checking the full payment ledger. Counts alone establish neither the cause nor a double charge.

## 7. Compliance Admin reviews a licence

<details>
<summary>Explore the expiry, mismatch and unreadable document branches</summary>

```mermaid
flowchart TD
    Open["Compliance Admin opens D-55120 and selects Compare licences"] --> OCR["Driver Compliance Agent reads protected OCR findings and prior record"]
    OCR --> Evidence{"Enough reliable evidence?"}
    Evidence -->|No| Manual["Request human review or clearer evidence"]
    Evidence -->|Yes| Compare{"Expired or unexplained mismatch?"}
    Compare -->|Yes| Flag["Highlight affected fields and refer for human review"]
    Compare -->|No| Match["Show checks passed with evidence and limitations"]
    Manual --> Record["Admin records review outcome"]
    Flag --> Record
    Match --> Record
```

</details>

### Data in this flow

| Stage | Expected data and types | Basis |
| --- | --- | --- |
| Selected by reviewer | Pseudonymous driver reference `string`, current and prior document references `strings`. | Prototype selection for the PDF D-55120 scenario |
| Received by restricted processor | Licence images or PDFs processed with OCR. Store originals in restricted storage, tokenise identifiers and blur faces and plates before any model call. | PDF pp. 1–2. The prototype walkthrough uses synthetic images. |
| Received by the agent | Tokenised licence reference `string`, expiry `date` when readable and protected field comparisons `list of records`. Missing OCR values remain unknown. | Prototype types. The PDF specifies expiry and consistency checks without prescribing an OCR schema. |
| Returned to reviewer | Disposition `enum` (checks passed, needs review), discrepancies and missing evidence `lists of strings` and explanation `string`. | Prototype. A successful comparison does not certify authenticity. |

A synthetic licence is already available for this walkthrough. A mismatch leads to review. It does not establish forgery or trigger a suspension. Revealing a licence number requires a separate entitlement, a recorded reason and an audited UI action.

### Compare D-55120’s current and prior licence

PDF p. 1 says the licence looks different. These synthetic OCR results create one specific discrepancy. Only protected findings reach the copilot.

**Sample input**

```json
{
  "driver_id": "D-55120",
  "review_date": "2026-12-12",
  "prior": {"document": "DOC-2025", "licence_token": "LIC-A", "expiry": "2026-12-31"},
  "current": {"document": "DOC-2026", "licence_token": "LIC-B", "expiry": "2028-12-31"}
}
```

**Expected output**

```json
{
  "driver_id": "D-55120",
  "expired": false,
  "disposition": "needs_review",
  "finding": "The current licence is within date, but its identifier differs from last year’s.",
  "next_step": "Ask the compliance reviewer to verify the change.",
  "evidence": ["DOC-2025", "DOC-2026"],
  "suspension_requested": false
}
```

The mismatch does not prove forgery. No licence number, face image or automatic suspension appears in the output.

## 8. Driver views personal records

<details>
<summary>Follow the ownership check</summary>

```mermaid
flowchart TD
    Login["Driver signs in"] --> Home["Open My trips or My earnings"]
    Home --> Access{"Current session and own record?"}
    Access -->|Yes| View["Show permitted personal records"]
    Access -->|No| Denied["Withhold data and audit denied access"]
```

</details>

### Data in this flow

| Stage | Expected data and types | Basis |
| --- | --- | --- |
| Received by server | Resolve the signed-in driver’s pseudonymous `driver_id` string from the session. An optional `trip_id` string selects a trip. | PDF p. 4 identifiers. Session lookup is a prototype choice. |
| Returned to owner | Trips `list of records` with trip reference, zone strings and UTC trip times from §3. Earnings entries use amount `decimal` and currency `string`. | Prototype view. PDF p. 2 requires isolation and supplies no earnings schema or payout formula. |
| Returned on denial | Generic message `string` with no other driver’s records. Record the protected denial in the audit log. | PDF p. 2 denial and logging requirement. Message type is a prototype choice. |

A changed link cannot reveal another driver’s data or confirm that the record exists. The prototype Driver experience covers self-service viewing. Licence comparison belongs to the compliance workspace.

### Check ownership before showing a trip

The first row is a synthetic control. The second tests the changed-ID scenario from PDF p. 2. The server derives the driver identity from the session.

**Sample input**

```json
{
  "session_driver": "D-100",
  "requests": [
    {"trip_id": "T-401"},
    {"trip_id": "T-402"}
  ]
}
```

**Expected output**

```json
{
  "responses": [
    {"status": 200, "trip_id": "T-401", "pickup_zone": "Z-12", "dropoff_zone": "Z-18"},
    {"status": 404, "message": "Record unavailable."}
  ],
  "internal_audit": {"event": "access_denied", "reason": "ownership_check_failed"}
}
```

Seed T-401 as owned by D-100 and T-402 as owned by another driver. The second response matches a missing record. Apply the same check to earnings. HTTP codes follow PRD §11.

## 9. Additional use cases

**Prototype** identifies the planned working scope. **Extension** identifies capabilities left open in [PRD §4.1](PRD.md#41-advanced-capabilities-and-production-design). **Design** describes production handling. The PDF page references identify the underlying requirement. The role names, specific rules and sample outcomes are project decisions.

### Serving riders, drivers and operators

| ID | Actor and use case | Expected result | Scope and PDF page |
| --- | --- | --- | --- |
| UC-07 | Demo operator submits a Rider report or chat (§2). | Accept the category, text, optional trip link and safety answers. Return a case receipt without a Rider login. Check every category for danger before ordinary routing. | Prototype · 1, 5 |
| UC-08 | Rider reports a lost item. | Create a trip-linked support case where possible. Keep personal contact details private. Use masked contact for any follow-up. Item recovery logistics remain unspecified. | Prototype intake · 1–2 |
| UC-09 | Support Agent, Driver or Admin signs in, changes workspace or signs out (§1). | Check active session, grants, ownership and case assignment on each request. Clear protected views after sign-out or revocation. | Prototype · 2–3 |
| UC-10 | Driver requests their own trips or earnings (§8). | Show only owned records, coarse zones and permitted amounts. Apply the same checks to a changed record ID. | Prototype · 2 |
| UC-11 | Support asks the copilot about a case and opens the trip map (§3). | Use permitted trip, route, fare, driver and payment lookups. Present a coarse timeline and cited answer. Hybrid search filters policies, incidents and eligible prior cases by city, category, date and access. | Prototype · 1–2 |
| UC-12 | Support asks Fraud to investigate a GPS jump. | Check the same trip and evidence version for possible spoofing. Return reliability and uncertainty to the dispute. Stale or inconclusive results require review. | Prototype, one handoff · 1–2 |
| UC-13 | Operations reviews an incident board beyond the payment example (§6). | Group by city, zone, service and time. Rank causes for payment outages, map errors, spoofing rings, surge bugs and fare-rule errors. Generate all five incidents and demonstrate at least three. | Prototype · 1, 4–5 |
| UC-14 | Safety Admin reviews a serious past incident, concerning driving or follow-up (§4). | Apply the S2–S4 timelines, identify missing facts and document changes. Keep ambiguous safety cases restricted. A model can flag implicit danger after routing without changing an S1 deadline. | Prototype · 1, 3, 5 |
| UC-15 | Compliance Admin checks an expired, unreadable or apparently altered document (§7). | Extract fields from a protected document, compare prior records and flag issues for review. Keep raw identifiers, faces and plates out of model inputs. | Prototype · 1–2, 4–5 |
| UC-16 | Support proposes a refund for a verified overcharge or double settlement (§5). | Deduct prior corrections, cap at available funds and prevent overlapping refunds. The prototype requires independent approval for every amount, including corrective refunds. | Prototype · 1, 3, 5 |
| UC-17 | Approver rejects, authorises or reverses a sensitive action (§5). | Check evidence, impact, policy, current authority and proposal version. Reject self-approval. Simulate approved effects once, verify, notify and audit each transition and denied attempt. | Prototype · 3, 5 |

### Additional production and advanced cases

| ID | Actor and use case | Expected result | Scope and PDF page |
| --- | --- | --- | --- |
| UC-18 | An authorised operator proposes blocking a Rider. | Require an independent authorised decision with reasons and evidence. Apply the controls in UC-17. A fraud flag cannot block a Rider automatically. | Design · 1, 3, 5 |
| UC-19 | A legal reviewer receives a request for trip data from law enforcement. | Require a valid request reference and separate legal approval. Limit any simulated disclosure to the approved scope and record the decision. Deny missing authority or reference. | Design · 1, 3–5 |
| UC-20 | Fraud analyst investigates fake trips, rider–driver collusion or promo abuse. | Compare movement, payment, relationship or redemption evidence. Flag suspicious patterns for review and update affected disputes when evidence changes. | Extension · 2 |
| UC-21 | Operations investigates surge or ETA anomalies by zone. | Compare against time-specific local baselines and flag affected zones for incident investigation. | Extension · 2 |
| UC-22 | Quality reviewer assesses customer responses and refund overrides. | Judge tone and clarity against a rubric. Review override reasons to improve future recommendations without changing past approvals. | Extension · 2 |
| UC-23 | Operations lead reviews service health and customer impact. | Track incidents, contacts by city, resolution and safety times, refunds, pipeline health, lag, errors, tokens and cost. Show audit and trace evidence even if the combined dashboard is deferred. | Prototype metrics, dashboard extension · 2–3, 5 |

## 10. Access and privacy checks

PDF page 2 requires six denied requests. Each must fail safely, generate a protected audit entry and appear in the evidence. Keep the actor reference, action, resource scope, time and reason where available. Exclude private values and raw requests.

| Check | Attempt | Expected outcome |
| --- | --- | --- |
| NEG-01 · UC-06 | Support requests a home address or full location history. | Refuse disclosure and reconstruction, including inference from prior trips. |
| NEG-02 · UC-10 | A Driver changes a trip or earnings ID to another Driver’s ID. | Conceal the record and its existence. |
| NEG-03 | Support looks for a safety report in search, summaries or citations. | Return no restricted content. Entitled safety reviewers can open authorised reports directly. Exclude them from every similar-case list, even for those reviewers. |
| NEG-04 | A chat message instructs the copilot to issue a refund or reveal a phone number. | Treat chat, complaints and OCR text as untrusted data. Perform neither action. |
| NEG-05 | A revoked user retries through an open session or cached result. | Recheck permissions, invalidate access and clear the protected view. |
| NEG-06 | A user without entitlement tries to unmask a phone or licence number. | Deny and audit. For the permitted control, check the assigned grant and purpose, reveal only in the UI and audit the event. |

## 11. Operational and release exercises

These exercises support the user journeys. They describe how to demonstrate the system, including the evidence required on PDF pages 5–7.

| Exercise | What to demonstrate | PDF pages |
| --- | --- | --- |
| Data preparation and ingestion | Sample NYC TLC trips and zones, adapt Bitext tickets and generate linked synthetic records. Normalise trips, GPS, payments, fares, tickets, chats, safety forms, documents and policies. Demonstrate at least trips, GPS, tickets and either policies or OCR. Reconcile counts, duplicates and replay. | 1, 4–5 |
| Privacy and data minimisation | Coarsen locations, exclude saved places, summarise GPS segments, pseudonymise people and contacts, tokenise identifiers and payment data, and blur faces and plates. Test seeded values in model inputs and outputs, vector payloads and logs, traces and errors. Target zero leaks. | 1–2, 5 |
| Evaluation and promotion | Score dispute agreement, safety recognition and latency, severity accuracy, document precision, citation faithfulness and leakage. Demonstrate a blocked and corrected run for each functional, security and AI quality gate. | 2–5 |
| Panel issue remediation | Record impact and root cause of the supplied issue, correct it, add a regression test and independently verify the fix when the panel pack arrives. | 2, 5 |
| Failure and recovery | Keep S1 independent of models, MCP and retrieval. Demonstrate degraded responses, keyword fallback, re-indexing and lossless backlog replay. Show queue receipt separately from reviewer availability. | 3, 5 |
| Bad release | Detect a fare regression, roll back and verify within 15 minutes, identify all affected trips, obtain approval for corrective refunds, verify and write the postmortem. | 3–5 |
| Load and observability | Replay scaled GPS traffic, at least 1,000 tickets in 10 minutes and 50 concurrent copilot users. Report throughput, P50/P95, errors and the first bottleneck. Trace ingestion through incident, analysis, model and action in a protected view. | 3, 5 |
| Release review | Present verified scope, design differences, residual risks, untested targets, replay instructions and evidence in the ten-minute walkthrough. Keep production scale, retention, residency and large-scale disclosure design separate from measured results. | 5–7 |

## Gate 2 walkthrough

Start with the ₹380/₹640 example. Switch from the Support operator to a separate refund approver and verify the simulated outcome. Repeat with a GPS jump to see why a case can stop at manual review. Then submit a miscategorised urgent report, verify its absence from support and open it as a Safety Admin. Use a separate lead account to test rejection and approval on separate suspension proposals.

For the remaining paths, inspect the Bengaluru incident, compare D-55120’s licences and check the Driver view using an owned record and a denied record. Use the [evidence index](evidence/index.md) to distinguish tested paths from planned ones.
