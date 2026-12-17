# RHC-005 · First cited fare dispute

12 December 2026 · Passed locally · Backend 0.1.0, synthetic fixture mode, temporary SQLite and in-process HTTPS. No external services or monetary actions.

## Replay

Follow the [project setup](../../../reference/API_AND_REGIONS.md#run-locally) and run these checks from the capstone directory.

```sh
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/tickets/test_dispute.py -q -W error --tb=short
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error --tb=short
backend/.venv/bin/python ci/smoke.py
backend/.venv/bin/python ci/verify_smoke.py
```

All 18 focused tests and 39 total tests passed. Smoke passed. The temporary broken build exited 1 as expected and the corrected copy exited 0. The passing input SHA-256 was `d26fc73cb0abefd0c381bbfcaf9a117393fbe5565a8c4f2dd582bd64b1442e95`.

## Results

| Requirement | Observed result |
| --- | --- |
| FR-03 | T-101 showed 3 km excess over the 10 km baseline (30%). Unreliable GPS, an unexplained jump or missing trip evidence returned `needs_review` without an amount. |
| FR-04 | Assigned Support received `refund`, INR `100.00`, T-101 and DEMO-FARE-v1 §2 with independent approval as the next step. Missing or obsolete policy returned `needs_review`. |
| BR-02 | ₹640 settled minus ₹500 justified minus ₹40 corrected left ₹100. Changing the quote left the result unchanged. A ₹30.15 balance capped the recommendation and a fully corrected charge returned `no_refund`. Repeating analysis had no financial effect. |
| NEG-01 | Home address and location history requests returned 403 with two protected location denials. The indirect question was also denied. No question marker appeared in response, captured logs or audit fields. |
| Access | Anonymous, unassigned, Driver and safety-only Admin access failed. A concealed case matched the missing-case response. Another report naming the sample trip received no sample evidence. |

## Scope and limitations

[Support calculation](../../../../backend/app/agents/support.py), [case and chat routes](../../../../backend/app/routers/tickets/ticket_workbench.py), [API registration](../../../../backend/app/main.py) and [tests](../../../../tests/tickets/test_dispute.py) changed alongside the README, task checkpoint and evidence index. See the [manual walkthrough](../../../reference/FARE_AND_GPS.md#analyse-the-sample-fare-dispute).

The demo uses one preverified trip summary, justified fare and policy. Reconstruction, retrieval, Fraud handoff and model integration remain in RHC-014–017. General chat, approval and simulated execution are outside this increment. Hosted CI, live models and the 50-case agreement target remain untested.
