# RideDesk data guide

[Quick start](../README.md) · [Developer guide](DEVELOPER_GUIDE.md) · [Evidence index](evidence/index.md)

- [Build and verify the Ride-Hailing Operations Dataset](#generate-the-local-dataset)
- [Import development records](#import-development-data)

## Bundled demo samples

Include the complete `data/samples/` directory in the submission. The bundled files are ready to use after checkout or extraction.

- [trips.csv](../data/samples/trips.csv) and the [synthetic driver licence PDF](../data/samples/licences/synthetic-driver-licence.pdf) are standalone format examples. Demo setup reads its bundled JSON and JPEG inputs.
- [reports.json](../data/samples/reports.json) holds the synthetic Rider reports for TKT-101 and TKT-202. Intake validates these examples at startup. TKT-202 enters the restricted queue only when submitted.
- [fare.json](../data/samples/fare.json) links TKT-101 to its trip, sampling plan, 97 GPS observations, policy, tariff and payment events. Four missing observations are intentional. The recommendation is calculated from the evidence.
- [suspension.json](../data/samples/suspension.json) supplies the restricted TKT-302 Safety review for D-55120. The [licence manifest](../data/samples/licences/manifest.json) maps four JPEGs to four synthetic Compliance reviews assigned to ADM-01. The expected OCR fields are used by the tests.
- The [hybrid-search policy corpus](../data/samples/policy-rag/README.md) supplies 13 text-searchable synthetic PDFs with 55 numbered clauses, a metadata manifest and retrieval smoke cases. Ticket details use the top permitted clause from this catalogue.

Run the [one-command setup](DEVELOPER_GUIDE.md#try-the-protected-case) from `frontend/`. It refreshes the old synthetic licence examples when their checksums match the prior manifest. For other changed inputs, use a fresh SQLite path and restart the API with that path. Policy wording must still pass the reviewed clause checks.

## Generate the local dataset

Run from the capstone directory after [backend setup](DEVELOPER_GUIDE.md#run-locally).

| Local source | Provenance |
| --- | --- |
| `data/nyc_tlc/raw/fhvhv_tripdata_2026-01.parquet` | January 2026 High Volume FHV trips from the [NYC Taxi and Limousine Commission](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page). |
| `data/nyc_tlc/raw/taxi_zone_lookup.csv` and `taxi_zones/taxi_zones.{shp,shx,dbf,prj}` in the same directory | NYC TLC zone catalogue and original projection. GPS coordinates are synthetic routes between zone anchors. |
| `data/customer_support/raw/Bitext_Sample_Customer_Support_Training_Dataset_27K_responses-v11.csv` | [Bitext support dataset](https://huggingface.co/datasets/bitext/Bitext-customer-support-llm-chatbot-training-dataset), [CDLA-Sharing 1.0](https://cdla.dev/sharing-1-0/). Retain the source README with the original CSV. |

See the [NYC terms](https://www.nyc.gov/main/terms-of-use) for the TLC source. Use the exports locally. TLC publishes a base passenger fare proxy for these trips. Synthetic estimates, settlement events and outcomes are exercise data.

```sh
PYTHONPATH=backend backend/.venv/bin/python -m scripts.build_operations_dataset
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/verify_operations_dataset.py -q -W error --tb=short
```

The generator reads one month of raw Parquet directly and publishes `data/generated/ride-hailing-operations/`. It uses seed `20261212` and proportional sampling across pickup hour, weekday/weekend, zone demand, trip distance and base fare. The default sample divides chronologically into 32,000 development and 8,000 holdout trips by NYC pickup time. A rebuild requires a fresh destination. Pass `--output` to write a second copy and compare its `manifest.json` with the first.

| Operational records | Count |
| --- | ---: |
| Trips and zones | 40,000 trips and 265 zones |
| Synthetic parties | 4,000 riders and 2,000 drivers |
| GPS | 2,000 trace plans and 29,958 individual points |
| Bitext-adapted chat and support | 20,000 contacts |
| Platform incidents | 600 alerts across five labelled incidents |
| Safety, licences and policies | 300 reports, 200 licence records and 20 policy records |
| Other linked records | 60 tariff records, 66 payment events, 70 policy questions and two private canary probes |
| **Total** | **99,541** |

The total counts JSONL input rows. PDF and PNG files are representations linked from their policy or licence records. Evaluation labels and the manifest are outside the input count. The manifest records sampling quotas, a SHA-256 digest of each raw input and exported file, and counts by path.

- `reference/` holds the zone catalogue and 20 synthetic, versioned policy PDFs for NYC and Bengaluru. The PDF text matches the structured clauses used in development import.
- `development/` and `holdout/` hold distinct trip, rider and driver populations. Bitext records retain the original row number. Rows may be reused within a split with a new trip and ride-specific context. Incident alerts and contacts share a 30-minute window and scoped city, zone and service.
- Each split's `restricted/` holds exact trip endpoints, GPS points, safety reports, licence originals and the synthetic phone, saved-home coordinate and licence canaries. Treat all case text as untrusted. The 1,440 × 960 JPEG originals in `restricted/licences/` use the [bundled RideDesk sample layout](../data/samples/licences/02_current_match.jpg). The PNGs in `licence-previews/` use the existing source-free placeholder. Keep the entire export local.
- GPS evidence records a planned 57-second routine schedule and a four-second schedule for selected investigations. Endpoints are retained and expected counts include intentionally missing samples. Routes include deviations, delays, spoofing and clean controls. The routes use geodesic legs between zone anchors with synthetic waypoints.
- `evaluation/` holds incident membership, dispute outcomes, safety severity and licence outcomes. Holdout safety wording differs from development. No answers are loaded by the importer. This is a synthetic holdout within one month, with the original October 2026 v4 evidence retained as history.

[Production sizing](ARCHITECTURES.md#6-production-sizing-and-operations) still targets 50,000 GPS updates per second, 2 million trips per day and 15 cities. The dataset uses NYC trips and runs independently of the scaled GPS replay and load drills.

## Import development data

Use a fresh SQLite database if you previously imported v4. Set `COPILOT_DB_PATH` to the new path when seeding, importing and starting the API. [Seed the demo accounts](DEVELOPER_GUIDE.md#try-the-protected-case) before import so disputes can be assigned to OP-01.

```sh
PYTHONPATH=backend backend/.venv/bin/python -m scripts.build_operations_dataset --import
```

The importer reads only the shared catalogue and development event sources. It checks digests before writing, sends safety reports through protected intake and records duplicate events on replay. It uses structured policy clauses. The generated licence files and privacy probes are offline fixtures. Use the bundled licence reviews for the authorisation and OCR demo.

New imported workbench tickets use the shared numeric allocator and the `TKT-XXX` or `TKT-XXXX` format. The protected ledger retains the dataset reference so replays resolve to the same ticket. Existing legacy references remain readable. The local allocator supports up to 9,999 numbered tickets.

## Dataset history

The generated v4 snapshot was retired in favour of the one-month operations export. The original public files, bundled demos and historical evidence remain available.

| Version | Evidence |
| --- | --- |
| v1 · January 2026 baseline | [Original generation](evidence/tasks/RHC-008/README.md) |
| <a id="five-month-nyc-sample-v2"></a>v2 · Five-month temporal split | [Temporal split](evidence/tasks/RHC-008A/README.md) |
| <a id="stratified-nyc-sample-v3"></a>v3 · Stratified monthly sampling | [Sampling comparison](evidence/tasks/RHC-008B/README.md) |
| <a id="import-v4-development-data"></a><a id="verify-frozen-datasets"></a>v4 · Evidence-linked disputes | [Historical verification](evidence/tasks/RHC-008C/README.md) |
