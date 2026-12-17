# P90 and P95 improvement backlog

**17 December 2026 · Proposed · Untested**

The [mixed Locust run](locust-production-scale.md#mixed-production-targets--17-december-2026) recorded chat P95 of 8.590 seconds. Reaching 8 seconds requires a 0.590-second reduction, about 7%. The run did not identify the cause. Start with measurement, then choose one experiment at a time using the [benchmark plan](latency-benchmark-plan.md).

## Experiments in priority order

| Priority | Experiment | Evidence to look for |
| --- | --- | --- |
| P0 | Measure ingress, validation, queue wait, connection checkout, SQLite write wait, MCP calls, retrieval, revalidation and response completion. Collect CPU, memory and event-loop delay. | Compare slow requests with typical requests. Use per-request timings because stage percentiles cannot be added to obtain total P95. |
| P0 | Compare chat with and without the GPS burst. If contention is material, move [request-time draining](../../../../backend/app/routers/operations/incidents.py) to a bounded worker using the [durable ledger](../../../../backend/app/services/operations/ingest.py). | Compare chat latency, GPS acknowledgement time, publication lag and backlog recovery. A faster acknowledgement alone does not demonstrate faster publication. |
| P0 | Profile synchronous database work in [Support](../../../../backend/app/agents/support.py). If it blocks the event loop, move complete short session scopes into bounded worker threads. Release connections before waiting on tools. | Check event-loop delay, connection waits and SQLite lock time. Avoid sharing sessions across threads. |
| P1 | Measure repeated MCP reads and [BM25 index construction](../../../../backend/app/services/evidence/search.py). Reuse permitted data within a request or cache the index only if rebuilding is costly. | Compare cold and warm runs. Key indexes by authorised document set, permission scope and policy and evidence versions. Test revocation, content changes and cross-ticket isolation. |
| P1 | If telemetry competes for writes, batch non-critical metrics separately. | Compare writer wait and telemetry lag. Keep mandatory audit and safety records durable. |
| P2 | Evaluate PostgreSQL, partitioned ingestion and horizontal workers in a separate [production environment](../../../ARCHITECTURES.md#6-production-sizing-and-operations). | Measure sustained throughput, backlog recovery and contention across workers. Keep the SQLite baseline for comparison. |

## Safeguards and updates

Acknowledge GPS only after commit. Test interruption, restart, duplicate replay and stale evidence. Keep S1 routing independent of workers and verify restricted queue receipt within 60 seconds. Recheck current user and agent permissions on every MCP call and verify evidence and citations before display.

For each experiment, append the date, commit, hypothesis, measured result, decision and link to the run record. Retain unsuccessful experiments. Use aggregate timings and omit request bodies, credentials, coordinates and protected identifiers.
