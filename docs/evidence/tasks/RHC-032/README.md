# RHC-032 · Outage and recovery drill

**Passed locally with fault injection on 15 December 2026.** The drill used synthetic reports and GPS points, disposable SQLite databases, a local Chroma index and scripted model HTTP responses. [PRD §12.1](../../../PRD.md#121-failure-scenarios)

| Scenario | Verified result |
| --- | --- |
| Primary unavailable, then both models unavailable | The fare API returned `local_slm`, `rules_only`, then `openai` after the simulated primary recovered. The ₹100 recommendation, citations and next step were identical in all three responses. The API reported each mode and omitted the model note during rules-only operation. |
| MCP outage alone and with both models down | Each report produced one durable S1 receipt and one queue audit event. Support could open neither the ticket nor the queue. Safety could still see the queue when guidance returned 503. Two MCP rechecks after recovery reported the same severity and deadline. Intake retry preserved the receipt, and human acknowledgement stayed empty. |
| Reviewer absent, inactive or revoked | Intake queued the report without an eligible owner. An eligible Safety Admin could claim it and then acknowledge it explicitly. Retrying both actions preserved the original receipt and wrote one audit event for each action. |
| Chroma unavailable | Keyword search returned `RD-PAY-BLR-v1-02`. Re-indexing restored a missing vector, removed a retired record and reconciled all 55 clauses across 13 PDFs. The same citations returned in hybrid mode. Support was denied restricted Safety policies during and after the outage. |
| GPS backlog and restart | Accepted and published 151 unique events. Pending events stayed invisible until publication. The replay recognised all 151 as duplicates, and a second drain published zero. The reconstructed point order and evidence version matched before and after the replay. Maximum acceptance-to-publication lag was **5.422 ms** in this run. |

### Durable S1 receipt timing

The test verified protected validation and queue timestamps in SQLite after reopening the connection, including the original 60-second deadline. The table measures through commit using the middleware's ingress clock and the intake handler's validation clock. It contains only relative timings.

| Fault | Ingress to durable commit | Validation to durable commit |
| --- | ---: | ---: |
| MCP only | 5.293 ms | 1.910 ms |
| MCP and both models | 4.320 ms | 1.530 ms |

### Replay

Run from the capstone root.

```sh
backend/.venv/bin/python -m pytest -c backend/pyproject.toml \
  tests/drills/test_outages.py \
  tests/test_intake.py::test_pending_safety_assignment \
  tests/test_review_screens.py::test_claim_and_acknowledge_preserve_receipt \
  -q -s -W error --tb=short
```

**Passed** · 11 cases on local macOS with Python 3.14.7. The scripted transport handled fare assistance and the background worker's seeded ordinary ticket separately. Injected provider and dependency error text stayed out of API responses and application logs.

**Passed** · The full backend command `backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error --tb=short -rs` ran 351 passing tests. The optional LiteParse/OCRia-nano check was skipped.

**Untested** · Live OpenAI and local SLM failover, hosted outages and production backlog or latency. The Chroma drill used deterministic test embeddings. [Drill source](../../../../tests/drills/test_outages.py)

## Safety worker shutdown

**Failed intermittently** · The GitHub feature-branch smoke run flagged the home-address denial test. The separate PR run passed on the same commit. The sanitized smoke summary identifies the failing test and phase.

**Reproduced and fixed locally** · Pausing a Safety worker database read across application shutdown let the read finish after engine disposal and produced an unclosed SQLite connection warning. Shutdown now signals the worker and awaits its in-flight operation before disposing the engine. The regression failed on the previous implementation and passed after the fix.

**Passed** · The shutdown regression and denial suite passed together with `python -m pytest -c backend/pyproject.toml --rootdir . tests/test_safety_review.py::test_shutdown_waits_for_safety_storage tests/test_denials.py -q -W error --tb=short` (11 tests). The full `python ci/smoke.py` command passed with Python 3.14.

**Passed** · The Chrome workflow exercised API stop and restart with the new shutdown logic.
