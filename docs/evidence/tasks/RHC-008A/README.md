# RHC-008A · NYC temporal split

Historical replay commands refer to the original generator. The current raw-data entry point is [build_operations_dataset.py](../../../../scripts/build_operations_dataset.py).

12 December 2026 · EV-01 · FR-11, FR-18, SEC-03 · Passed locally. Offline sampling with Python 3.14.7 and seed 20261212. [A-24](../../../CLIENTS.md) applies to NYC pickup months in America/New_York. [Sanitised summary](summary.json) includes source digests, per-month reconciliation and the frozen manifest digest.

| Pickup month | Source rows | Selected | Use |
| --- | ---: | ---: | --- |
| October 2025 | 21,308,701 | 10,000 | Development |
| January 2026 | 20,940,373 | 10,000 | Development |
| April 2026 | 20,995,953 | 10,000 | Development |
| July 2026 | 20,921,249 | 10,000 | Development |
| October 2026 | 22,711,570 | 10,000 | Temporal testing |

Each file contained the required fields. Sampling selected 12,000 candidates per month, checked local pickup month, times, usable zones and positive fares and retained 10,000 without replacement. The [sampler, now in the ingestion script](../../../../scripts/operations_data.py) uses independent random streams per month. Only the 40,000 historical trips supply NYC development tickets, GPS and incidents. Three synthetic Bengaluru trips remain separate from the chronological comparison. The total of 109,495 includes the additional 10,000 test trips.

[Local verification](../../../../tests/verify_operations_dataset.py) found no overlap in NYC trip, rider, driver or source row identities between splits. All development trip references resolved within development. An additional check found no January v1 holdout source rows in v2 development. The identifiers are synthetic. No inference about real repeat customers is possible.

The first 50 shuffled October test trips have dispute examples and the next 100 have safety examples. The remaining 9,850 are reserved trip records without individual outcome labels. The synthetic documents and policy exercises are separate from the temporal study. Keep holdout and evaluation directories outside tuning, runtime imports and indexes. No models were trained or scored. Prompt and model configuration still need freezing before any evaluation. Live retrieval isolation and hosted CI are untested.

## Replay

Use the [source layout and setup](../../../DATA_GUIDE.md#five-month-nyc-sample-v2). Skip generation if v2 exists. Run from the capstone directory.

```sh
PYTHONPATH=backend backend/.venv/bin/python scripts/generate_data.py --version v2
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/test_data.py tests/verify_dataset.py -k "v1 or v2 or test_data" -q -W error --tb=short
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error --tb=short
backend/.venv/bin/python ci/smoke.py
backend/.venv/bin/python ci/verify_smoke.py
```

To reproduce the independent manifest comparison, run the following from the same directory.

```sh
PYTHONPATH=backend backend/.venv/bin/python - <<'PY'
from tempfile import TemporaryDirectory
from pathlib import Path
from scripts.generate_data import DATA_DIR, digest, generate

for version in ("v2", "v1"):
    with TemporaryDirectory(dir=DATA_DIR / "generated") as tmp:
        repeat = Path(tmp) / version
        generate(DATA_DIR / "raw", repeat, 20261212, version=version)
        assert digest(repeat / "manifest.json") == digest(DATA_DIR / "generated" / version / "manifest.json")
PY
```

Both versions reproduced all 244 file hashes each. The 13 focused checks passed, including the [CI fixtures](../../../../tests/test_data.py) for missing October data and the UTC month boundary. All 111 regression tests passed. Local smoke passed. The disposable broken build exited 1 as intended and the restored build exited 0. Passing input SHA-256 was `7b80a94c96381a5b239d802d8cdb9c8b862c4c86b1ebd5be871ec59625ab1302`. See the [task record](../../../TASKS.md) and [evidence index](../../index.md).
