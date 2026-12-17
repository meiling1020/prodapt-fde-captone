# RHC-034 · Locust burst with 1,000 Support agents

**17 December 2026 · Failed the client latency check.** All 1,000 virtual agents received valid replies, but even the fastest reply took 22.45 seconds. The [PRD §9](../../../PRD.md#9-non-functional-requirements) sets an 8-second copilot P95 target. This run exercised the production agent count on the local prototype. Sustained production capacity remains **untested**.

| Check | Observed | Result |
| --- | --- | --- |
| Concurrent virtual users | 1,000 distinct Support sessions released together | Passed |
| POST /chat | 1,000 completed, zero HTTP or response validation failures | Passed |
| Client P50 / P95 / maximum | 33.818 / 33.961 / 34.091 seconds | Failed the 8-second P95 comparison |
| Mean / minimum | 33.107 / 22.449 seconds | Measured |
| Throughput | 23.13 requests/s including ramp, 29.22/s over the 34.224-second burst | Measured |

Locust ran for about 43.27 seconds including user creation. The burst rate divides 1,000 by elapsed time from release to completion. Percentiles use unrounded client timings. Locust rounded both percentiles to 34 seconds. Client measurements include local scheduling, TLS and queueing. **Untested** for the exact NFR-02 interval from server acceptance to completion. This run did not isolate ingress delay or identify a bottleneck.

## Workload and replay

The [Day 34 SmartDesk exercise](../../../../../Week%207/Day34%20-%20LLM%20Deployment%20and%20Lifecycle/inclass/locustfile.py) uses HttpUser, weighted tasks, think time, response checks and headless CSV output. For this burst the [Locust workload](../../../../tests/drills/locust_agents.py) created 100 users per second and waited for all 1,000 before releasing one chat each. This tests simultaneous demand without measuring a sustained shift or simultaneous server execution.

The [pytest launcher](../../../../tests/drills/agent_wave.py) used one Uvicorn process, temporary SQLite, loopback HTTPS and a separate Locust process on the same Apple Silicon Mac. Backend Python 3.14.7, Locust 2.46.0 on Python 3.10.21, working tree based on e5c482d5. Each pre-seeded session had its own assigned ticket sharing the synthetic fare fixture. Login was excluded. Each response required HTTP 200, a nonempty answer, amount 100.00 and rules-only generation with vector search disabled.

From capstone with the [backend environment](../../../../README.md#quick-start), OpenSSL and loopback access, cache Locust first. The launcher runs uvx offline and removes temporary CSVs, credentials and database on exit.

```sh
uvx locust -V
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/drills/agent_wave.py -k burst -q -s --tb=short
```

Initial attempts were **blocked** by sandbox socket restrictions and then **failed** during database startup before traffic. After allowing loopback and passing a Path, pytest **passed** in 45.30 seconds. Its exit status checks completion and response validity. Evaluate latency separately.

## Remaining production evidence

The [earlier mixed drill](README.md) covered intake, GPS and safety with 50 agents. Its results cannot be combined with this burst to claim simultaneous capacity. OpenAI, local SLM, sustained 50,000 GPS updates/s, contact surge, 15-city traffic, availability and recovery under this load remain **untested**.

For the next run, separate the load generator from a production-like staging deployment, measure server acceptance and completion, and hold 1,000 active sessions with the lesson’s think time. Drive GPS independently at a fixed arrival rate and reconcile accepted, published and pending events. Record safety receipt times and provider-specific results alongside errors and resource use. See [production sizing](../../../ARCHITECTURES.md#6-production-sizing-and-operations).

## Mixed production targets · 17 December 2026

**Failed the client latency comparison and fell behind peak GPS input.** On the same local stack, the [mixed Locust workload](../../../../tests/drills/locust_production.py) scheduled one query per Support session over 30 seconds, seven reports per second from one Rider and one second of peak GPS input. All 1,542 requests passed HTTP and content checks. The last response arrived 36.124 seconds after release, excluding about 15 seconds of virtual user setup.

| Workload | Requests | Last dispatch / completion (s) | Client P50 / P95 / max (s) |
| --- | ---: | ---: | ---: |
| Chat | 1,000 | 29.964 / 36.124 | 6.182 / 8.590 / 8.993 |
| Reports | 210 | 29.851 / 31.879 | 1.160 / 2.119 / 2.283 |
| GPS batches | 332 | 0.997 / 1.977 | 0.449 / 0.785 / 1.927 |

- **Passed** for offered traffic. The client initiated 1,000 chats and 210 unique reports in 30 seconds, meeting the 33.33 queries/s and 6.94 contacts/s input assumptions. Responses continued beyond that window.
- **Failed** the 8-second client P95 comparison by 0.590 seconds. The server acceptance interval remains unmeasured.
- **Passed** for GPS reconciliation. The client initiated 50,000 points in one second. SQLite publication timestamps showed 26,576 by one second, leaving 23,424 outstanding. All 50,000 were stored and published by 1.940 seconds with zero reported duplicates or rejections. This one-second comparison measures backlog, not a separate PRD latency requirement.
- **Untested** for sustained peak capacity, 200,000 distinct drivers, 15 cities, two million daily trips, S1 timing during this mix, live models and production infrastructure. This replay compresses four-second samples from 331 full traces and 19 points of a final trace into one second.

The initial 125-point fixture failed trace validation before traffic. After restoring the expected 151-point trace length, the following check passed in 54.49 seconds with the synchronized burst deselected. The test enforces response checks and GPS reconciliation. Evaluate timing separately.

```sh
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/drills/agent_wave.py -k production -q -s --tb=short
```
