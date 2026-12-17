# RHC-039 · GPS jump patterns

17 December 2026 · [How GPS detection works](EXPLANATION.md) · [FR-16](../../../PRD.md#51-one-gps-anomaly-investigation-fr-16) · [Operator guide](../../../reference/FARE_AND_GPS.md#investigate-a-gps-jump)

The [restricted route processor](../../../../backend/app/services/evidence/routes.py) uses event time and WGS84 geodesic distance. A leg must exceed the existing 100 m/s prototype threshold to trigger investigation. The additional checks describe the trace without attributing intent. They use one GPS source. A second independent location source and field calibration remain untested.

| Synthetic input | Expected result |
| --- | --- |
| One remote middle sample | Both adjacent legs exceed the threshold. Travel between the neighbouring observations is plausible over their combined time. Record `isolated_spike`. |
| Two separated outliers or a displaced segment | At least one plausible leg separates the jumps. Record `separate_jumps`. |
| Single endpoint jump, consecutive fast legs without a plausible bypass, or missing samples across the affected span | Keep the generic jump finding and withhold the pattern. |
| Verified dispatch detour | Retain the verified baseline without a GPS alert. |
| Longer, consistent TKT-101 route | No Fraud handoff. The ordinary fare decision remains ₹100. |
| Invalid pattern or contradictory leg count | Return an inconclusive result without repeating the tool data. |
| Stale or mismatched case binding | Withhold the pattern and amount. Revoked access also blocks the finding. |

The [Fraud agent](../../../../backend/app/agents/fraud.py) checks the scoped tool result. [Support](../../../../backend/app/agents/support.py) rechecks assignment and evidence before recording the protected finding. The Workbench explains the pattern through the existing analysis response. A flagged trace remains in manual review. The bypass check never repairs the trace or changes the measured distance. No model decides the disposition.

## Verification

Run from the capstone directory with the project environment, MiniLM and local OCR assets provisioned.

```sh
PYTHONPATH=backend LANGSMITH_MONITORING=false backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/evidence/test_fraud.py tests/evidence/test_tools.py tests/tickets/test_fares.py tests/tickets/test_dispute.py tests/evidence/test_handoff_evaluation.py tests/test_journeys.py -q -W error --tb=short
PYTHONPATH=backend COPILOT_VERIFY_LITEPARSE_OCR=1 LANGSMITH_MONITORING=false backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests tests/evaluation.py -q -W error --tb=short
```

**Passed locally.** The focused run passed 109 tests. The full OCR-enabled backend and evaluation run passed 547 tests with no skips, including seeded privacy checks. The initial 99-case run reported failed LangSmith summary exports. Both final runs disabled monitoring. Remote telemetry, browser rendering, live providers and promotion of this source revision were untested. The [existing staged build](../RHC-036-release-packaging-and-verification/README.md) predates these changes.
