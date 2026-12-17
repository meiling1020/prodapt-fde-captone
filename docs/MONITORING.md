# RideDesk operations in Grafana

The optional [Operations dashboard](http://127.0.0.1:3300/d/ridedesk-operations/operations) tracks the local prototype. Grafana has its own login. The RideDesk **Metrics** shortcut is available to Admins with the Audit grant by default.

## Start monitoring

Finish the [quick start](../README.md#quick-start) first. Start Docker Desktop and run these commands from `capstone/` in a separate terminal. The first command reads the configured SQLite database in read-only mode, creates a local password on first use and writes an aggregate snapshot. The last command keeps publishing every 15 seconds.

```sh
PYTHONPATH=backend backend/.venv/bin/python -m scripts.operations.monitoring
docker compose -f monitoring/compose.yaml up -d
PYTHONPATH=backend backend/.venv/bin/python -m scripts.operations.monitoring --watch
```

Sign in to [Grafana](http://127.0.0.1:3300/) as **admin**. On macOS, copy the generated password with `pbcopy < .runtime/monitoring/admin_password`. Keep this file private. Allow two scrape intervals for the first readings.

To hide the shortcut when monitoring is offline, run `VITE_GRAFANA=0 npm run dev` from `frontend/`. Restart the API and publisher after upgrading from an earlier version. A RideDesk sign-in does not grant Grafana access. The direct dashboard link works without changing the frontend.

Stop the publisher with Ctrl+C, then run `docker compose -f monitoring/compose.yaml down` from the capstone directory. Prometheus history stays in the Compose volume. Use separate monitoring projects for unrelated datasets to avoid mixing their histories.

## Read the dashboard

**Management overview** opens with the signals that can change an operational decision. The order follows the [capstone assignment](../AI-Powered_Ride-Hailing_Trust_Safety_and_Support_Copilot.pdf), especially the immediate escalation, data protection, approval and operational resilience requirements on pages 1–4.

| Priority | Management question | Where to look |
| --- | --- | --- |
| Immediate rider harm | Does an S1 case still need a response? Did routing miss 60 seconds? Is the Safety team falling behind? | **S1 awaiting ack**, **Late S1 routes · 24h**, **S1 timing gaps · 24h**, **S2–S4 overdue**, and **Safety cases needing attention**. The timing gap counts recent S1 receipts within target with missing commit timing. Expand **Safety SLA** for actual latency by severity and the oldest case age. |
| Customer and financial impact | Which market has growing support demand or a correlated incident? What share of contacts received a simulated refund? | **Published incidents**, **Contacts**, **Refunded share of contacts**, **Mean first verified action**, and **Contacts by city over time**. Expand **Customer impact by city** for the breakdown. |
| Trust, continuity and cost | Which sensitive actions are waiting for a decision? How many refunds were approved? Are access blocks or event delays increasing? What spend was recorded? | **Actions awaiting approval**, **Refund approvals · 24h**, **API access denials · 24h**, **Oldest event backlog**, and **Estimated model cost · 24h**. Expand **Platform, approvals and copilot** for the approval breakdown, alerts, ingestion health and provider performance. |

Check **Snapshot age** before acting on the numbers. At 60 seconds, the overview withholds stale values. **Business window** defaults to 24 hours and filters contacts, refunded tickets, refund share and published incidents. The Grafana time picker controls the history of snapshots. The other panels retain their stated measurement periods.

Opening **Metrics** from RideDesk passes the selected **Region** to Grafana. The selector filters contacts, refunds, refund share and published incidents. Choose **Unknown** for local and unlinked tickets. Service health and other metrics without city labels remain global. Grafana shows aggregates and uses its own access controls.

### Find the records in RideDesk

Use **Metrics** to open Grafana and **Audit** to inspect individual events. Audit-authorised API clients can check the dashboard totals using `GET /audit/metric-sources`. Match the region and business window when comparing totals.

| Grafana measurement | RideDesk source |
| --- | --- |
| Safety queue, routing and review | In **Workbench**, a Safety-authorised Admin can open an assigned report and inspect **Response timeline**, severity and acknowledgement. In **Audit**, filter for `s1_durable_routing`, `safety_acknowledged` or `safety_severity_changed` to inspect the recorded milestones. |
| Contacts, refunds and incidents | Grafana shows the city totals, including published contacts in the event ledger. **Incidents → Incident start** shows matching incident groups before the 50-card display limit. Open the case or its Audit trace for verified and reversed refunds. |
| Sensitive actions and access blocks | **Approvals** shows proposals for the current user's grants. **Refund approvals · 24h** counts distinct refund requests approved across all regions during the previous 24 hours, including approvals whose effects were later executed or reversed. Find the decisions in **Audit → Source → Sensitive action audit**, with **Event** set to `approved`. **API access audit** matches the API access-denial series. |
| Model use and ingestion | **Audit → Source → Service telemetry** shows recorded durations, token use and estimated cost per trace where available. Filter **Event** for `model` or `event_ingestion`. Pending events and their age in Grafana come from the same event ledger. |
| Monitoring health | Snapshot age, scrape health and active alerts describe the monitoring stack. View these in Grafana. |

Rolling windows include the start and exclude the time of observation. They use Workbench creation time, published contact event time or the start of the incident bucket. All time includes undated tickets. A new record, reversal or boundary crossing between refreshes can change the comparison. A city with zero contacts has no refund rate.

The first-verified-action metric covers cases with a verified sensitive action. The access-denial metric counts blocks from the API access audit. Review the protected audit trail for action decisions and access investigations. Safety classification accuracy, leakage tests, approval enforcement and rollback readiness are assessed in the [release evidence](evidence/index.md). Grafana's counts represent recorded operational activity.

| Area | How to interpret the panels |
| --- | --- |
| Operations | The [Audit calculation](../backend/app/services/audit.py) groups Workbench tickets and published support contacts by registered trip city. Replay, pending records and alerts add no contacts. Imported safety reports and disputes already represented in Workbench count once. Contact volume counts reports, including repeated complaints from one rider. Bengaluru and NYC are the reporting cities. Unknown includes tickets without a recognised operational city, including local fare fixtures. These tickets still count toward contact and refund totals. Refund share counts distinct tickets with unreversed refunds divided by contacts. First resolution uses the first verified action. Published incidents use the current board calculation. Recorded incidents count distinct IDs across revision history, including superseded groups. |
| Safety | The [Safety SLA charts](#track-safety-deadlines) show measured routing latency, human response latency, and the age of the oldest pending report against their targets. |
| Copilot | P50 and P95 use the latest 500 recorded durations per workflow. Model totals include attempts, reported tokens, estimated USD cost and fallback activity. Missing measurements remain unavailable. |
| Pipeline | Last publication and cumulative storage errors cover all stored events. The oldest pending event measures backlog age. GPS publication rate and the share of ingestion attempts with storage errors use five-minute changes. No recorded attempts means no error-rate measurement. |

[Prometheus rules](../monitoring/rules.yml) flag a missing or stale snapshot, newly observed S1 routing breaches, sustained backlog and elevated ingestion errors. These are local alerts with no external notifications. Immediate S1 escalation remains inside RideDesk.

### Track Safety deadlines

Expand **Safety SLA** to compare S1–S4 and **Awaiting classification** on the same charts. Dashed lines show the [policy targets](evidence/tasks/RHC-018-safety-triage-and-deadlines/EXPLANATION.md#1-initial-severity-and-deadlines) for each measured SLA. Safety metrics are service-wide and do not use the Region or Business window filters.

| Chart | What it measures |
| --- | --- |
| Routing latency P95 · last 24h | Server validation to routing, grouped by initial severity. S1 uses validation to commit where measured. Other groups use the stored queue receipt. **Awaiting classification** shows latency for restricted-at-intake reports without an initial severity. |
| Human response latency P95 · last 24h | Server validation to first recorded acknowledgement, grouped by current severity. **Awaiting classification** shows the time to the first saved severity. Acknowledgement marks review start. Review completion has no separate timestamp. |
| S1 routing · median, P95 and slowest | Measured validation-to-commit times for S1. A separate receipt P95 line shows the stored, pre-commit queue time. |
| Oldest pending human action by severity | Time since validation for the oldest report awaiting acknowledgement in each current severity. **Awaiting classification** shows how long the oldest unclassified report has been waiting. Zero means that queue is clear. |

At each snapshot, P50, P95 and Slowest use completed milestones in the preceding 24 hours. The Grafana time picker selects which snapshots to view. A missing measured line means no qualifying samples were available. The tables and queue counts below the charts cover all severities.

| Panel | What it measures |
| --- | --- |
| Routing deadlines · initial severity | All retained receipts against the original target of 60 seconds for S1, 5 minutes for S2, and 15 minutes for S3 and S4. S1 uses timing through successful commit for newly measured cases. Older S1 cases with a receipt within target but no commit timing show as **Unverified**. A stored receipt past the deadline already proves lateness. S2–S4 use the stored queue receipt timestamp. Later severity edits preserve the routing result. |
| Review targets · current severity | First human acknowledgement against 15 minutes for S2, 4 hours for S3, or 24 hours for S4. **Pending** means the case is within target and unacknowledged. **Overdue** means the deadline has passed without acknowledgement. Acknowledgement is the recorded start of human review. Review completion has no separate timestamp. |
| S1 awaiting acknowledgement | The policy calls for immediate follow-up without a numeric acknowledgement deadline. |
| Restricted at intake · unclassified | All reports that entered the restricted queue without an initial severity, including reports a reviewer later classified. Later advisory referrals are excluded. |
| Awaiting human classification | Current restricted cases with a blank severity, including later advisory referrals. A recorded acknowledgement leaves the case in this count until a reviewer saves a severity. |

The current workload panels exclude deleted cases. Routing history includes retained receipts. Before reading these panels after an upgrade, restart the API and the snapshot publisher. The API records new S1 commit timing after responding. If the timing write is missed, the original receipt remains available and Grafana applies the **Unverified** rule above.

## Data boundary and verification

The [publisher](../backend/app/services/operations/metrics.py) reads the RideDesk SQLite database in read-only mode and writes numeric aggregates with fixed labels. Use the same `COPILOT_DB_PATH` for the API and publisher. The publisher includes records already in that database, including any training records previously loaded through RideDesk. The [Compose stack](../monitoring/compose.yaml) mounts the exported snapshots. Only Grafana publishes a host port, on loopback. Keep ticket details and audit investigations in RideDesk. This single-operator demo has no shared sign-on or automatic Grafana revocation when RideDesk grants change.

The [RHC-038 evidence](evidence/monitoring.md) records the local checks and remaining limits.

## Replay a synthetic operating day

Use the configured **local demo database**. The API, snapshot publisher and rehearsal command must use the same `COPILOT_DB_PATH`. Run from `capstone/` after [setting up the demo accounts and fare evidence](../README.md#quick-start).

```sh
PYTHONPATH=backend backend/.venv/bin/python -m scripts.demo.seed_operations_rehearsal
```

The command adds one rehearsal per UTC date. Rehearsal tickets use the same three- or four-digit TKT numbers as ordinary intake. It records 18 Safety reports across the severity levels, 50 Workbench contacts tied to a Bengaluru payment retry incident and a NYC navigation incident, and three fare disputes. Two refunds go through independent approval and the local simulator. One proposal remains open. The Safety fixtures replay both timely and late responses, including a 68-second S1 commit, as well as cases waiting for acknowledgement or classification.

In **Grafana**, select **All** regions and the **24h** business window. In RideDesk, use **Audit → Event** and filter for `synthetic_operations_rehearsal`. Open a ticket trace to inspect its recorded milestones. In **Incidents**, choose a city, select **Last 24 hours** for **Signal time**, and open **Group incidents**. The publisher calculates the dashboard from those records on its next refresh.

Rehearsal timings and payments are simulated. Existing model spend, access denials and pipeline health continue to reflect recorded local activity. The rehearsal uses no model provider or payment network and does not overwrite prior cases.
