# RHC-008 · Public and synthetic data generation

**Verified locally on 17 December 2026.** The current generator produces `operations-v1` from January 2026 NYC trips, the TLC zone catalogue and Bitext support examples. A fresh build reproduced **99,541 input records**, including 40,000 trips. All ten dataset checks passed.

[Implementation walkthrough](EXPLANATION.md) · [Decision history](DECISIONS.md) · [Current run summary](summary.json) · [Source files and attribution](../../../DATA_GUIDE.md#generate-the-local-dataset) · [PRD §8](../../../PRD.md#8-dataset-requirements)

## How the current build works

1. **Validate the sources.** The [builder](../../../../scripts/datasets/build_operations_dataset.py) expects one January HVFHV Parquet file, five TLC zone files and one Bitext CSV. The [sampler](../../../../scripts/datasets/operations_data.py) checks pickup month, timestamp order, trip duration, usable zones, finite nonnegative miles and a positive finite base passenger fare. Of 20,940,373 source rows, 19,747,423 qualified.
2. **Sample before splitting.** With seed `20261212`, allocate 40,000 trips proportionally across the 72 combinations below. Give each populated combination at least one trip. Sample without replacement within each combination. The [summary](summary.json) records eligible and selected counts per cell.
3. **Split by pickup time.** Sort by pickup timestamp and trip ID. The pickup time at zero-based index 32,000 sets the cutoff. Earlier trips enter development. All trips at or after the cutoff enter holdout, keeping timestamp ties together. The verified cutoff was 26 January 2026 at 12:30:15 in New York (17:30:15 UTC). Other seeds can move the boundary.
4. **Enrich the trips.** Assign separate synthetic rider and driver populations to each split. Adapt Bitext rows into ride-specific contacts. A source row can repeat within its split. The splits share no Bitext row IDs. Generate synthetic traces, payments, incident signals, reports, licences and policy examples. TLC base fares are proxies. The dataset cannot establish real refund eligibility or fraud.
5. **Verify and publish.** Count JSONL inputs outside `evaluation/`. Reject totals outside 95,000–105,000. Record source and output hashes in the manifest, then rename the temporary directory into the requested destination. An existing destination is refused.

| Sampling dimension | Bands |
| --- | --- |
| NYC pickup time | Peak hours 07–09 and 16–18 inclusive, by hour of day. All other hours are off-peak. |
| Day | Monday–Friday or Saturday–Sunday |
| Pickup demand | Top quarter of active pickup zones by eligible trip count, with zone ID breaking ties, or the remaining zones |
| Trip miles | Under 2, 2 to under 8, or 8 and above |
| Base passenger fare | Under $15, $15 to under $35, or $35 and above |

## What the generator writes

| Input records | Development | Holdout |
| --- | ---: | ---: |
| NYC trips | 32,000 | 8,000 |
| Synthetic riders / drivers | 3,200 / 1,600 | 800 / 400 |
| Support contacts | 16,000 | 4,000 |
| GPS plans / observations | 1,600 / 22,228 | 400 / 7,730 |
| Fare records / payment events | 10 / 11 | 50 / 55 |
| Safety reports / licence records | 240 / 160 | 60 / 40 |
| Platform alerts across five incidents | 600 | 0 |
| Policy questions / synthetic privacy probes | 0 / 1 | 70 / 1 |

Add 265 shared zones and 20 shared policy records to reach **99,541**, 459 below the approximate 100,000 target. Policy PDFs and licence images represent existing records. The total excludes those files, answer keys and the manifest.

**GPS schedules.** The builder searches intervals from 4 to 60 seconds and takes the shortest routine interval fitting a 30,400-point budget before intentional gaps. This run used 57 seconds for 1,980 routine traces and four seconds for 20 investigations. The 29,958 observations are simulated between zone anchors. They are not device readings from TLC.

**Dispute evidence.** Each of the 60 linked cases has a trip, scheduled observations, a tariff and payment history. The [verification suite](../../../../tests/verify_operations_dataset.py) reconstructs the route and checks decisions and amounts against separate labels. The [fare workflow](../../operations-dataset.md#deterministic-fare-dispute-workflow) explains how the application handles this evidence.

**Import boundary.** The [development importer](../../../DATA_GUIDE.md#import-development-data) checks file digests and reads the shared zones and policies plus development trips, points, safety reports, traces, alerts, tickets, payments and fares. It derives disputes from linked fare tickets. Holdout records and evaluation answers stay outside the runtime import. Keep the generated export private, including exact points, original images and synthetic leakage probes. The [bundled demo](../../../DATA_GUIDE.md#bundled-demo-samples) has separate fixtures.

## Reproduce and verify

From `capstone/`, provision the [local source files and backend](../../../DATA_GUIDE.md#generate-the-local-dataset). If the default export is absent, create it once with `PYTHONPATH=backend backend/.venv/bin/python -m scripts.datasets.build_operations_dataset`. The tests read the default export. Use a fresh destination for the comparison run.

```sh
export PYTHONPATH=backend LANGSMITH_MONITORING=false
mkdir -p .runtime
repeat=$(mktemp -d .runtime/008-check.XXXXXX)
backend/.venv/bin/python -m scripts.datasets.build_operations_dataset --output "$repeat/operations"
cmp data/generated/ride-hailing-operations/manifest.json "$repeat/operations/manifest.json"
shasum -a 256 "$repeat/operations/manifest.json"
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/verify_operations_dataset.py -q -W error --tb=short
```

**Passed.** Both manifests matched byte for byte. SHA-256 was `97cf41db6bb4af6f6e397b308a7ad41a75f61be8ff3cc6f5ff016daebcbcb70c`. All 454 files listed in the fresh manifest matched their hashes. The ten checks covered source and count reconciliation, linked evidence, incident and policy fixtures, privacy probes, licence previews and SQLite import and replay.

**Untested in this run.** Live providers, OCR accuracy, production throughput and generalisation to other months. The chronological holdout covers part of one month. See the [earlier operations verification](../../operations-dataset.md) for separate experiments and the [decision log](DECISIONS.md) for the retired five-month design.

### Cleanup verification · 17 December 2026

**Passed.** After separating development import and removing the unused unstratified sampling branch, the same build comparison reproduced the manifest and all 454 file hashes. The following command passed 31 checks, including the ten dataset checks above, in 33.04 seconds.

```sh
PYTHONPATH=backend LANGSMITH_MONITORING=false backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/operations/test_data.py tests/operations/test_ingest.py tests/verify_operations_dataset.py tests/verify_pipeline.py -q -W error --tb=short
```
