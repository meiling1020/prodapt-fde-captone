# RHC-011A · Implementation simplification

12 December 2026 · Passed locally · FR-01, FR-02, FR-05, FR-13 and EV-03

- [Intake and safety](../../../../tests/test_intake.py) retains all 14 original test functions. [Shared fixtures](../../../../tests/conftest.py) handle seeding, login and request headers for these tests, [access](../../../../tests/test_access.py) and [disputes](../../../../tests/test_dispute.py).
- The case summary moved from [authentication](../../../../backend/app/routers/auth.py) to [cases](../../../../backend/app/routers/tickets/ticket_workbench.py). GET still checks the session and assignment. Analysis and chat POSTs retain the origin guard.
- [Pipeline verification](../../../../tests/verify_pipeline.py) preserves both test functions and shares the first v4 development import. [Dataset verification](../../../../tests/verify_operations_dataset.py) remains independent. The [loader](../../../../scripts/operations_data.py) streams JSONL directly. A [separate CSV check](../../../../tests/test_ingest.py) covers quotes, decimal text and a malformed number.
- The [smoke check](../../../../ci/smoke.py) supplies the same file list to the [failure drill](../../../../ci/verify_smoke.py).

## Replay

Run from the capstone directory with the [local setup](../../../DEVELOPER_GUIDE.md#run-locally). Explicit verification needs the frozen datasets and local source files.

```sh
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/test_access.py tests/test_intake.py tests/test_dispute.py tests/test_ingest.py tests/verify_pipeline.py -q -W error --tb=short
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error --tb=short
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/verify_dataset.py tests/verify_pipeline.py -q -W error --tb=short
backend/.venv/bin/python ci/smoke.py
backend/.venv/bin/python ci/verify_smoke.py
git diff --check
```

54 focused tests, 138 regressions and 20 explicit checks passed. Suites overlap. All four frozen versions passed verification. The local smoke check passed, the temporary intentional failure exited 1 and the corrected copy exited 0. Corrected build digest was `5507e7546182710c57f635dddc6778f073c12a69a2c3d423c0fc56304e8e5ddf`. Hosted CI remains untested.
