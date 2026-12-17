# RHC-038 · Local operations monitoring

**16 December 2026 · FR-19 and NFR-09 · Passed locally**

## Grafana and incident board

The incident board shows the count for the selected city and incident start window. Grafana carries the full operational view. Audit requests events without loading the aggregate queries. Access remains separate for Support, audit-authorised Admins and Grafana users.

| Check | Observed result |
| --- | --- |
| Live Grafana | **Passed**. Anonymous access returned 401. Chrome rendered 25 contacts. All 27 panel expressions ran for each business window through Grafana's Prometheus proxy. Snapshot age was under 60 seconds. |
| City reconciliation | **Passed**. The local Audit calculation and Grafana agreed on contacts, refunded tickets and rates. All time, 24 hours and seven days each had 15 Demo and 10 Unknown contacts. The last hour had zero. Cities with no contacts had no rate. |
| Published incidents | **Passed**. Both live cities had zero groups. A separate isolated fixture verified one published incident per city and no revision writes during export. |
| Refunds and privacy | **Passed**. Two active credits counted once. Reversing one preserved the count and reversing both cleared it. The tests also covered undated tickets, both interval boundaries, unauthorised requests, invalid filters and private markers. |
| Regression | **Passed**. 413 backend tests with OCR, frontend production build and Chrome workflow with default settings and `VITE_GRAFANA=0`. The workflow checked city and period changes, event traces and absence of duplicate metric tables. |

