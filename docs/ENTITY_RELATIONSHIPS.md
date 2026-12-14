# RideDesk entity relationships

These diagrams follow the SQLite foreign keys in [models.py](../backend/app/models.py). Read each line from left to right. A circle means optional, a bar means one and a fork means many. Each diagram shows a different part of the same database.

## 1. Workbench, intake and Safety

```mermaid
erDiagram
    accounts ||--o{ login_sessions : authenticates
    accounts |o--o{ cases : "assigned_to"
    cases ||--o| restricted_reports : "has original"
    restricted_rider_aliases ||--o{ restricted_reports : "identifies reporter"
    cases ||--o{ audit_events : "records activity"
    cases ||--o| safety_queue : "case_id"
    cases |o--o{ safety_queue : "follow_up_case_id"
    cases ||--o| safety_advisories : "has advisory"
```

| Workbench view | How a row is selected | What the operator can do |
| --- | --- | --- |
| Support cases | `GET /cases` requires Support permission and selects only the signed-in account’s assigned Support cases. An optional report supplies the timestamp and presence of a trip reference. | Select a fare dispute to analyse it or ask a scoped question. Switching cases clears the previous result and question. |
| Safety queue | `GET /safety` requires a safety-authorised Admin. It includes eligible unassigned reports and those assigned to that Admin. | Filter by severity, inspect receipt and acknowledgement separately, and check guidance. |

For example, C-205 has its own queue row. Its `follow_up_case_id` points to C-204. Both reports remain restricted. A user with both permissions still sees separate queues. Chat uses the selected case and has no conversation table.

## 2. Evidence, reviews and human approval

```mermaid
erDiagram
    cases ||--o{ gps_reviews : "investigated in"
    accounts ||--o{ gps_reviews : "actor_id"
    accounts |o--o{ restricted_driver_reviews : "assigned_to"
    restricted_driver_reviews ||--o{ restricted_driver_licences : "review_id"
    cases ||--o| restricted_suspension_reviews : "case_id"
    accounts ||--o{ restricted_suspension_reviews : "reviewed_by"
    cases ||--o{ action_proposals : "case_id"
    accounts ||--o{ action_proposals : "requested_by"
    accounts |o--o{ action_proposals : "decision_by"
    action_proposals |o--o{ action_audit : "action_id"
    accounts |o--o{ action_audit : "actor_id"
```

A fare recommendation can lead to a refund proposal. A temporary suspension has separate review evidence. The database prevents the requester from deciding their own proposal. The application also checks the approver’s authority. A licence review alone does not suspend a driver.

## 3. Evidence and history without foreign keys

```mermaid
erDiagram
    restricted_source_events {
        string source PK
        string reference PK
        string trip_id
        json payload
        string processed_at
    }
    incident_revisions {
        string incident_id PK
        string version PK
        string observed_at
        string event
    }
    tool_audit {
        int id PK
        string actor_id
        string tool
        boolean allowed
    }
```

The source ledger and incident history each use a two-column primary key. Tool audit uses a single ID. The application matches processed evidence by references such as trip ID, groups incident revisions by incident ID and records tool access separately. These lookups have no database-enforced relationship. An audit row can record a denial even when the actor is unknown.
