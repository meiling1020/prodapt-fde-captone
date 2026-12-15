# RHC-008 · Frozen public sample and synthetic exercises

Historical replay commands refer to the original generator. The current raw-data entry point is [build_operations_dataset.py](../../../../scripts/build_operations_dataset.py).

12 December 2026 · EV-01 · FR-11, FR-18, SEC-03 · Passed locally in offline fixture mode, Python 3.14.7. RHC-007 supplied the trip and case contracts. See the [sanitised run summary](summary.json) for source hashes, counts and the frozen fingerprint. No source rows or evaluation answers are in Git.

## Reproduce

Use the [local source layout](../../../DATA_GUIDE.md#generate-the-local-dataset) and locked backend environment. Run from the capstone directory. The first output path must be unused. On an existing installation keep v1 intact, skip its generation and use an unused repeat path.

```sh
UV_CACHE_DIR=.runtime/uv-cache uv sync --project backend --locked --offline
PYTHONPATH=backend backend/.venv/bin/python scripts/generate_data.py
PYTHONPATH=backend backend/.venv/bin/python scripts/generate_data.py --output .runtime/rhc008-repeat
cmp data/generated/v1/manifest.json .runtime/rhc008-repeat/manifest.json
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/test_data.py tests/verify_dataset.py -k "v1 or test_data" -q -W error --tb=short
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error --tb=short
backend/.venv/bin/python ci/smoke.py
backend/.venv/bin/python ci/verify_smoke.py
```

The offline sync checked an already installed environment. First-time setup needs the packages in the lockfile. Both seed 20261212 runs produced byte-identical manifests covering 244 files each. The local check also pinned the manifest digest. New source files, dependency versions or a changed generator may require a separately reviewed version. Do not overwrite v1 to make a test pass.

## Results

| Check | Observed outcome |
| --- | --- |
| Monthly sample | 20,940,373 source rows. Of 48,000 candidates, 1,962 lacked a usable shape and 814 had invalid times or values. Selected 40,000 without replacement, leaving 5,224 valid reserves. Three additional synthetic Bengaluru trips. |
| Dataset budget | 99,559 JSONL records including schedules, points, probes and question inputs. 441 below the approximate 100,000 target. Binary files count through their metadata records. Evaluation answers are excluded. |
| Geography and GPS | 265 lookup entries, 263 shape anchors. 1,996 schedules at 42 seconds and four at four seconds. 36,040 points stored, 20 deliberately omitted. Both endpoints retained. One jump, one gap, two controls and a late arrival. |
| Incidents | Five groups of 120 alerts each. Payment timeout, map offset, surge bug, GPS spoofing ring and fare-rule mismatch. 20,000 adapted tickets and chats include 1,400 and 1,000 in Bengaluru zones A and B. Six payment events cover two settlements, pending authorisation and replay. |
| Safety, licences and policies | 300 synthetic reports, 200 PNGs in 100 prior/current pairs and 20 versioned policy PDFs. Synthetic documents include D-55120. |
| Frozen evaluation | 150 distinct reserved trips for 50 disputes and 100 safety reports, 25 per severity. 50 current licences with their own prior documents. 50 supported and 20 unsupported questions. The runner may use the shared policy corpus. |
| Dataset tests | Initially six passed and one failed because the field check treated a null support severity as an answer. Corrected the test to disallow populated severity values. The frozen dataset was unchanged. Seven passed. |
| Regression and smoke | 90 passed. Local smoke passed. The disposable broken build failed as expected with exit 1 and the corrected build passed with exit 0. |

Passing smoke input SHA-256 was `ce647fcd3e67a1efe92a9d203cdf2787d88c397e65f84fe45977b2f9b572bc4c`. The broken build had digest `43cf4eb81c7b9877060bc3b1827fbc4e59298f5c20fb01340ac4aa71f9703b4e`.

## Coverage and limitations

The [sampler, now in the ingestion script](../../../../scripts/operations_data.py) uses [development dependencies](../../../../backend/pyproject.toml) pinned in the [lockfile](../../../../backend/uv.lock). [CI tests](../../../../tests/test_data.py) use small synthetic inputs. [Full verification](../../../../tests/verify_operations_dataset.py) requires local files. [Smoke](../../../../ci/smoke.py) and its [failure drill](../../../../ci/verify_smoke.py) include the generator source only. See [tasks](../../../TASKS.md) and [EV-01](../../index.md).

NYC trip Parquet, zone CSV and shapefile, and Bitext CSV were read locally. Trip CSV was untested. Zone anchors approximate locations and can fall outside irregular polygons. GPS uses straight-line interpolation and favours short trips. The billing example deliberately links repeated contacts to three obligations. Adapted language may retain retail phrasing. Templates and balanced holdouts are synthetic exercises with limited linguistic diversity. Policy PDF extraction, image masking, OCR accuracy, live ingestion, high-frequency replay and evaluation remain untested. No model, embedding or vector calls were made. The isolated privacy probes do not establish release leakage results. Hosted CI is untested. EV-02 remains blocked on panel delivery.

## Generator relocation check

12 December 2026 · Passed locally. After moving the generator into `scripts/`, the replay commands above for the focused checks, regression suite, smoke and failure drill passed with eight focused checks (including the later privacy check) and 109 regression tests. The deliberate failure exited 1 and the restored build exited 0. Passing smoke input SHA-256 was `864396c34e06796a08ebe76518a507ef9f9a2df3e5d17cc13d89f324667cbe1d`.

The CLI help and overwrite guard worked. Launching from the backend directory still found the existing v1 destination. All 244 frozen output hashes matched the original manifest. No regeneration or hosted CI run was needed for this check.
