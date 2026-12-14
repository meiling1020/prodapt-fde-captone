# RideDesk data guide

[Quick start](../README.md) · [Developer guide](DEVELOPER_GUIDE.md) · [Evidence index](evidence/index.md)

The seeded demo runs without these downloads. For incident analysis, build [v3](#stratified-nyc-sample-v3), enrich it into [v4](#evidence-linked-disputes-v4), then [import the development split](#import-v4-development-data). Run commands from the project root.

- [Source files and v1 generation](#generate-the-local-dataset)
- [Five-month split in v2](#five-month-nyc-sample-v2)
- [Stratified sample in v3](#stratified-nyc-sample-v3)
- [Dispute evidence in v4](#evidence-linked-disputes-v4)
- [Import and replay](#import-v4-development-data)
- [Verify frozen versions](#verify-frozen-datasets)

## Bundled demo samples

- [reports.json](../data/samples/reports.json) holds the synthetic Rider reports for C-101 and C-202. Intake validates these examples at startup. C-202 enters the restricted queue only when submitted.
- [fare.json](../data/samples/fare.json) links C-101 to its trip, sampling plan, 97 GPS observations, policy, tariff and payment events. Four missing observations are intentional. The recommendation is calculated from the evidence.
- [suspension.json](../data/samples/suspension.json) supplies the restricted C-302 Safety review for D-55120. The seed also generates four synthetic licence reviews assigned to ADM-01.

Run the [one-command setup](DEVELOPER_GUIDE.md#try-the-protected-case) from `frontend/`. To try changed inputs, use a fresh SQLite path and restart the API with the same path. Existing evidence is never overwritten. Policy wording must still pass the reviewed clause checks.

## Generate the local dataset

After [backend setup](DEVELOPER_GUIDE.md#run-locally), place these files under `data/raw/`. Keep originals, generated inputs and answers out of Git. The generator reads the files locally and stops if a required source is missing or ambiguous.

| Local path under data/raw | Source and use |
| --- | --- |
| `nyc_tlc/fhvhv_tripdata_2026-01.parquet` | [NYC Taxi and Limousine Commission high-volume for-hire records](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page), January 2026 |
| `nyc_tlc/taxi_zone_lookup.csv` and `nyc_tlc/taxi_zones/taxi_zones.{shp,shx,dbf,prj}` | NYC TLC taxi zones. Keep the original projection and geometry files together. |
| `bitext/Bitext_Sample_Customer_Support_Training_Dataset_27K_responses-v11.csv` | [Bitext customer support training dataset](https://huggingface.co/datasets/bitext/Bitext-customer-support-llm-chatbot-training-dataset), v11. Retain its README and [CDLA-Sharing 1.0 notice](https://cdla.dev/sharing-1-0/). Adapted instructions omit responses, replace some retail terms and add ride context. |

Use the files for local exercises. TLC cautions that submitted trip data can be incomplete. See the [NYC terms](https://www.nyc.gov/main/terms-of-use) and review source-specific conditions before redistributing any data. File digests identify the local snapshot. No upstream checksum or redistribution permission is assumed.

From the capstone directory, run the first command once per new dataset. If `data/generated/v1` already exists, run just the verification command.

```sh
PYTHONPATH=backend backend/.venv/bin/python scripts/generate_data.py
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/verify_dataset.py -k v1 -q -W error --tb=short
```

The [generator](../scripts/generate_data.py) defaults to seed `20261212` and refuses to overwrite a destination. Use a fresh ignored output directory for experiments. [Generation evidence](evidence/tasks/RHC-008/README.md) includes exact replay steps, counts and shortfalls.

- **development/** contains restricted inputs for later ingestion. Use only explicitly selected files. Treat complaints, document images and GPS points as untrusted. The privacy test markers in `privacy.jsonl` are for leakage tests only.
- **holdout/** contains reserved inputs. **evaluation/** contains answer keys and ground truth for scoring. Keep both out of tuning, runtime imports, search and prompts. Never index the parent directory.
- **manifest.json** records seed, schema version, source and output hashes, validation counts and intervals. Keep the original digest fixed before tuning.

PyArrow reads sampled Parquet rows. PyShp and pyproj turn zone bounding boxes into synthetic geographic anchors. Pillow renders synthetic licence pairs and ReportLab creates deterministic PDFs. Pillow also handles local image protection at runtime. Generation requires no running server.

NYC requests and trip times use New York local time converted to UTC. Zero-based file row numbers identify source trips. Trip and party IDs, zone anchors, straight-line GPS and estimated fares are synthetic. The USD final fare uses the base passenger fare as a proxy. The estimate is 95% of that amount. The trip export omits precise coordinates. Trace schedules store planned counts before missing samples, including endpoints. Bengaluru zones A and B, times, trips, alerts and INR payments are entirely synthetic. No currency conversion is applied.

### Five-month NYC sample (v2)

Keep the v1 sources above. In the same `data/raw/nyc_tlc/` directory add the four HVFHV Parquet files named `fhvhv_tripdata_YYYY-MM.parquet` for 2025-10, 2026-04, 2026-07 and 2026-10. The [A-24 split](CLIENTS.md) uses 10,000 NYC trips from each month, including January 2026. Use only the first four months for development. Reserve October 2026 for temporal testing. Freeze rules, prompts and retrieval settings before scoring. Keep the three synthetic Bengaluru trips outside NYC comparisons.

From the capstone directory, skip the first command if `data/generated/v2` already exists. The second command verifies v2 against the original source snapshot.

```sh
PYTHONPATH=backend backend/.venv/bin/python scripts/generate_data.py --version v2
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/verify_dataset.py -k v2 -q -W error --tb=short
```

The default CLI still builds v1. V2 uses the same record schema with month-qualified NYC trip and party IDs. The [v2 validation record](evidence/tasks/RHC-008A/README.md) explains the split, file hashes and test coverage. Never combine the two versions into a single training or evaluation corpus.

### Stratified NYC sample (v3)

V3 uses the same five files and chronological split as v2. It draws 10,000 distinct trips per month. The generator counts all eligible records in each combination, gives each nonempty combination at least one place and rounds proportional quotas to exactly 10,000. It samples randomly within each combination using a separate seeded stream per month.

| Dimension | Prototype grouping |
| --- | --- |
| Pickup hour in New York | Peak from 07:00 to before 10:00 and 16:00 to before 19:00 every day. All other times are off-peak. |
| Day | Monday through Friday or Saturday and Sunday |
| Pickup demand | High for the top quarter of active zones by monthly eligible pickups, rounding up and breaking ties by ascending zone ID. Remaining zones form the lower-demand group. |
| Trip miles | Under 2, 2 to under 8, or 8 and above |
| Base passenger fare in USD | Under 15, 15 to under 35, or 35 and above |

These are sampling choices. Each month determines its own zone ranking. Keep October 2026 out of development and retrieval. Existing v1 and v2 remain frozen. Use the following command only for an unused v3 destination.

```sh
PYTHONPATH=backend backend/.venv/bin/python scripts/generate_data.py --version v3
```

See [v3 evidence and verification](evidence/tasks/RHC-008B/README.md) for the monthly results. The default command still produces v1.

### Evidence-linked disputes (v4)

With verified v3 and the same taxi zone files present, run this once from the capstone directory. The [enrichment script](../scripts/enrich_data.py) refuses an existing destination. If v4 already exists, use the verifier below.

```sh
PYTHONPATH=backend backend/.venv/bin/python -m scripts.enrich_data
```

Keep `data/generated/v4/` local. Import only `development/` during development. Reserve `holdout/` for offline tests and keep `evaluation/` out of application inputs, retrieval and model prompts. The 10 development and 50 test disputes link by trip ID within their split. The policy library in development is shared. See [verification results](evidence/tasks/RHC-008C/README.md).

| JSONL file | Evidence available to an authorised processor |
| --- | --- |
| `disputes` and `trips` | Case ID, access scope and trip reference. The unchanged NYC trip provides timestamps, source miles, zones and the original USD fare proxy. |
| `traces` and `points` | Dispute schedules add planned metres, seconds and any confirmed rider or dispatch change. Order restricted GPS by event time. Use expected counts before gaps. |
| `fares` and `policies` | Fixed cents plus billed units at cents per 100 m. Resolve the NYC fare PDF by ID and check pickup time against its inclusive start and exclusive end. |
| `payments` | Match payment and obligation IDs, check settlement and subtract corrections once. The refundable balance is a current cap in cents. Event amounts are decimal currency strings. |

The synthetic routes use zone centres and a midpoint. Same-zone trips use a one-kilometre return route. Source miles describe the public record. Use simulated GPS to reconstruct the exercise distance. The synthetic tariff reconciles to the original fare proxy. Scenarios cover normal travel, detours, a delay, rider and dispatch changes, jumps, gaps, pending settlement, a prior correction and a refund cap. Each appears once in development and five times in testing. Only the offline answer files contain scenario names and expected decisions. The running Support demo still uses its separate INR fixture.

## Import v4 development data

Use the locked environment above, [seed the demo accounts and evidence](DEVELOPER_GUIDE.md#try-the-protected-case) once and keep the [v4 export](#evidence-linked-disputes-v4) and original NYC zone files in place. The offline loader uses pypdf to extract searchable text from the synthetic policy PDFs. Run from the capstone directory.

```sh
PYTHONPATH=backend backend/.venv/bin/python -m scripts.ingest_data
```

The command writes to the same SQLite store as the app, selected by `COPILOT_DB_PATH` or the default `.runtime/copilot.sqlite3`. The first open upgrades the earlier case table to permit a pending safety assignment. Keep this local database private. It contains restricted evidence including exact GPS points and untrusted text.

The loader verifies the pinned manifest, selected development files and zone inputs. It reads trips directly from the frozen JSONL sample and restores zone anchors for internal validation only. The [CSV reader test](../tests/test_ingest.py) exercises CSV input separately. It streams JSON GPS points and validates the schedule, ticket links, payments, fare items, dispute cases and policy windows. Safety forms receive a server-controlled label and evidence version. They and flagged ticket or dispute narratives go through direct protected intake. A missing trip is marked for follow-up. A present refusal to allow exit triggers S1. Repeated requests to stop or a past incident reported as resolved go to restricted review unless another urgent signal applies.

The demo and live importer share validation, duplicate checks, report creation and batch inserts. The demo publishes all 104 records in one transaction, separate from v4 totals. Live reports receive immediate handling while routine events wait for replay. The demo meter uses 300 m units. Frozen v4 rates use 100 m units. The importer records the unit and rate together and preserves the original fingerprint.

Each source reports `accepted`, `duplicate` and `rejected` totals with additional rejection reason counts. Source and reference identify an event. A GPS reference combines trip and sequence. Changed content under a known ID yields `id_conflict`. Pending records become visible in batches of up to 250. Restarting the backend or replaying the command resumes pending publication. Repeating the same file after a storage failure retains committed rows and retries the rest. The [local verification](evidence/tasks/RHC-010/README.md) shows the expected counts. Support can now [analyse the imported fare disputes](DEVELOPER_GUIDE.md#reconstruct-an-imported-fare) separately from C-101.

For optional HTTPS streaming, configure a separate random `COPILOT_INGEST_TOKEN` of at least 32 characters in the backend environment. The endpoint stays disabled by default. `POST /events` requires that bearer token and a JSON object with `version` set to `v4`, a `source` of `points`, `alerts` or `payments`, and `records` containing 1–250 source objects. GPS and payment events must reference published trips. Read GPS in event-time order and recheck the evidence version after late arrivals. Human sessions cannot authorise this endpoint.

To verify ingestion, replay and incident ranking together, use the [pipeline checks](../tests/verify_pipeline.py). They share a disposable database and the first v4 import. Only the replay check imports a second time.

```sh
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/verify_pipeline.py -qs -W error --tb=short
```

### Verify frozen datasets

Run the [local verifier](../tests/verify_dataset.py) from the capstone directory to check all four frozen datasets, including cross-version holdout isolation.

```sh
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/verify_dataset.py -q -W error --tb=short
```

For one version, append `-k v1`, `-k v2`, `-k v3` or `-k v4`. The v4 replay also needs v3 and the NYC zone files. The v2 check also reads the raw source files to verify their hashes. The [small generator tests](../tests/test_data.py) remain part of normal CI and require no downloads.
