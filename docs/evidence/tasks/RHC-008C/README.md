# RHC-008C · Evidence-linked disputes

12 December 2026 · Passed locally · Offline dataset verification · FR-03, FR-11, FR-18, SEC-03, BR-02, BR-04, BR-06 and BR-07

The [generator](../../../../scripts/enrich_data.py) verified v3 and the NYC zone inputs, reused seed 20261212 and built a separate local v4. The [verifier](../../../../tests/verify_dataset.py) matched every v1–v3 file against its pinned manifest. Both v4 trip files match v3 byte for byte. Sampling, source hashes, month isolation and all 50 held-out dispute trip IDs are unchanged. A second build in temporary storage reproduced the v4 manifest and file hashes.

V4 manifest SHA-256 is `acf487b25c61159804661ac35d7bccc395d2b130f2bf5a95ac5f93adb4ca9444`.

| Split | Disputes | Traces | GPS points | Fare items | Payment events | Refund / no refund / review |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Development | 10 | 2,000 | 35,838 | 10 | 17 | 3 / 3 / 4 |
| October 2026 test | 50 | 50 | 3,362 | 50 | 55 | 15 / 15 / 20 |

The 112,901 input records include 50,003 trips (40,000 development NYC, 10,000 additional test NYC and three synthetic Bengaluru), 39,200 individual points, 2,050 schedules and 21,648 other records. This is 12,901 above the approximate 100,000 assignment target and 2,901 above the extended 110,000 planning target. Five traces use four seconds, 55 use 20 seconds and 1,990 retain 43 seconds. The payment totals include six existing development incident events.

The verifier ordered samples, checked times and coverage, measured each leg, matched the applicable policy metadata and rebuilt each decision and refund in cents before reading labels. All 60 matched. The test uses a synthetic jump threshold of 100 m/s. This is an offline integrity check. It does not measure Support or Fraud accuracy, PDF retrieval, traffic attribution or load. The original INR demo stays separate. No model, real charge or external action ran. Hosted CI remains untested.

## Replay from the capstone directory

Run generation once with v3 and its zone files present. Skip the first line if v4 exists. The focused suite includes an isolated rebuild.

```sh
PYTHONPATH=backend backend/.venv/bin/python -m scripts.enrich_data
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/verify_dataset.py -k v4 -q -W error --tb=short
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/test_data.py tests/verify_dataset.py -q -W error --tb=short
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error --tb=short
backend/.venv/bin/python ci/smoke.py
backend/.venv/bin/python ci/verify_smoke.py
git diff --check
```

Six v4 checks, 30 combined dataset checks and 117 regression tests passed. Suites overlap. The [small tests](../../../../tests/test_data.py) cover overwrite refusal, missing and ambiguous policies, return trips, missing points, pending payments, credits and caps. [Smoke](../../../../ci/smoke.py) passed. The [temporary drill](../../../../ci/verify_smoke.py) blocked the intentional failure with exit 1 and passed the corrected copy with exit 0. Corrected build input digest was `eac4cff236e78e2110f91c8cb867d6e05304c3a09748ba2ad8fbf58d1d919ef5`.

See the [schema and generation instructions](../../../DATA_GUIDE.md#evidence-linked-disputes-v4), [task findings](../../../TASKS.md) and [EV-01](../../index.md). RHC-010 imports development evidence. RHC-014 implements the live calculation. RHC-029 evaluates held-out predictions separately.