Replay the [dashboard comparison](../MONITORING.md#read-the-dashboard) after two scrapes. Run from the capstone directory with the [OCR model](../reference/DRIVER_AND_LICENCES.md#try-driver-licence-review) installed.

```sh
COPILOT_VERIFY_LITEPARSE_OCR=1 backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error --tb=short
(cd frontend && npm run build && npm test && VITE_GRAFANA=0 npm test)
```

**Untested** shared identity, external alert delivery, production load and live cost accuracy. The business window is independent of the history picker. Safety, model and pipeline panels remain service-wide.

## Earlier dashboard checks

[Setup and definitions](../MONITORING.md) · [Provisioned dashboard](../../monitoring/dashboards/operations.json) · [Tests](../../tests/operations/test_monitoring.py)

| Check | Outcome |
| --- | --- |
| Compose and rules | **Passed.** Compose resolved the three services. Promtool accepted the scrape configuration and four alerts. |
| Initial scrape | **Failed.** BusyBox served the snapshot without a content type. Prometheus reported the target down. |
| Corrected scrape | **Passed.** Configuring the Prometheus text fallback restored the target. Grafana returned data from Prometheus and all 22 panel expressions executed successfully. Snapshot age was about 15 seconds. |
| Access and display | **Passed.** The anonymous dashboard API call returned 401. Chrome signed in locally and rendered 25 contacts. The dashboard and exported Audit totals both showed 15 Demo and 10 Unknown across all stored tickets. |
| Snapshot tests | **Passed.** Two isolated SQLite tests checked the 60-second boundary, pending and acknowledged cases, missing measurements, private markers, cost conversion and replacement of the snapshot file. |
| Frontend | **Passed** production build with the flag enabled. The first browser run failed because the navigation test expected the default Admin tabs in both modes. |

Reproduce from the project root after setup.

```sh
docker compose -f monitoring/compose.yaml config -q
docker compose -f monitoring/compose.yaml exec -T prometheus promtool check config /etc/prometheus/prometheus.yml
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/operations/test_monitoring.py -q -W error
(cd frontend && VITE_GRAFANA=1 npm run build)
```

**Scope.** This is one external dashboard for a local operator. RideDesk restricts its shortcut to audit-authorised Admins. The incident board is available to Support, so the shortcut stays outside that board. Selected-window business totals, shared identity, external alert delivery, production capacity and failure injection for the four alerts remain **untested**. Existing release gates are unchanged.

**Regression passed.** After making the expected navigation conditional on the feature flag, the Chrome workflow passed with the Operations shortcut both enabled and disabled. All 375 backend tests passed with local OCR enabled.

```sh
(cd frontend && VITE_GRAFANA=1 npm test && npm test)
COPILOT_VERIFY_LITEPARSE_OCR=1 backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error --tb=short
```

### Operational city labels · 16 December 2026

FR-19 and NFR-09 passed locally. Earlier snapshots include the Demo fixture label. Audit and Grafana now group those tickets under Unknown. A live Prometheus query for all-time contacts returned Bengaluru 0, NYC 0 and Unknown 36, preserving the previous total of 25 fixture contacts and 11 unassigned contacts. Existing historical snapshots remain unchanged.

The dashboard JSON parsed successfully. All 38 checks passed with `LANGSMITH_MONITORING=false backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/operations/test_monitoring.py tests/operations/test_incidents.py tests/reviews/test_actions.py tests/drills/test_rollback.py -q -W error --tb=short`.

### Published contact coverage · 16 December 2026

FR-19 and NFR-09 follow-up. The previous 36-contact snapshot counted only Workbench tickets. After including published ordinary ticket events, the live all-time Prometheus query returned 2,880 Bengaluru contacts, 0 NYC and 36 Unknown. The Bengaluru seed contains 2,400 payment contacts and 120 in each of four other incidents. The 36 Workbench contacts have no registered operational city. The local snapshot and Prometheus agreed.

**Passed** · 38 checks with `LANGSMITH_MONITORING=false backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/operations/test_monitoring.py tests/operations/test_incidents.py tests/reviews/test_actions.py -q -W error --tb=short`. The regression covers replay, window boundaries, pending and restricted events, and disputes promoted to Workbench. The Grafana dashboard JSON parsed successfully. The rendered panel was not independently checked.

### RHC-018 Safety deadlines · 17 December 2026

FR-05, BR-08 and NFR-09. See [Safety panel definitions](../MONITORING.md#track-safety-deadlines) and the [RHC-018 policy](tasks/RHC-018-safety-triage-and-deadlines/EXPLANATION.md#1-initial-severity-and-deadlines).

| Check | Result |
| --- | --- |
| Synthetic database and API | **Passed.** 146 monitoring and Safety tests covered inclusive receipt and acknowledgement deadlines, a simulated late S1 commit with a timely receipt timestamp, missing commit timing, severity corrections, advisory referrals, deleted rows and seeded private markers. |
| Incident regression | **Passed.** 12 tests passed separately with warnings treated as errors. A combined run raised an intermittent SQLite connection finalization warning. |
| Grafana and Prometheus | **Passed.** Local Chrome rendered the policy, both deadline tables and all three queue panels. All five new data queries returned their expected series. Compose validation and Promtool configuration and rule checks passed. |
| Review completion and dispatch | **Untested.** Review timing uses the first acknowledgement. S1 follow-up and completed human investigations are not timed by the dashboard. |

```sh
LANGSMITH_MONITORING=false backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/operations/test_monitoring.py tests/tickets/test_intake.py tests/tickets/test_triage.py tests/tickets/test_safety_review.py tests/drills/test_outages.py -q -W error --tb=short
LANGSMITH_MONITORING=false backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/operations/test_incidents.py -q -W error --tb=short
docker compose -f monitoring/compose.yaml config -q
docker compose -f monitoring/compose.yaml exec -T prometheus promtool check config /etc/prometheus/prometheus.yml
```

### RHC-018 measured Safety latency charts · 17 December 2026

FR-05, BR-08 and NFR-09. The [Safety SLA charts](../MONITORING.md#track-safety-deadlines) replaced the in-dashboard policy table with rolling latency distributions and the oldest pending human action.

- **Passed.** 62 targeted tests. Synthetic observations included a 61-second S1 commit with a 58-second stored receipt, S3 acknowledgement at and after four hours, and ten minutes to first human classification. Tests checked the 24-hour cohort, absent observations, target values, soft-deleted cases and absence of private markers.
- **Passed.** Live Grafana returned local measured latency and queue ages for all five severity selections, with the configured routing and response target values. Local Chrome rendered the three time series and switched between S1, S3 and cases awaiting classification.
- **Untested.** Production traffic and human review completion. The response chart uses recorded acknowledgements or the first saved classification.

```sh
LANGSMITH_MONITORING=false backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/operations/test_monitoring.py tests/tickets/test_safety_review.py tests/tickets/test_intake.py tests/drills/test_outages.py -q -W error --tb=short
```

### Management overview · 17 December 2026

FR-19, NFR-09, FR-05 and BR-08. The [management overview](../MONITORING.md#read-the-dashboard) leads with immediate Safety workload, 24-hour S1 routing breaches and timing coverage, and overdue S2–S4 review. Customer impact, approval workload, access denials, event backlog and estimated model cost follow. Detailed Safety latency and operational panels are available in expandable rows.

- **Passed.** Local Chrome rendered the overview and expanded each of the three detail rows. All 48 dashboard PromQL expressions executed through Grafana. A query with simulated stale snapshot timing returned no headline KPI value. Compose validation passed.
- **Passed.** 69 targeted checks across three runs, with warnings treated as errors. The aggregate regression exercised recent and historical Safety observations, pending versus verified approvals, deleted tickets, recent API denials, recorded model costs and seeded private markers. A combined run raised an intermittent SQLite connection finalization warning. The split runs passed.
- **Untested.** Production-scale availability and cost. Evaluation accuracy, leakage and rollback outcomes are tracked in the [release evidence](index.md).

```sh
LANGSMITH_MONITORING=false backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/operations/test_monitoring.py tests/tickets/test_intake.py -q -W error --tb=short
LANGSMITH_MONITORING=false backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/operations/test_incidents.py -q -W error --tb=short
LANGSMITH_MONITORING=false backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/reviews/test_actions.py -q -W error --tb=short
docker compose -f monitoring/compose.yaml config -q
```

### RideDesk and Grafana source reconciliation · 17 December 2026

NFR-09 and SEC-03. The [Audit comparison view](../MONITORING.md#find-the-records-in-ridedesk) and the read-only Prometheus publisher use the same collector. The comparison uses the signed-in Admin's audit grant and active region. Source filters in Audit identify API denials, action decisions and service telemetry.

- **Passed.** Live RideDesk Audit and Grafana returned identical values for all 11 database-backed management KPIs in the same 24-hour window. The verification used existing records in the configured database.
- **Passed.** 67 targeted backend checks covered regional scope, audit access, refund reversals, incident counts, Safety, approval and private markers. The frontend build passed, and the Chrome test verified the optional comparison view and its business-window filter in an isolated database.
- **Untested.** Availability and scale in a production deployment. Snapshot freshness and scrape health are monitored in Grafana.

```sh
LANGSMITH_MONITORING=false backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/operations/test_monitoring.py -q -W error --tb=short
LANGSMITH_MONITORING=false backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/operations/test_incidents.py tests/tickets/test_safety_review.py tests/reviews/test_actions.py -q -W error --tb=short
(cd frontend && npm run build && npm test)
```

### Safety SLA comparison without a selector · 17 December 2026

**Passed.** Local Chrome rendered the Safety SLA comparison charts without a dashboard severity selector. Grafana executed all 49 dashboard expressions. The routing comparison returned the four configured targets, the response comparison returned the three configured review targets, and the oldest-pending chart returned all five queue groups. Compose validation passed. This layout change uses the existing database-backed snapshot series, so no application test suite was required.

### Synthetic operating rehearsal · 17 December 2026

**Passed.** The [operations rehearsal](../MONITORING.md#replay-a-synthetic-operating-day) recorded 71 labeled cases in the configured local demo database. The live RideDesk Audit displayed the rehearsal markers. The dashboard showed 159 contacts in the selected 24-hour window, including 50 new incident contacts, plus two incident groups, two verified simulated refunds and one confirmed late S1 route. All 11 database-backed management values matched a read-only calculation at the published snapshot time.

**Passed.** Re-running the command on the same UTC date left the existing batch in place. The isolated tests checked ticket count reconciliation, the independent refund decision and verification records, Safety outcomes and the absence of pending model advisory jobs for seeded reports.

An initial live comparison exposed a publisher running older contact-counting code. Reloading the publisher corrected the 50-contact difference. The rehearsal exercises simulated times and local effects. Production latency, throughput and financial impact remain **untested** by this exercise.

```sh
PYTHONPATH=backend backend/.venv/bin/python -m scripts.demo.seed_operations_rehearsal
LANGSMITH_MONITORING=false backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/operations/test_operations_rehearsal.py -q -W error --tb=short
LANGSMITH_MONITORING=false backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/operations/test_monitoring.py -q -W error --tb=short
```

### Refund approvals on the management overview · 17 December 2026

**Passed.** Live Grafana rendered two refund approvals in the rolling 24-hour window, matching the audited database at the published snapshot time. Eight monitoring tests passed. The approval aggregate regression covered duplicate audit records, approvals that were later verified or reversed, older approvals, rejections, and approvals for driver suspensions. Compose configuration validation passed.

### Rehearsal ticket numbering · 17 December 2026

**Passed** with `PYTHONPATH=backend LANGSMITH_MONITORING=false backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/operations/test_operations_rehearsal.py -q -W error --tb=short`. All 71 marked synthetic tickets have distinct numbered IDs. Replaying the date adds no tickets. Two simulated refunds remain verified.

**Passed** on a copy and the backed-up local demo. Renumbered 18 Safety and three refund tickets, updated linked records and recalculated the three synthetic proposal versions. Database integrity, foreign keys, pending proposal evidence and replay checks passed. Browser rendering after the repair was **untested**.
