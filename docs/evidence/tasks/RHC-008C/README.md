# RHC-008C · Evidence-linked disputes

12 December 2026 · Passed locally · Offline dataset verification · FR-03, FR-11, FR-18, SEC-03, BR-02, BR-04, BR-06 and BR-07

The [enrichment step, now in the ingestion command](../../../../scripts/operations_data.py) verified v3 and the NYC zone inputs, reused seed 20261212 and built a separate local v4. The [verifier](../../../../tests/verify_operations_dataset.py) matched every v1–v3 file against its pinned manifest. Both v4 trip files match v3 byte for byte. Sampling, source hashes, month isolation and all 50 held-out dispute trip IDs are unchanged. A second build in temporary storage reproduced the v4 manifest and file hashes.

V4 manifest SHA-256 is `acf487b25c61159804661ac35d7bccc395d2b130f2bf5a95ac5f93adb4ca9444`.

**15 December 2026.** Removed the 100 unused synthetic development licence PNGs and cleared their document index. The workbench uses the bundled licence samples. The 100 holdout images, evaluation labels and trip files keep their original hashes. The retained export contains 112,801 records. Its manifest SHA-256 is `cd54c724a9f715a257392fe0f19b2bc363b1d7729a60b3795f5c4e0932373faf`.

**15 December 2026 · TLC separation.** Deleted the 20 generated policy PDFs from the active export and switched ingestion to structured clauses. Moved the mixed scenario export to `data/scenarios/generated/v4/` and published a TLC-only trip and zone export to `data/trips/generated/`. The 20 policy records and their reviewed wording remain. The current scenario manifest SHA-256 is `abac846276296ecb90ea46bad4e72c265a06e01f1ace1c0c71946bd64a6d0eff`.

| Split | Disputes | Traces | GPS points | Fare items | Payment events | Refund / no refund / review |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Development | 10 | 2,000 | 35,838 | 10 | 17 | 3 / 3 / 4 |
| October 2026 test | 50 | 50 | 3,362 | 50 | 55 | 15 / 15 / 20 |

The 112,901 input records include 50,003 trips (40,000 development NYC, 10,000 additional test NYC and three synthetic Bengaluru), 39,200 individual points, 2,050 schedules and 21,648 other records. This is 12,901 above the approximate 100,000 assignment target and 2,901 above the extended 110,000 planning target. Five traces use four seconds, 55 use 20 seconds and 1,990 retain 43 seconds. The payment totals include six existing development incident events.

The verifier ordered samples, checked times and coverage, measured each leg, matched the applicable policy metadata and rebuilt each decision and refund in cents before reading labels. All 60 matched. The test uses a synthetic jump threshold of 100 m/s. This is an offline integrity check. It does not measure Support or Fraud accuracy, PDF retrieval, traffic attribution or load. The original INR demo stays separate. No model, real charge or external action ran. Hosted CI remains untested.

**15 December 2026 · One-command preparation.** Merged enrichment into `scripts/ingest_data.py`. The command builds v4 and the TLC-only export from raw inputs when needed, then imports development data unless `--build-only` is set. The v3 intermediate is temporary.

**15 December 2026 · Stable paths.** The standalone sample fixtures ship in `data/samples/`. `scripts/ingest_data.py` owns raw TLC and Bitext processing. The TLC export is under `data/trips/generated/`, and the mixed export is directly under `data/customer_support/generated/`. Rebuilding from raw inputs reproduced the same pinned manifest and preserved the development and holdout split.

**15 December 2026 · Source-specific exports.** TLC trips and zones now exist only under `data/trips/generated/`. Adapted Bitext text is under `data/customer_support/generated/`. Synthetic data and cross-source links are under `data/scenarios/generated/`. Before publishing the new layout, the joined development trips, holdout trips, zones and tickets were compared row by row with the prior export and matched. The current manifest SHA-256 is `b4a67d490295993355b1bb1e5fe8c9bb914ca53477cf8a8f98d3767aa89acaee`.

**15 December 2026 · Bundled licence fixtures only.** Removed the 100 generated licence PNGs, the document indexes and the licence answer key. Licence review and OCR regression use `data/samples/licences/`. Held-out licence precision remains unmeasured. TLC and Bitext export hashes match the prior release. The same 70 policy question and answer pairs are present in a new deterministic order. The scenario export contains 112,701 records and its manifest SHA-256 is `6f25ad8891f43936565edcaf4408028d4c77e26956fff3edcb23d082480ca9f5`.

**15 December 2026 · Dataset reorganisation verified.** Original trip and zone inputs are under `data/nyc_tlc/raw/`. Generated trip and scenario files share `data/nyc_tlc/generated/` and retain separate manifest inventories. Bitext inputs and output are under `data/customer_support/raw/` and `data/customer_support/generated/`. The misplaced folder spelling was corrected in the importer, guide and Git ignore rules. The generated exports and temporary SQLite stores stay local.

- **Passed · Rebuild and replay.** The command below rebuilt the exports in temporary directories from the five raw Parquet months, NYC zone files and Bitext CSV. Every rebuilt file matched its pinned hash and the existing exports byte for byte. The manifest hash remains `6f25ad8891f43936565edcaf4408028d4c77e26956fff3edcb23d082480ca9f5`. SQLite development import and idempotent replay also passed. The suite ran 17 checks with zero skips.
- **Passed · Submission samples.** The bundled [trip CSV](../../../../data/samples/trips.csv) contains three synthetic trips accepted by the CSV adapter. The [licence PDF](../../../../data/samples/licences/synthetic-driver-licence.pdf) preserves the reference JPEG image. LiteParse read its sample identifier and expiry. The licence workbench uses the JPEG fixtures from the seed manifest.

## Replay from the capstone directory

The build command reuses existing outputs when present. The verification command rebuilds from raw inputs in temporary directories and exercises ingestion and replay.

```sh
# Historical v4 command, recorded for evidence
PYTHONPATH=backend backend/.venv/bin/python -m scripts.ingest_data --build-only
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/verify_dataset.py tests/verify_pipeline.py -q -W error --tb=short
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/test_data.py tests/verify_dataset.py -q -W error --tb=short
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error --tb=short
backend/.venv/bin/python ci/smoke.py
backend/.venv/bin/python ci/verify_smoke.py
git diff --check
```

Six v4 checks, 30 combined dataset checks and 117 regression tests passed. Suites overlap. The [small tests](../../../../tests/test_data.py) cover overwrite refusal, missing and ambiguous policies, return trips, missing points, pending payments, credits and caps. [Smoke](../../../../ci/smoke.py) passed. The [temporary drill](../../../../ci/verify_smoke.py) blocked the intentional failure with exit 1 and passed the corrected copy with exit 0. Corrected build input digest was `eac4cff236e78e2110f91c8cb867d6e05304c3a09748ba2ad8fbf58d1d919ef5`.

See the [schema and generation instructions](../../../DATA_GUIDE.md#evidence-linked-disputes-v4), [task findings](../../../TASKS.md) and [EV-01](../../index.md). RHC-010 imports development evidence. RHC-014 implements the live calculation. RHC-029 evaluates held-out predictions separately.
