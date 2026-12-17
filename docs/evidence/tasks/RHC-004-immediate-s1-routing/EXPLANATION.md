# RHC-004 · How RideDesk routes immediate danger

[Original verification results](README.md) · [Safety policy and BR-08](../../../PRD.md#63-safety-triage) · [RHC-018 · Severity rules and review](../RHC-018-safety-triage-and-deadlines/EXPLANATION.md)

**An S1 report must reach the restricted human queue within 60 seconds of validated intake.** The system routes it immediately, even when the rider chose the wrong category, supplied no trip reference or reported the issue during a model outage. The deadline measures durable delivery. A reviewer records human acknowledgement separately.

## Where machine learning enters

The initial S1 decision and queue write run entirely on rules. An S1 report already has a severity, so it bypasses the Random Forest suggestion path. An authorised reviewer can still correct its severity through a separate audited action.

For an unclassified restricted report with reason `needs_review`, the assigned Safety Admin can request a read-only suggestion. Local MiniLM encodes filtered text and a Random Forest combines it with structured evidence. The suggestion can be blank and never sets the severity. A single Decision Tree was evaluated offline. The separate post-commit advisory worker can flag missed concerns without delaying S1 delivery.

See [RHC-018 · Safety classification and reviewer assistance](../RHC-018-safety-triage-and-deadlines/EXPLANATION.md) for the eligibility rules, model comparison, thresholds and human decision.

## Follow a mislabelled report

A rider selects **Fare dispute** and reports that they cannot leave the vehicle safely. The report contains no trip ID. Waiting for a fare investigation or a GPS lookup would delay the urgent response.

1. The [reports endpoint](../../../../backend/app/routers/tickets/intake_reports.py) uses the signed-in rider’s identity. If a supplied trip is unknown or belongs to someone else, the endpoint removes the link and continues intake.
2. The [triage rules](../../../../backend/app/services/tickets/triage.py) recognise a current inability to exit safely. The signal takes priority over the submitted category. The original category remains available in the restricted report.
3. The [intake service](../../../../backend/app/services/tickets/intake.py) creates a Safety ticket, records that the trip needs follow-up and adds an S1 queue item. The ordinary Support queue never receives this report.
4. The server commits the transaction before returning a receipt. An authorised Safety Admin can then review the urgent checklist and acknowledge the report.

The [intake tests](../../../../tests/tickets/test_intake.py) exercise two distinct paths. In `test_safety_overrides_fare_without_trip`, the fare report keeps its original submitted category and receives a new ticket ID. The test uses a Support session to submit synthetic reports. The Rider form derives identity from the signed-in account.

## Saved fixture and receipt

In `test_s1_offline_once_with_durable_deadline`, the [saved C-202 fixture](../../../../data/samples/reports.json) already has category `safety` and `immediate_danger` set to true. That flag takes precedence over the text rule. The test submits the fixture as `TKT-202` with outbound connections blocked and checks the following response. The receipt contains no narrative, internal severity, reviewer identity or escalation details.

```json
{
  "ticket_id": "TKT-202",
  "message": "We received your report."
}
```

## Routing and recovery

```mermaid
flowchart TD
    A[Validated report] --> B[Check identity and any trip link]
    B --> C{Immediate danger detected?}
    C -->|No| D[Continue severity and category checks]
    C -->|Yes| E[Restrict the ticket to Safety]
    E --> F{Eligible reviewer available?}
    F -->|Yes| G[Assign reviewer]
    F -->|No| H[Keep unassigned and record coverage gap]
    G --> I[Write report, queue item and audit events together]
    H --> I
    I --> J{Commit succeeds?}
    J -->|No| K[Roll back and return 503 for retry]
    J -->|Yes| L[Check delivery time and return receipt]
    L --> M[Authorised reviewer claims if needed and acknowledges]
```

The first S1 decision uses deterministic rules. It does not wait for an LLM, local SLM, MCP tool, retrieval index or background worker. This keeps the delivery path available when those dependencies fail. It also makes the trigger reproducible from the same report. Free-text rules can still miss unfamiliar phrasing, so recognition quality and delivery time require separate evaluation.

| Signal | Routing decision |
| --- | --- |
| The rider marks immediate danger | S1 with reason `immediate_danger`. |
| The text matches a current danger signal, such as a blocked exit | S1 with reason `danger_in_text`, even if the category or checkbox conflicts. |
| The structured answers indicate both an ongoing incident and an injury | S1 with reason `ongoing_injury` if no earlier S1 rule matched. |
| No S1 rule matches | Continue the remaining checks. Ambiguous Safety cases can enter restricted review without an assigned severity. |

These rules prioritise current danger. The text checks account for recognised denials and resolved threats while preserving a separate active threat in the same description.

## How the deadline is measured

| Milestone | Meaning |
| --- | --- |
| Request ingress | Middleware starts a timer. The system reports the interval to validated handler entry separately as `validation_ms`. |
| `validated_at` | The server sets the start time after request validation. The S1 deadline is this timestamp plus 60 seconds. The rider’s incident timestamp cannot reset the clock. |
| `queue_received_at` | The queue entry receives its timestamp inside the transaction. The write can still fail at this point. |
| Successful commit | The handler measures `durable_ms` through commit, including SQLite write waits. It logs a missed deadline if elapsed time exceeds 60 seconds or the server clock has passed the deadline. |
| `human_acknowledged_at` | The assigned reviewer explicitly acknowledges the report. Opening the checklist or claiming an unassigned ticket leaves this field empty. |

For example, a report validated at **10:00:00** is due by **10:01:00**. A queue timestamp of **10:00:58** followed by a commit at **10:01:01** is a **missed deadline**. The system logs the miss and keeps the report available. Discarding a late report would leave the rider without a queued case.

## Access, retries and failure handling

- **Restricted access.** The [Safety endpoints](../../../../backend/app/routers/tickets/safety.py) check current permissions and assignment. General Support, Drivers and Admins without Safety permission cannot open the queue. The assigned reviewer’s first acknowledgement records `safety_acknowledged` without changing the original receipt or deadline.
- **No eligible reviewer.** The report still enters the queue. The service records `safety_assignment_pending` and logs a coverage error. An eligible Safety Admin can claim the report later. A durable receipt alone cannot guarantee a staffed response.
- **Retry after a lost response.** A rider submission can carry an `Idempotency-Key` scoped to the signed-in submitter. Replaying the same request with that key preserves the first receipt and avoids duplicate `report_received` and `s1_queued` events. If the normalised report fields differ from the stored original, the endpoint returns HTTP 409. The concurrent retry test uses a custom report submitted by Support. Saved samples use their fixture IDs for replay.
- **Storage failure.** A failed queue write rolls back the ticket, restricted original and audit events together. The endpoint returns HTTP 503. Recovery requires retrying the original submission. No successful receipt is issued for a partial write.

## Evidence and limits

The [original RHC-004 run](README.md#observations) measured one synthetic report on local SQLite. The [outage drills](../RHC-032-outage-and-recovery-drills/README.md) separately exercise dependency loss. The [quality evaluation](../RHC-029-ai-quality-evaluation/README.md#release-decision) measures recognition and timely routing across labelled cohorts. The [recorded Workbench screens](../RHC-037-demo-rehearsal/README.md#submission-screenshots) show the pending and acknowledged states.

**Documentation verification · 17 December 2026.** All 115 intake, triage and outage tests passed locally with the command below. This result covers synthetic fixtures and local failure handling. It does not establish production delivery latency, external emergency dispatch or human response time.

```sh
PYTHONPATH=backend LANGSMITH_MONITORING=false backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/tickets/test_intake.py tests/tickets/test_triage.py tests/drills/test_outages.py -q -W error --tb=short
```
