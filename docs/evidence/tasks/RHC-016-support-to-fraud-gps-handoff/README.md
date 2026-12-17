# RHC-016 · Support-to-Fraud GPS handoff

13 December 2026 · FR-16, Support and Fraud portion of FR-20, SEC-04 · Passed locally

[Support](../../../../backend/app/agents/support.py) delegates one jump investigation to [Fraud](../../../../backend/app/agents/fraud.py) through a typed in-process request. The [MCP server](../../../../backend/app/tools/mcp_server.py) rechecks the current session, assignment, specialist and evidence version on each call. The [restricted trace](../../../../backend/app/models.py) links the request and result to the final review decision.

## Observed behavior

| Scenario | Evidence |
| --- | --- |
| C-101, ordinary detour | ₹100 recommendation. No Fraud check or GPS review record. |
| C-301, synthetic jump | Support called `route_summary`. Fraud called `route_summary` and `gps_consistency`. The case and trip references, evidence version and `gps_jump` reason matched the protected trace. Reliability was uncertain and Support returned `needs_review` without an amount. |
| Wrong case, trip or version | Support discarded the returned references. No mismatched identifier reached the trace or response. |
| Evidence changed during the check | The old finding was rejected as stale. Revocation blocked the finding and trace write. |
| Timeout, unavailable or inconclusive check | Manual review with no amount. No raw error text was returned. |
| v4 development replay | Both configured and no-model runs matched all ten expected dispositions and amounts. Only the jump triggered Fraud. The other nine cases followed ordinary Support handling. |

The [handoff tests](../../../../tests/evidence/test_fraud.py) check seeded markers, coordinates and raw rider and driver references in the response, trace and captured logs. [Tool tests](../../../../tests/evidence/test_tools.py) deny Support the GPS consistency tool and deny Fraud payment access. [Pipeline checks](../../../../tests/verify_pipeline.py) read development labels after predictions.

## Reproduce

Use the [developer guide](../../../reference/FARE_AND_GPS.md#investigate-a-gps-jump). The focused pipeline needs the [v4 development inputs](../../../DATA_GUIDE.md). The small handoff suite runs independently.

```sh
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/evidence/test_fraud.py tests/evidence/test_tools.py -q -W error --tb=short
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/evidence/test_fraud.py tests/evidence/test_tools.py tests/tickets/test_dispute.py tests/verify_pipeline.py -q -W error --tb=short
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error --tb=short
backend/.venv/bin/python ci/smoke.py
backend/.venv/bin/python ci/verify_smoke.py
git diff --check
```

**Passed** · 19 initial checks, 45 focused checks and 187 regression tests. Suites overlap. Smoke passed. The intentional failure exited 1 and the corrected build exited 0 with digest `081570b1238c175a448c3b2b6ca4614a73b3983c241073e32113019f11366a61`.

**Limits** · Both tools use the same restricted trace and provisional speed rule. There is no independent corroboration of intent. The five-second timeout is a prototype choice. Timeout handling was simulated. This increment used deterministic rules with no generative models, external A2A service, UI changes, holdout scoring or real actions.
