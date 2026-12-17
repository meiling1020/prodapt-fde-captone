# RHC-014 · Route reconstruction and fare calculation

13 December 2026 · FR-03, FR-04, BR-02, BR-03, BR-06 and BR-07 · Passed locally

The [Support agent](../../../../backend/app/agents/support.py) reads four [scoped tools](../../../../backend/app/tools/mcp_server.py). The [route service](../../../../backend/app/services/evidence/routes.py) orders samples and measures WGS84 legs. The [fare service](../../../../backend/app/services/evidence/fares.py) checks the policy, meter and payment before Support recommends an amount. The existing pyproj dependency moved into the runtime group so a demo install can measure distances.

## Observed results

- [C-101](../../../reference/FARE_AND_GPS.md#analyse-the-sample-fare-dispute) measured 13 km against 10 km planned. The synthetic INR tariff reproduced ₹640 billed and ₹500 justified. Subtracting ₹40 previously corrected left ₹100 for independent approval. The quote does not enter the calculation.
- The [offline pipeline](../../../../tests/verify_pipeline.py) predicted all ten v4 development cases before opening their answer file. Three refunds matched the exact expected amounts for detour, prior correction and cap. Clean travel, a rider change and a dispatch alternative produced no refund. A jump, gap, delay and pending charge went to review without amounts. The output checks excluded coordinates and raw person and payment IDs.
- [Boundary tests](../../../../tests/tickets/test_fares.py) covered equality and excess at both distance and delay thresholds, 80% coverage, 60-second gaps, shuffled and missing points, inconsistent meters, repeated notifications, multiple settlements and unmatched credits. The pipeline rejected changed policy clauses, city, version and expired coverage.
- [API tests](../../../../tests/tickets/test_dispute.py) and [MCP tests](../../../../tests/evidence/test_tools.py) checked permissions, case isolation, replay, revocation, privacy and stale reads. No action was executed.

## Reproduce locally

Use the [developer setup](../../../DEVELOPER_GUIDE.md) and [frozen development inputs](../../../DATA_GUIDE.md). Run from the capstone directory.

```sh
uv lock --project backend --offline
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/tickets/test_dispute.py tests/evidence/test_tools.py tests/tickets/test_fares.py tests/verify_pipeline.py -q -W error --tb=short
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error --tb=short
backend/.venv/bin/python ci/smoke.py
backend/.venv/bin/python ci/verify_smoke.py
git diff --check
```

**Passed** · The offline lock refresh succeeded after access to the local cache was granted. The focused suite passed 44 checks. The default suite passed 170 tests and overlaps the focused suite. Smoke passed. The intentional failure exited 1 and the corrected run exited 0 with digest `8facaca61f1ec38909224da1b8d6dbe413aac0ea3a3dbda0e1f9e844a5032f39`.

**Untested** · Holdout scoring remains reserved for RHC-029. These are deterministic synthetic checks. No OpenAI, local model, live payment, browser or production load run was needed. Policy lookup uses the linked reviewed tariff. Hybrid retrieval is [RHC-015](../../../TASKS.md).
