# RideDesk · Entity relationships

**Approved logical data model.** Each box shows the information the workflow needs. The implementation may store those fields across related tables.

[Assignment](../AI-Powered_Ride-Hailing_Trust_Safety_and_Support_Copilot.pdf) · [PRD](PRD.md) · [Architecture](ARCHITECTURES.md) · [Implementation progress](TASKS.md)

## Data model sketch

```mermaid
erDiagram
    TRIP |o..o{ TICKET : "may explain"
    DRIVER ||..o{ TRIP : drives
    TRIP ||--o{ DRIVER_EARNING : "records earnings"
    DRIVER ||..o{ LICENCE_SUBMISSION : submits
    TRIP ||..o{ PAYMENT : has
    PAYMENT ||..o{ REFUND : "is credited by"
    TICKET ||..o| SAFETY_REVIEW : "may require"
    TICKET ||..o{ ACTION : "may lead to"
    ACTION ||..o| REFUND : "may produce"
    TICKET |o..o{ AUDIT : "may be referenced by"
    ACTION |o..o{ AUDIT : "may be referenced by"
    TICKET {
        string ticket_id PK
        string title "safe display text"
        text description "restricted"
        enum category
        enum priority "from Safety review when present"
        enum status "open, in_review, resolved"
        datetime created_at "server time in UTC"
        string trip_id FK "optional"
        enum access_label "support, safety, legal"
    }
    TRIP {
        string trip_id PK
        string driver_id FK
        string rider_id "pseudonym"
        string origin_zone
        string destination_zone
        string gps_trace_ref "optional restricted trace"
        datetime requested_at
        datetime picked_up_at
        datetime dropped_off_at
    }
    DRIVER {
        string driver_id PK
        string driver_name "restricted"
    }
    DRIVER_EARNING {
        string earning_id PK
        string trip_id FK
        decimal amount
        string currency
    }
    LICENCE_SUBMISSION {
        string submission_id PK
        string driver_id FK
        string restricted_document_ref
        string document_hash "file integrity"
        string licence_identifier_token "protected comparison"
        datetime submitted_at
        date expires_on
        enum review_status
        datetime reviewed_at "optional"
    }
    PAYMENT {
        string payment_id PK "distinct processor transaction"
        string trip_id FK
        string obligation_id "groups retries for one charge"
        decimal amount
        string currency
        string payment_method "protected reference"
        enum status
        datetime occurred_at
    }
    REFUND {
        string refund_id PK
        string payment_id FK
        string action_id FK, UK "one effect per approved action"
        decimal amount
        string currency
        datetime occurred_at
    }
    SAFETY_REVIEW {
        string ticket_id PK, FK
        enum severity "S1–S4 or pending review"
        datetime validated_at
        datetime queue_received_at
        datetime deadline_at "when applicable"
        datetime human_acknowledged_at "optional"
        string routing_reason_code
    }
    ACTION {
        string action_id PK
        string ticket_id FK
        enum action_type "refund or temporary suspension"
        string target_ref "payment or driver"
        string reason_code
        string evidence_ref
        string evidence_version
        string policy_ref
        string proposal_version
        string expected_impact
        string requested_by FK
        string decided_by FK "optional"
        datetime decided_at "optional"
        enum status
    }
    AUDIT {
        string audit_id PK
        string ticket_id FK "optional"
        string action_id FK "optional"
        string actor_id FK "optional"
        string event_type
        enum outcome
        string reason_code
        datetime occurred_at
    }
```

## Ticket and Safety rules

- A ticket can link to one trip. A trip can have several tickets. An urgent Safety report can enter the queue without a trip.
- Categories are `fare_dispute`, `route`, `lost_item`, `payment` and `safety`. The API field `type` represents the effective category. Keep the original submitted type and description in the restricted report.
- Keep conversation follow-ups with the ticket. A separately submitted Safety report can link back to the prior ticket. A replay reuses its existing ID.
- Show S1–S4 from the restricted Safety review. Route S1 within 60 seconds of validated intake, independently of models, MCP and search. Record human acknowledgement separately. Only authorised Safety Admins can open reports. Exclude Safety reports from general Support and all similar-ticket lists.

## Evidence and approvals

- **Trips and licences.** Show coarse zones where sufficient. Keep exact GPS and original documents restricted. Use the licence file hash for integrity and a protected token for identifier comparison.
- **Incidents and assessments.** Group alerts and tickets by city, zone, service and time window. Keep member references and ranked causes. Count affected riders separately from contacts. Keep assessment findings, cited policy and evidence version together. Bind a Fraud finding to the same ticket, trip and evidence version.
- **Payments and refunds.** Match distinct settlements against the same obligation. Link each refund to its settled payment and independently approved action. The payment supplies the trip reference. Account for earlier corrections and cap partial refunds at the remaining refundable balance.
- **Approval and audit.** Account records identify requesters, reviewers and actors. Refund approval needs the refund grant. Temporary suspension needs the Trust and Safety Lead grant. Recheck authority and proposal version before simulated execution. Verify the outcome, simulate notification and audit each transition, reversal and denied attempt.

## Implementation notes

- The Ticket API returns a title derived from category, workflow status and server creation time. SQLite keeps description and trip link in the restricted report and severity in the restricted Safety review.
- Tickets start open, enter review when an action is proposed and resolve after a verified simulated effect. Reversal returns a ticket to review.
- The simulator links each refund row to the reconciled payment, trip and approved action. Active credits reduce the remaining fare recommendation. A suspension effect records local driver eligibility while preserving historical trips.
- Approved reviewers can execute or reverse effects through the [local API walkthrough](DEVELOPER_REFERENCE.md#try-sensitive-action-approval). The review screens use those same API checks.
- SQLite stores `drivers`, `trips` and `driver_earnings` as related tables. An earning references one trip and inherits that trip's ownership. `restricted_source_events` still controls publication and replay. Startup backfills the trip and driver tables from existing trip events and preserves existing earnings.
- `service_zones` lists the approved coarse zone codes for each city. `trip_sources` maps recorded provenance to a city. The local seed loads the [zone catalogue](../data/samples/geography.json) and [Driver records](../data/samples/driver_records.json). The Driver, Support and incident views use the catalogue to withhold unknown zones.
- The local fixture records earnings separately from the rider's fare. Payments and GPS evidence remain in the restricted event ledger. [Driver API](DEVELOPER_REFERENCE.md#read-driver-records)
