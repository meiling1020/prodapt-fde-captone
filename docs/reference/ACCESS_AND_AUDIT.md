# Access, privacy and audit

[Developer index](../DEVELOPER_GUIDE.md)

Run commands from the capstone directory unless specified.

## Review the audit trail

1. Analyse **TKT-101** as **OP-01**. To record an approved action, propose the refund and approve it from the separate **ADM-01** session.
2. Open **Audit** as **ADM-01** and select **View trace** on a **TKT-101** event. Read the linked events in chronological order. Ticket intake, analysis, model mode and action events share a trace ID. Published evidence and incident correlation appear when those stages record linked events.
3. Select **Back to recent events** to see access denials and licence reveals too. Open **Metrics** to review [Grafana metrics](../MONITORING.md) in a separate tab. [API and metric definitions](#read-the-audit-feed)

If Audit asks for the updated API, restart `npm run api` from `frontend/` and click **Retry**.

## Agent monitoring checks (NFR-09, SEC-03)

From capstone, run the offline checks with exports disabled.

```sh
LANGSMITH_MONITORING=false backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/operations/test_agent_monitoring.py tests/evidence/test_fraud.py tests/tickets/test_fares.py tests/tickets/test_safety_review.py tests/reviews/test_compliance.py -q -W error
```

16 December 2026 · **Passed** 75 checks including nested Fraud graph spans, synthetic exception and
credential canaries in [monitoring tests](../../tests/operations/test_agent_monitoring.py).
**Passed** live LangSmith readback of one synthetic Fraud graph with
both GPS nodes and a mismatched synthetic handoff. API and frontend proxy
health checks returned OK. **Untested** optional LiteParse OCR (opt-in flag
off), other live workflows and live model quality.

## Data contracts and agent permissions

The [RHC-007 contracts](../../backend/app/contracts.py) validate internal records before ingestion. The existing Rider form shares the ticket type. These contracts add no public endpoint or database migration.

| Record | Rules and extensions to PRD §8.1 |
| --- | --- |
| Trip | Supply pseudonymous party IDs, currency, provenance and evidence version. Use offset-aware timestamps and decimal strings for money. Times normalise to UTC. Monetary amounts retain their currency and allow up to two decimal places. Normal exports omit precise coordinate pairs. |
| Ticket | Use the routed type and access label. Keep the original description restricted. Include assignment, evidence version and an optional policy version. A missing trip needs follow-up. Safety tickets can await severity review or assignment. An unassigned ticket grants no tool access. |
| Action | Link a UUID to a ticket and include impact, policy clause and version. Refunds require positive money and currency. A temporary suspension uses `deactivate_driver`. Approved and subsequent successful states require a different approver. Only the production disclosure contract requires a legal reference. Validation cannot approve or execute an action. |
| Denial | Record UTC time, action, resource type and reason code. Leave unknown actors unset and omit unauthorised references. The protected audit feed includes read denials and existing workflow history. |

Use `validate_links` on a complete record set to check unique IDs and trip and ticket references. Keep evaluation answers in separate offline fixtures. Unknown fields are rejected. Keep raw inputs and detailed validation errors out of logs.

## Shared read-only MCP tools

After [backend setup](API_AND_REGIONS.md#run-locally), the backend can open an in-process [MCP session](../../backend/app/tools/mcp_server.py) using the locked Python SDK. No additional listener or API key is required. The backend binds one signed-in session, task, specialist and assigned ticket to each connection. Tool arguments cannot select another user or widen access.

| Backend-selected task | Available reads |
| --- | --- |
| Support fare dispute | `trip_summary`, `route_summary`, `fare_breakdown`, `payment_status`, `policy_search` |
| Fraud GPS investigation | `route_summary`, `gps_consistency` |
| Safety review | `classify_safety_report`, `get_safety_policy`, `get_safety_case_status` |
| Driver Compliance review | `driver_profile`, `licence_ocr` |

The [permission checks](../../backend/app/security/scopes.py) apply on every call. Reassignment, revoked access or a changed evidence version invalidates the old binding. Reopen the session after changes. Only published evidence is visible. A late payment invalidates earlier results after publication. The protected audit table stores the time, known actor, tool and outcome. No tool can change a ticket, approve a refund or execute an action.

Run the small MCP suite without downloads after installing the locked dependencies.

```sh
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/evidence/test_tools.py -q -W error --tb=short
```

The [pipeline suite](../../tests/verify_pipeline.py) also checks all ten v4 development disputes. Support checks the route first. TKT-101 continues through all five tools. The jump ticket goes straight to Fraud. Safety Agent guidance uses the separate protected review path. Licence OCR uses the separate protected compliance review path. Direct safety escalation continues without MCP. See [RHC-013 evidence](../evidence/tasks/RHC-013-read-only-mcp-tools/README.md).

## Local privacy boundaries

The [privacy helpers](../../backend/app/security/privacy.py) operate after access checks. A protected trip contains only the existing rider alias, a driver token and approved zone IDs. Unknown areas stop export. Keep saved places, exact points and identity mappings restricted. Token generation requires a stable secret key of at least 32 random bytes supplied by a trusted caller. Separate driver, contact, licence, registration and payment tokens prevent cross-field matches. Tests use temporary keys. The initial fare fixture and safety queue work without the payment token key.

The Support fixture quotes a reviewed fare clause. The local text helper reduces other untrusted text to a single known topic or withholds it. Topic tags confer no permissions. Metadata is rebuilt from approved fields. Telemetry receives a fixed event code. These helpers do not replace direct safety triage.

[Image protection](../../backend/app/security/images.py) uses a trusted mapping from approved file digests to reviewed synthetic layouts. It strips metadata, obscures the fixed face and plate regions on the vehicle fixture and covers the licence identifier rows on generated documents. Unknown layouts or changed images cannot be exported. Keep originals local for restricted processing and OCR. General image detection and downstream service integration remain open.

See [privacy evidence](../evidence/tasks/RHC-009-privacy-masking-and-sanitisation/README.md) for the local checks and limits.

## Read the audit feed

- `GET /audit` requires an Admin session with the `audit` grant. Use `limit` to fetch 1–100 recent events and `ticket_id` to select an exact ticket, for example `/api/audit?ticket_id=TKT-101` from the signed-in RideDesk browser.
- Filter by exact `area`, `actor_id`, `outcome`, `ticket_id` and `day` (YYYY-MM-DD). The API defaults to UTC. The UI sends `local_day=true` to use New York calendar days for NYC and Bengaluru calendar days otherwise. The `event` filter matches part of an event name, including names entered with spaces. Filters combine before the result limit. The **Tab** column and filter use the API field `area` to identify the workflow inferred from stored metadata. Licence OCR and the driver profile lookup performed during licence review both appear under **Licence reviews**, including denied calls. It cannot establish which page was open. Unclassified events appear under System.
- **View trace** temporarily removes other filters to show up to 100 linked ticket events in chronological order. **Back to recent events** restores the filtered list.
- The source and numeric ID identify an event. A stable trace ID connects recorded ticket intake, evidence publication, incident matches, dispute analysis, model attempts and sensitive actions. Access, tool and reveal events without a safe ticket reference appear in the unfiltered feed. Historical audits remain readable. Trace measurements start when the updated backend runs.
- Audit requests `include_metrics=false` for events and the selected ticket reference only. With metrics enabled, the combined view returns aggregate metrics and a regional view returns only that region's city counts. Use `window=all`, `1h`, `24h` or `7d` for the city breakdown. The window uses ticket creation time for Workbench tickets and event time for imported contacts. The [Grafana guide](../MONITORING.md) describes the matching incident filter.
- City counts include Workbench tickets and published support contacts grouped by their trip’s registered city. Imported contacts already represented in Workbench count once. Refund rate is the share of tickets with an active simulated refund. Local fixtures and trips outside Bengaluru and NYC count under Unknown. Resolution time runs from ticket creation to its first verified action. Safety time runs from validated intake to durable queue receipt.
- Pipeline health shows pending event count, oldest pending age, last publication time and recorded storage errors. Model usage counts attempts by provider and outcome. Reported tokens are summed when available. OpenAI cost uses the configured upper rate and is an estimate. Any unavailable measurement is shown as unmeasured.
