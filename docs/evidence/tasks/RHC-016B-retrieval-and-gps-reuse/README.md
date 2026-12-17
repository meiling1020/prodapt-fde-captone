# RHC-016B · Retrieval, GPS and ingestion

13 December 2026 · Passed locally · Baseline `22db9513`

## What changed

- **FR-04, FR-07 and SEC-09** · [Fare tests](../../../../tests/verify_pipeline.py) checked all ten v4 development outcomes in the configured and forced BM25 runs. Both matched expected decisions and amounts. The meter checks the full policy. Ranking considers all six NYC clauses and displays up to two. The demo keeps its single clause and ₹100 recommendation.
- **FR-16, FR-20 and SEC-04** · [GPS tests](../../../../tests/evidence/test_fraud.py) verify that the two agents share one measurement per analysis. The jump produces two implausible legs and requires human review. A changed evidence version blocks the old read and triggers a fresh reconstruction on a newly authorised session.
- **SEC-09** · An unchanged related search correlated incidents once. [Concurrent restriction](../../../../tests/evidence/test_search.py) removed the case before disclosure, even for a safety-authorised Admin.
- **FR-03 and FR-04** · [Seed checks](../../../../tests/tickets/test_dispute.py) cover publication of 104 records and rollback on a conflicting GPS point. Live ingestion retains its receipt and replay rules.

## Call counts

Wrapped the MCP binding and reconstruction functions and search ranking with call counters during the first two end-to-end scenarios in the GPS suite. Counts measure work per analysis, without a latency claim.

| Scenario | Reconstructions before → after | Binding checks before → after | Ranking calls before → after |
| --- | --- | --- | --- |
| GPS jump | 3 → 1 | 5 → 5 | 0 → 0 |
| Ordinary detour | 1 → 1 | 7 → 7 | 1 → 1 |

## Local verification

Run from the capstone directory with the [v4 development files](../../../DATA_GUIDE.md) available.

```sh
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/evidence/test_fraud.py tests/operations/test_ingest.py tests/evidence/test_search.py tests/evidence/test_tools.py tests/tickets/test_dispute.py tests/verify_pipeline.py -q -W error --tb=short
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error --tb=short
(cd frontend && npm test)
backend/.venv/bin/python ci/smoke.py
backend/.venv/bin/python ci/verify_smoke.py
git diff --check
```

**Passed** · 55 focused checks, 197 regression tests and one browser workflow. Python suites overlap. Smoke passed. The intentional failure exited 1 and the corrected build exited 0 with digest `8bb3196ef947b5b516b35ac6ae678f4b7c23e63ca511cbce9840c7f69c72bd30`.

**Untested** · Holdout scoring, production load and live model providers. The GPS count and flag use the same trace. Independent corroboration remains unavailable.

## Optional settings follow-up

[Settings](../../../../backend/app/settings.py) read the optional capstone `.env` through the already locked Pydantic Settings and python-dotenv packages. [Search tests](../../../../tests/evidence/test_search.py) cover file loading, environment precedence, result limits and invalid numeric options.

```sh
uv lock --project backend --check --offline
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error --tb=short
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/verify_pipeline.py -q -W error --tb=short
git check-ignore .env
git diff --check
```

**Passed** · Lock check, 203 regression tests, eight v4 development checks, ignore and whitespace checks. Confirmed the backend found the root file when launched from the frontend directory. Browser and smoke results above predate this follow-up. Generation model names are configuration only until RHC-017.

**Candidate limit follow-up** · Each branch now uses four times the configured search result count. The default remains 20. Tests checked BM25 and Chroma at a limit of four and BM25 at eight. The regression command with `tests tests/verify_pipeline.py` reported 203 passed. The separate pipeline command above reported eight passed. Both dotenv files omit the former setting.
