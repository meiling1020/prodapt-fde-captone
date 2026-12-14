# RideDesk · Target entity relationships

- Each box shows a logical record. The implementation can store related details together.
- Requirements and design sources. [Assignment, pp. 1–5](../AI-Powered_Ride-Hailing_Trust_Safety_and_Support_Copilot.pdf) · [PRD](PRD.md) · [Architecture](ARCHITECTURES.md) · [ADRs](ADR.md) · [Client decisions](CLIENTS.md)
- For implementation progress, see [Tasks](TASKS.md).

## 1. Cases, trips and incidents

```mermaid
erDiagram
    RIDER ||--o{ TRIP : takes
    DRIVER ||--o{ TRIP : completes
    RIDER |o--o{ CASE_RECORD : reports
    ACCOUNT |o--o{ CASE_RECORD : "is assigned"
    TRIP |o--o{ CASE_RECORD : concerns
    CASE_RECORD |o--o{ CASE_RECORD : "has follow-up reports"
    CASE_RECORD }o--o{ INCIDENT : "provides evidence for"
    ALERT }o--o{ INCIDENT : signals
    CASE_RECORD {
        string case_id PK
        enum category "fare_dispute, route, lost_item, payment, safety"
        enum access_label
        list follow_up_messages
    }
```

- A **case** represents a support ticket or a safety report. A case can open without an assignee or trip link.
- Store category, access label, status, report time and restricted description. Map the stored `category` to `type` for API requests and imports.
- Keep conversation follow-ups in the case's `follow_up_messages` list. Each entry has a sender, timestamp and restricted message text.
- A separately submitted Safety report opens its own case and can link to the prior report. Replaying a source submission reuses its case ID.
- An incident groups related cases and alerts by city, zone, service and time window. Keep the member references and ranked causes with each published revision.
- For outages, count alerts, cases and affected riders separately. Confirm duplicate charges and count each affected rider once.
- Drivers, Support Agents and Admins sign in. Drivers can read their own trips. Simulated Rider intake uses an alias and needs no login.

### Expected `CASE_RECORD` categories

- `fare_dispute` covers a disputed fare.
- `route` covers a route complaint.
- `lost_item` covers belongings left behind.
- `payment` covers payment failures and duplicate charges.
- `safety` covers reported safety concerns.
- Category describes the complaint. Access label determines who can open it. A `route` complaint indicating immediate danger enters the restricted queue as S1. Intake retains the submitted `route` type on the restricted report and stores `safety` as the effective case category.

## 2. Evidence and reviews

```mermaid
erDiagram
    TRIP ||--o{ GPS_POINT : records
    TRIP ||--o{ PAYMENT_EVENT : incurs
    CASE_RECORD ||--o{ ASSESSMENT : receives
    CASE_RECORD ||--o| SAFETY_REVIEW : "may require"
    POLICY_VERSION }o--o{ ASSESSMENT : "is cited in"
    DRIVER ||--o{ LICENCE_SUBMISSION : submits
```

- **Trip.** Keep rider and driver aliases, trip times, zones, distance, fare components, currency and source details. Attach timed GPS points with their sampling interval. Put the expected versus actual route comparison in the assessment.
- **Payments.** Keep the obligation ID and processor transaction ID on payment events. Confirm duplicates using distinct settled transactions for the same obligation. Account for earlier corrections and remaining refundable funds before recommending or approving a refund.
- **Assessment.** Keep the evidence version, findings, recommendation and source citations together. Store references to the supporting trip evidence and policy clauses. Select the fare policy in effect at pickup time.
- **Safety review.** Keep severity, routing reason, deadline, queue receipt time and human acknowledgement on the review. S1 reaches the restricted queue within 60 seconds, including without a trip link. Automatic escalation runs independently of the model, MCP and search.
- **Safety access.** Only safety-authorised Admins can open Safety reports. Exclude those reports from general support and all similar-case lists.
- **Licence submission.** Keep the restricted document reference, protected OCR fields, expiry and review outcome with the submission. Compare it with an earlier submission for the same driver. Send unclear results for human review.
- **Agents.** Support writes the case assessment. Safety adds guidance after routing. Driver Compliance reviews licence submissions. Fraud returns a GPS finding bound to the same case, trip and evidence version. The backend builds scoped context when it calls an agent.
- **Privacy and search.** Keep raw evidence restricted. Use permitted summaries and citations for hybrid search. Send only authorised, masked data and coarse locations to models. Keep evaluation labels outside runtime.

## 3. Approvals and audit

```mermaid
erDiagram
    CASE_RECORD ||--o{ ACTION : "may lead to"
    ACCOUNT ||--o{ ACTION : requests
    ACCOUNT |o--o{ ACTION : "approves or rejects"
    ACTION |o--o{ AUDIT_EVENT : "is recorded in"
```

- **Action.** Keep the target, reason, impact, evidence version, policy reference, requester, decision and status on the proposal. Freeze the evidence references when submitting for approval.
- **Decision.** Every prototype refund requires a separate Admin with refund approval. Temporary driver suspension requires a separate Admin with a Trust and Safety Lead grant. Recheck authority and proposal version before execution.
- **Execution.** Apply the approved action once, verify the simulated outcome and simulate notification. Record reversals separately in the audit trail.
- **Audit.** Record requests, approvals, rejections, execution, verification, notification, reversals, denied access and UI unmasking. Use opaque references and sanitised details.
- **Production extensions.** See regional storage, advanced fraud, asynchronous handoffs and legal disclosure in the [production design](ARCHITECTURES.md#production-target).
