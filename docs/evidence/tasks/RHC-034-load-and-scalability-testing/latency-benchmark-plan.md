# Latency benchmark plan and run log

**17 December 2026 · Future experiments untested**

Use this plan with the [improvement backlog](latency-improvements.md). Preserve the [original Locust results](locust-production-scale.md) when adding runs.

## Mixed workload baseline

| Endpoint | P50 | P90 | P95 | Comparison goal |
| --- | ---: | ---: | ---: | --- |
| Chat | 6.182 s | ~8.50 s | 8.590 s | P90 ≤6 s, P95 ≤8 s, P99 ≤10 s |
| Reports | 1.160 s | ~2.00 s | 2.119 s | P95 ≤1 s |
| GPS batch | 449 ms | ~650 ms | 785 ms | P95 ≤500 ms |

P90 values are rounded Locust console estimates. P50 and P95 use client timings. Only the chat P95 threshold above comes from [PRD §9, NFR-02](../../../PRD.md#9-non-functional-requirements). Measure server acceptance through completion separately for that requirement. The remaining latency goals are proposals.

The first second saw 50,000 GPS points dispatched and 26,576 published. All were published by 1.940 seconds. Track the first-second count as a diagnostic. Test sustained 50,000 points/s separately with backlog and recovery measurements.

## Repeatable comparison

1. Use the [launcher](../../../../tests/drills/agent_wave.py) and [existing setup and replay instructions](locust-production-scale.md#workload-and-replay). Record commit, hardware, versions, worker count, database, cache state and provider mode. Keep synthetic inputs and resource limits fixed.
2. Run the baseline and each single change at least three times. Use the production selector for the mixed cycle of 1,000 chats and 210 reports over 30 seconds with 332 GPS batches in the first second. Run the burst selector separately for synchronized chats. Keep those results separate.
3. Save sanitised console aggregates before temporary CSV cleanup. Record per-endpoint P50/P90/P95/P99/max, errors, offered and completed rates, CPU, memory, queue depth and stage timings. Compare median and range of run-level P95 values. Inspect individual runs for regressions.
4. Reconcile accepted, published, pending and duplicate points. Require zero lost events and duplicate effects. Check response correctness, access denials, audit completeness and S1 timing in dedicated checks. The current mixed run does not exercise S1.
5. For sustained testing, extend the generator to repeat cycles with fresh event IDs on isolated staging. Record duration and achieved dispatch rate. Report rules-only, fixture, OpenAI and local SLM results separately. Mark missing measurements untested.

## Append one record per run

| Date and commit | Scenario and change | Endpoint | P50 / P90 / P95 / P99 / max | Errors and throughput | Status and evidence |
| --- | --- | --- | --- | --- | --- |
| 17 Dec 2026 · 56eb2346 | Mixed baseline, rules-only | Chat | 6.182 / ~8.50 / 8.590 / ~9.00 / 8.993 s | 0 errors, 1,000 chats offered over 30 s | [Failed client P95 comparison](locust-production-scale.md) |

Use passed, failed, blocked or untested for each check. Link the corresponding resource, queue, safety and reconciliation results. Explain skipped checks and preserve failed runs.
