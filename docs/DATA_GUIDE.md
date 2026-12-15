# RideDesk data guide

[Quick start](../README.md) · [Developer guide](DEVELOPER_GUIDE.md) · [Evidence index](evidence/index.md)

| Goal | Use |
| --- | --- |
| Try RideDesk | [Bundled demo samples](#bundled-demo-samples) |
| Analyse incidents and imported fare disputes | [Import v4 development data](#import-v4-development-data) |
| Verify the retained export | [V4 dataset checks](#verify-frozen-datasets) |
| Trace or rebuild the dataset | [Source files and rebuild](#generate-the-local-dataset) · [History from v1 to v4](#dataset-history) |

Run dataset commands from the capstone directory.

| Local directory | Contents |
| --- | --- |
| `data/nyc_tlc/raw/` | Original NYC TLC Parquet and zone files. |
| `data/nyc_tlc/generated/` | The TLC zone catalogue, 40,000 development trips and 10,000 holdout trips, alongside the synthetic scenarios, links, policies and evaluation files. |
| `data/customer_support/raw/` | Original Bitext source and its README. |
| `data/customer_support/generated/` | Adapted Bitext ticket and chat text, channel labels and source row references. |

## Bundled demo samples

Include the complete `data/samples/` directory in the submission. The bundled files are ready to use after checkout or extraction.

- [trips.csv](../data/samples/trips.csv) and the [synthetic driver licence PDF](../data/samples/licences/synthetic-driver-licence.pdf) are standalone format examples. Demo setup reads its bundled JSON and JPEG inputs.
- [reports.json](../data/samples/reports.json) holds the synthetic Rider reports for TKT-101 and TKT-202. Intake validates these examples at startup. TKT-202 enters the restricted queue only when submitted.
- [fare.json](../data/samples/fare.json) links TKT-101 to its trip, sampling plan, 97 GPS observations, policy, tariff and payment events. Four missing observations are intentional. The recommendation is calculated from the evidence.
- [suspension.json](../data/samples/suspension.json) supplies the restricted TKT-302 Safety review for D-55120. The [licence manifest](../data/samples/licences/manifest.json) maps four JPEGs to four synthetic Compliance reviews assigned to ADM-01. The expected OCR fields are used by the tests.

Run the [one-command setup](DEVELOPER_GUIDE.md#try-the-protected-case) from `frontend/`. It refreshes the old synthetic licence examples when their checksums match the prior manifest. For other changed inputs, use a fresh SQLite path and restart the API with that path. Policy wording must still pass the reviewed clause checks.

## Generate the local dataset

After [backend setup](DEVELOPER_GUIDE.md#run-locally), use the source paths below. Keep originals, generated inputs and answers out of Git. The generator reads the files locally and stops if a required source is missing or ambiguous.

| Local path | Source and use |
| --- | --- |
| `data/nyc_tlc/raw/fhvhv_tripdata_2026-01.parquet` | [NYC Taxi and Limousine Commission high-volume for-hire records](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page), January 2026. Also include `2025-10`, `2026-04`, `2026-07` and `2026-10` Parquet files in the same naming pattern. |
| `data/nyc_tlc/raw/taxi_zone_lookup.csv` and `taxi_zones/taxi_zones.{shp,shx,dbf,prj}` in the same source directory | NYC TLC taxi zones. Keep the original projection and geometry files together. |
| `data/customer_support/raw/Bitext_Sample_Customer_Support_Training_Dataset_27K_responses-v11.csv` | [Bitext customer support training dataset](https://huggingface.co/datasets/bitext/Bitext-customer-support-llm-chatbot-training-dataset), v11. Retain its README and [CDLA-Sharing 1.0 notice](https://cdla.dev/sharing-1-0/). Adapted instructions omit responses, replace some retail terms and add ride context. |

Use the files for local exercises. TLC cautions that submitted trip data can be incomplete. See the [NYC terms](https://www.nyc.gov/main/terms-of-use) and review source-specific conditions before redistributing any data. File digests identify the local snapshot. No upstream checksum or redistribution permission is assumed.

The [ingestion command](../scripts/ingest_data.py) owns the TLC and Bitext pipeline. It uses seed `20261212` and a temporary sampled dataset to rebuild missing exports. It checks the scenario manifest before publishing. The NYC export groups trip data and synthetic scenarios under one directory. The manifest verifies their file inventories separately, along with the Bitext export. Existing exports are reused.

```sh
PYTHONPATH=backend backend/.venv/bin/python -m scripts.ingest_data --build-only
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/verify_dataset.py -q -W error --tb=short
```

Use `--build-only` to prepare the exports without setting up the demo database. The command removes its temporary intermediate automatically.

## Dataset history

| Version | What changed | Evidence |
| --- | --- | --- |
| v1 | Built the January 2026 NYC sample and added synthetic GPS, tickets, incidents, safety reports, licences and policies. | [Original generation](evidence/tasks/RHC-008/README.md) |
| <a id="five-month-nyc-sample-v2"></a>v2 | Sampled 10,000 trips per month across five months. October 2025 and January, April and July 2026 became development data. October 2026 became the temporal holdout. | [Temporal split](evidence/tasks/RHC-008A/README.md) |
| v3 | Kept the month split and counts. Changed the draw to stratified sampling within each month. | [Sampling comparison and quotas](evidence/tasks/RHC-008B/README.md) |
| v4 | Retained the same trip files and holdout trip IDs. Added linked GPS scenarios, fare components, payments and versioned policies for 10 development and 50 holdout disputes. | [V4 lineage and rebuild evidence](evidence/tasks/RHC-008C/README.md) |

<a id="stratified-nyc-sample-v3"></a>

### Sampling carried into v4

Each month contributed 10,000 distinct trips. The generator allocated counts across eligible combinations and sampled within each combination using a separate seeded draw.

| Dimension | Sampling bands |
| --- | --- |
| Pickup hour in New York | Peak 07:00 to before 10:00 and 16:00 to before 19:00. Other hours are off-peak. |
| Day | Weekday or weekend |
| Pickup demand | Top quarter of active pickup zones by eligible volume, rounded up, or remaining zones |
| Trip miles | Under 2, 2 to under 8, or 8 and above |
| Base passenger fare in USD | Under 15, 15 to under 35, or 35 and above |

**15 December 2026.** Retired the generated v1–v3 folders from the active workspace. Kept their evidence records and retained v4, its pinned provenance, and the source files used to rebuild it.

### Evidence-linked disputes (v4)

Keep the generated exports local. Import uses the development splits and joins the source records to the synthetic scenarios by trip and ticket ID. Each TLC trip and the zone catalogue are stored once, in `data/nyc_tlc/generated/`. Reserve `holdout/` for offline tests and keep `evaluation/` out of application inputs, retrieval and model prompts. The manifest records source and output hashes, the seed and the sampling quotas. The 10 development and 50 test disputes link by trip ID within their split. See [verification results](evidence/tasks/RHC-008C/README.md).

| JSONL file | Evidence available to an authorised processor |
| --- | --- |
| `disputes` and TLC `trips` | Ticket ID, access scope and trip reference. The joined NYC trip provides timestamps, source miles, zones and the original USD fare proxy. |
| `ticket_links` and Bitext `tickets` | Join synthetic incident and trip context to the adapted ticket or chat text by ticket ID. |
| `traces` and `points` | Dispute schedules add planned metres, seconds and any confirmed rider or dispatch change. Order restricted GPS by event time. Use expected counts before gaps. |
| `fares` and `policies` | Fixed cents plus billed units at cents per 100 m. Resolve the NYC fare policy by ID and check pickup time against its inclusive start and exclusive end. |
| `payments` | Match payment and obligation IDs, check settlement and subtract corrections once. The refundable balance is a current cap in cents. Event amounts are decimal currency strings. |

The synthetic routes use zone centres and a midpoint. Same-zone trips use a one-kilometre return route. Source miles describe the public record. Use simulated GPS to reconstruct the exercise distance. The synthetic tariff reconciles to the original fare proxy. Scenarios cover normal travel, detours, a delay, rider and dispatch changes, jumps, gaps, pending settlement, a prior correction and a refund cap. Each appears once in development and five times in testing. Only the offline answer files contain scenario names and expected decisions. The running Support demo still uses its separate INR fixture.

Licence review and OCR regression checks use the [bundled licence samples](../data/samples/licences/manifest.json). The generated dataset contains no licence images, document index, or licence answer key. Held-out licence precision remains unmeasured.

### V4 volume for release reporting

| Scope | Recorded count |
| --- | ---: |
| NYC development trips | 40,000 |
| NYC October 2026 holdout trips | 10,000 |
| Synthetic Bengaluru trips | 3 |
| All input records, including holdout and GPS points | 112,701 |

The full export is 12,701 records above the assignment’s approximate 100,000-record target. The approved temporal trip holdout stays frozen and outside runtime. Keep these counts and the manifest reference in the release notes. [V4 manifest and reconciliation](evidence/tasks/RHC-008C/README.md)

## Import v4 development data

Use the locked environment above and [seed the demo accounts and evidence](DEVELOPER_GUIDE.md#try-the-protected-case) once. The command prepares any missing exports and imports v4 development evidence into SQLite. The loader reads policy clauses directly from `policies.jsonl`, which retains policy versions, effective dates and legacy document references for existing database replays. Policy PDF ingestion was removed from the active export at the user's request. Run from the capstone directory.

```sh
PYTHONPATH=backend backend/.venv/bin/python -m scripts.ingest_data
```

- The loader uses `COPILOT_DB_PATH` or `.runtime/copilot.sqlite3`. Keep that database private. It contains exact GPS points and restricted report text.
- It verifies the pinned manifest and source files, validates links and routes Safety reports through protected intake. A missing trip stays eligible for Safety review.
- Each source reports `accepted`, `duplicate` and `rejected`. Reusing a source ID with changed content yields `id_conflict`. Restart or replay to resume pending publication in batches of up to 250. [Expected counts](evidence/tasks/RHC-010/README.md)
- Demo and imported fares share validation. The demo uses 300 m units and v4 uses 100 m units. [Analyse an imported fare](DEVELOPER_REFERENCE.md#reconstruct-an-imported-fare)

**Optional streaming**

- Set a separate random `COPILOT_INGEST_TOKEN` of at least 32 characters to enable the HTTPS endpoint. Human sessions cannot authorise ingestion.
- Send `POST /events` with the bearer token, `version: v4`, a `source` of `points`, `alerts` or `payments`, and 1–250 records.
- GPS and payment events must reference a published trip. Read GPS in event-time order and recheck evidence versions after late arrivals.

To verify ingestion, replay and incident ranking together, use the [pipeline checks](../tests/verify_pipeline.py). They share a disposable database and the first v4 import. Only the replay check imports a second time.

```sh
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/verify_pipeline.py -qs -W error --tb=short
```

Frozen files retain their original keys. The importer accepts `case_id` in dispute and safety inputs while the runtime API uses `ticket_id`. A source contact ID such as `K-1` identifies the imported event. The workbench uses the linked ticket ID.

### Verify frozen datasets

Run the [local verifier](../tests/verify_dataset.py) from the capstone directory. It checks v4 file hashes, counts, monthly quotas, development and holdout isolation, inherited dispute IDs and linked evidence.

```sh
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/verify_dataset.py -q -W error --tb=short
```

The byte-for-byte rebuild check runs when the raw NYC TLC and Bitext files are available. Earlier versions are documented in the dataset history. The [small generator tests](../tests/test_data.py) remain part of normal CI and require no downloads.
