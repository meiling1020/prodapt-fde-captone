# RHC-008B · Stratified monthly sampling

Historical replay commands refer to the original generator. The current raw-data entry point is [build_operations_dataset.py](../../../../scripts/build_operations_dataset.py).

12 December 2026 · FR-11, FR-18, SEC-03 · Passed locally with Python 3.14.7, PyArrow 26.0.1 and seed 20261212. [Decision A-25](../../../CLIENTS.md) retains the v2 time split. See the [aggregate comparison](allocation.csv) and [source and manifest digests](summary.json).

| NYC pickup month | Eligible rows | Sampled | Combinations in v2 | Combinations in v3 | Largest v3 deviation in trips |
| --- | ---: | ---: | ---: | ---: | ---: |
| October 2025 | 20,041,663 | 10,000 | 66 | 72 | 0.8603 |
| January 2026 | 19,747,423 | 10,000 | 65 | 72 | 0.9306 |
| April 2026 | 19,790,148 | 10,000 | 65 | 72 | 0.9581 |
| July 2026 | 19,699,267 | 10,000 | 66 | 72 | 0.9081 |
| October 2026 (test) | 21,371,528 | 10,000 | 65 | 72 | 0.9757 |

The CSV counts both samples using the same monthly demand groups and [band definitions](../../../DATA_GUIDE.md#stratified-nyc-sample-v3). For each row, compare the selected count with 10,000 times the eligible count divided by that month's eligible total. All 360 nonempty combinations were represented in v3 versus 327 in v2. Some combinations have just one trip. This improves coverage but leaves substantial uncertainty for rare groups. Geographic coverage is measured by demand band, not by individual zone.

The [sampler, now in the ingestion script](../../../../scripts/operations_data.py) scans the required Parquet columns in batches and retains compact group codes. The second pass reads selected records by position without replacement. Eligibility requires in-month local pickup, usable pickup and drop-off zones, ordered timestamps, positive duration, finite nonnegative distance and finite positive base fare. Different monthly populations have equal sample sizes. Weight by eligible volume for pooled population estimates.

The sample has 40,000 development trips and 10,000 October 2026 test trips. The separate three synthetic Bengaluru examples bring the trip count to 50,003. Including supporting data there are 109,258 records, with 35,739 GPS points across 2,000 traces. Only the NYC trip sample is stratified. Labels and synthetic exercises use the existing rules. No model training, tuning, quality scoring or live retrieval was run.

## Replay and verification

Use the [local setup](../../../DEVELOPER_GUIDE.md#run-locally) and the same five downloaded files as v2. Skip generation for an existing v3. The explicit checks require all three local datasets.

```sh
PYTHONPATH=backend backend/.venv/bin/python scripts/generate_data.py --version v3
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/test_data.py tests/verify_dataset.py -q -W error --tb=short
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error --tb=short
backend/.venv/bin/python ci/smoke.py
backend/.venv/bin/python ci/verify_smoke.py
```

The [small tests](../../../../tests/test_data.py) cover rare cells, boundary values, rejection and deterministic selection. [Local checks](../../../../tests/verify_operations_dataset.py) independently recounted exported rows and verified every allocation, cross-version holdout isolation, trip links and frozen file hashes. All 18 focused checks and 113 regression tests passed. The [temporary reproduction check](../RHC-008A/README.md#replay) with versions v3, v2 and v1 reproduced all three manifests. No existing dataset was overwritten.

Local smoke passed. The disposable failure returned 1 and restoration returned 0. The passing input digest was `a729d3e3d2900c66179f2eaa759664a2154e1788d3c8ee9df88c5278b6e35d9c`. Hosted CI was untested. See the [task list](../../../TASKS.md) and [EV-01 index](../../index.md).

## Consolidated verifier

The [single verifier](../../../../tests/verify_operations_dataset.py) now shares the record, link and temporal checks. The counts above describe the original run. On 12 December 2026 the [combined command](../../../DATA_GUIDE.md#verify-frozen-datasets) passed 12 checks locally. The individual filters passed four v1 checks, three v2 checks and four v3 checks. The twelfth check compares versions and runs only in the full suite. All frozen output hashes matched. Local smoke passed, the intentional failure returned 1 and the corrected build returned 0.
