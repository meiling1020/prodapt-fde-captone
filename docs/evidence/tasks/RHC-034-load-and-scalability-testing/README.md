# RHC-034 · Local load and recovery

**Passed locally on 15 December 2026.** The mixed run completed 1,000 ticket submissions, 50 concurrent authenticated copilot users and 3,624 live GPS samples in **11.892 seconds**. All measured requests succeeded. [PRD timing and scale targets](../../../PRD.md#9-non-functional-requirements)

## Workload and results

One FastAPI process ran in-process through HTTPX ASGI on macOS 26.6, arm64 with 10 logical CPUs, Python 3.14.7 and SQLite 3.54.1 in WAL mode. Setup and sign-in were outside the measured run. One synthetic Rider session sent unique, idempotency-keyed submissions with up to 12 in flight. Fifty separate Support sessions each ran a chat and dispute analysis on their assigned ticket. The tickets shared a synthetic fare and trip fixture. Copilot used the real read-only MCP path, keyword policy search and rules-only generation. Four ingestion requests at a time each sent one 151-point GPS trace with a four-second sampling interval.

| Workload | Completed | Peak in flight | P50 | P95 | Max | Rate | HTTP errors |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Single-request intake baseline | 64 | 1 | 2.2 ms | 3.6 ms | 8.3 ms | 399.2/s | 0 |
| Mixed ticket intake | 1,000 | 12 | 32.2 ms | 275.6 ms | 1,101.5 ms | 84.1/s | 0 |
| Copilot chat | 50 | 50 | 1,280.9 ms | 1,549.9 ms | 1,590.5 ms | 31.4/s | 0 |
| Dispute analysis | 50 | 50 | 1,693.0 ms | 1,857.4 ms | 1,890.1 ms | 23.5/s | 0 |
| GPS ingestion | 24 batches | 4 | 169.6 ms | 285.4 ms | 349.4 ms | 22.1 batches/s, about 3,331 samples/s | 0 |

Request timing starts at client dispatch and ends on the completed response. Each rate uses that workload's first dispatch through its last response. Protected server traces measured chat P95 of 1,323 ms and maximum dispute analysis of 1,664 ms through evidence verification. The observed chat P95 was below 8 seconds and every dispute completed within 30 seconds, including request overhead.

### S1 and GPS under load

- One S1 report entered while both ticket intake and copilot requests were in flight. Ingress to validation took **41.959 ms**, validation to durable commit took **120.583 ms**, and ingress to durable commit took **162.542 ms**. The database confirmed one restricted S1 receipt and audit event within the original 60-second deadline. A retry reused the same ticket and Support could not open it. Human acknowledgement was still empty.
- All 1,000 intake response IDs had matching durable receipt audit records. GPS publication lag was **16.615 ms P50**, **136.487 ms P95**, and **231.263 ms max** for the 3,624 live points. Reconstruction recovered the full event order and complete traces.
- The drill interrupted a separate 151-point batch after durable acceptance and before publication. Startup published all 151 pending points with **5.756 ms P95** measured receipt-to-publication lag. Replaying all **3,775** points returned only duplicates and preserved every reconstructed evidence version.

### First bottleneck and corrections

| Run | Result |
| --- | --- |
| Original mixed workload | **Failed.** The run was interrupted after about 122 seconds without a mixed result. A bounded reproduction sampled stacks at eight seconds and found the asyncio thread and worker threads waiting in SQLAlchemy connection checkout. It hit the 24-second diagnostic limit. Request sessions held connections while MCP tried to open its own, and citation revalidation could need an additional connection. |
| After shortening session lifetimes | **Failed.** All measured HTTP requests succeeded, but GPS publication timestamps could precede receipt by up to 50.893 ms. The publication clock was sampled before SQLite granted the writer lock. |
| After both fixes | **Passed.** Support releases its read connection before MCP runs. Initial MCP binding runs in a worker, and policy revalidation uses a fresh transaction on the same session. Ingestion stamps each batch after acquiring the SQLite writer lock. The first intake write took **119.481 ms at P95** under mixed load versus **0.023 ms** with one request in flight. SQLite reported zero busy or locked errors. This statement duration includes work as well as any lock wait. |

## Replay and limits

```sh
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/drills/load.py -q -s -W error --tb=short
```

The command prints aggregate counts, timings and status codes. It leaves report content, GPS coordinates and protected ticket identifiers out of the evidence. This was a local burst with shared synthetic evidence. Live model performance, network and multiworker contention, sustained production GPS capacity and availability remain untested. [Load drill](../../../../tests/drills/load.py)

**Backend regression passed.** `backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error --tb=short -rs` passed 361 tests and skipped the optional LiteParse/OCRia-nano check.
