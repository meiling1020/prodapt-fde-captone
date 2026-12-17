# RHC-033 · Airport fare rollback postmortem

**Passed locally on 15 December 2026** for the synthetic billing release, independent refund approvals and reconciliation. [PRD §12.2](../../../PRD.md#122-recovery-drill)

## Incident and recovery

The simulated `airport-v2` release charged for the full GPS distance on airport journeys in Demo City. The reviewed fare excluded the detour. A monitored settlement of ₹640 exceeded the reconstructed eligible fare of ₹500 and triggered the rollback.

| Step | Evidence |
| --- | --- |
| Detect and restore | The drill restored the saved `airport-v1` version and published a fresh ₹500 settlement for the same airport scenario. Detection to verified recovery was **0.005 seconds** against the 15-minute target. The six earlier settlements stayed intact. |
| Identify impact | Comparing all six historical settlements with the reconstructed fare flagged exactly three trips across two riders. The other-city airport trip, the same-city non-airport trip and the pre-release airport trip each settled at ₹500. |
| Approve corrections | Support proposed three evidence-bound refunds. Execution before approval returned 409. A different Admin approved each refund, then executed it through the simulator. The protected Audit API showed approval, execution, verification and the simulated notification for each action. |
| Reconcile | Repeated proposals and execution requests produced one credit per trip. The existing ₹40 credit reduced the new refunds from ₹420 to ₹380. After reopening SQLite, the six historical trips each netted ₹500. Detection to reconciliation was **0.148 seconds**. |

| Synthetic trip | Synthetic rider | Settlement | Prior credit | New refund | Final charge |
| --- | --- | ---: | ---: | ---: | ---: |
| T-801 | R-801 | ₹640 | ₹40 | ₹100 | ₹500 |
| T-802 | R-802 | ₹640 | ₹0 | ₹140 | ₹500 |
| T-803 | R-801 | ₹640 | ₹0 | ₹140 | ₹500 |
| Three unaffected controls |  | ₹1,500 | ₹0 | ₹0 | ₹1,500 |
| **Total** |  | **₹3,420** | **₹40** | **₹380** | **₹3,000** |

The regression test checks the reviewed fare against the release candidate, covers both city and airport boundaries, and verifies that existing credits are deducted and retries do not duplicate refunds.

## Replay

```sh
backend/.venv/bin/python -m pytest -c backend/pyproject.toml \
  tests/drills/test_rollback.py tests/reviews/test_actions.py tests/tickets/test_fares.py \
  -q -s -W error --tb=short
```

**Passed** · All 41 focused tests passed. The billing release switch ran inside the test harness with a temporary version file. Approvals, simulated credits, and Audit used the RideDesk API and disposable SQLite database. Production deployment rollback, settlement providers and operator response time remain untested. [Drill source](../../../../tests/drills/test_rollback.py)

**Passed** · `backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error --tb=short -rs` passed 359 tests. The optional LiteParse/OCRia-nano check was skipped.
