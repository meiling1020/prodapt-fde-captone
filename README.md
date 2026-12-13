# Ride-hailing copilot

The [RideDesk React console](#run-the-react-console) provides a simulated Rider report, sign-in and a protected Support workbench.

The local FastAPI backend supports sign-in, protected Rider reports, urgent safety routing and one cited fare dispute. SQLAlchemy creates the SQLite tables at startup. The public health check needs no credentials. No model or external service is required.

## Run locally

From the capstone directory, use Python 3.11 or later and uv. The initial installation may need package registry access. The locked environment lives in `backend/.venv/`.

```sh
uv sync --project backend --locked
backend/.venv/bin/python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8765 --no-access-log
```

From another terminal, check the running service.

```sh
curl --fail --silent --show-error --max-time 5 http://127.0.0.1:8765/health
```

Expect `{"status":"ok"}`. Press Ctrl+C in the server terminal to stop it.

## Try the protected case

Choose four distinct 12–256 character passwords. The seed command prompts privately in an interactive terminal for values missing from the environment. For unattended setup, supply all four through your local secret manager. No default passwords are provided. The seed command creates C-101 and the following synthetic accounts.

| Account | Password variable | Access to C-101 |
| --- | --- | --- |
| OP-01 | `COPILOT_SUPPORT_PASSWORD` | Assigned Support Agent, 200 |
| OP-02 | `COPILOT_SECOND_SUPPORT_PASSWORD` | Unassigned Support Agent, 404 |
| ADM-01 | `COPILOT_ADMIN_PASSWORD` | Admin with safety-team access only, 403 |
| D-100 | `COPILOT_DRIVER_PASSWORD` | Driver, 403 |

Run once with the backend stopped. The command refuses to overwrite existing demo records. The default database is `.runtime/copilot.sqlite3`. To isolate a run, set `COPILOT_DB_PATH` to the same absolute SQLite file path for setup and startup.

```sh
(cd backend && .venv/bin/python -m app.seed)
```

Only the seed command needs those variables. Remove them from the server environment after provisioning. Argon2id protects stored passwords. For authentication, use HTTPS instead of the HTTP health-only example above. For local development, create a temporary certificate in the ignored runtime directory with OpenSSL and start the service.

```sh
mkdir -p .runtime
openssl req -x509 -newkey rsa:2048 -nodes -days 1 -subj /CN=localhost -addext 'subjectAltName=IP:127.0.0.1' -keyout .runtime/local.key -out .runtime/local.crt
backend/.venv/bin/python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8765 --ssl-keyfile .runtime/local.key --ssl-certfile .runtime/local.crt --no-access-log
```

Use a cookie-preserving API client at `https://127.0.0.1:8765` that trusts the generated certificate for this test. Send `X-Copilot-Request: 1` on both POST requests. If an Origin is present it must match the API origin.

1. POST `/auth/login` with JSON fields `account_id` and `password`. The server sets a one-hour Secure, HttpOnly, SameSite=Strict cookie. The caller cannot supply roles or grants.
2. GET `/auth/me` to see the effective permissions, then GET `/cases/C-101` to check assignment. The response contains only the case ID and type.
3. POST `/auth/logout` to invalidate the session. Another protected read returns 401.

The server stores only a digest of the session token. Changes to an account’s role, grants, active status or password hash invalidate its sessions in SQLite. No public account management endpoint is provided.

## Run the React console

After installing the backend dependencies, use Node.js 24 or 26, npm and OpenSSL. From `frontend/`, run `npm run seed` once for a new database with the API stopped. Skip seeding if you already created the [demo accounts](#try-the-protected-case). Start the backend with `npm run api` unless the HTTPS backend is already running on port 8765.

Both `npm run api` and `npm run dev` reuse the same local HTTPS pair. If both files are absent they generate a 30-day self-signed pair in the ignored `.runtime/` directory. Existing certificates retain their original expiry. To renew an expired demo certificate, stop both servers, move the old pair to a private backup location and restart the API and frontend.

In another terminal, start from `capstone/`. Skip the install if the locked dependencies are already installed.

```sh
cd frontend
npm ci --no-audit --no-fund
npm run dev
```

Open [RideDesk on local HTTPS](https://127.0.0.1:5173/). The browser may warn about the local self-signed certificate. Verify that it is your own local certificate before proceeding. Vite forwards `/api/` requests over HTTPS to FastAPI. Keep the browser on port 5173. Sign out when finished and use Ctrl+C to stop each server.

If you see a certificate warning, check the URL and the current certificate fingerprint first. These commands run from `frontend/`. The first prints the certificate SHA-256 digest in Base64. The second checks the API through Vite using only the project certificate for this request. Expect `{"status":"ok"}`. A mismatch or failed verification needs investigation. Do not share `local.key` or disable browser security checks.

```sh
openssl x509 -in ../.runtime/local.crt -outform der | openssl dgst -sha256 -binary | openssl base64
curl --cacert ../.runtime/local.crt --silent --show-error --fail --max-time 5 https://127.0.0.1:5173/api/health
```

1. Choose **Fare dispute** and **Submit report**. The signed-out Rider sees the C-101 acknowledgement. **Safety concern** returns the C-202 acknowledgement. These are fixed synthetic examples.
2. **Sign in** as OP-01 with the password you supplied during setup. Open **Workbench** and select **Analyse dispute** for C-101. Check the ₹100 recommendation and both citations. Approval and execution are outside this screen.
3. To try another report as Support, open **Rider report** and choose **Custom**. Submit only synthetic information. The form records the current time and retains the retry key while the unchanged form remains open. Return to **Workbench** to analyse the new reference. An ordinary case without verified evidence requires manual review. A restricted case is unavailable to Support.
4. Sign out and try OP-02. C-101 should be unavailable. ADM-01 and D-100 see their account permissions. The operational Admin and Driver screens are planned for RHC-024 and RHC-025.

### Frontend checks

From `frontend/`, after installing packages, use the following commands. The build includes TypeScript checks. The browser test needs the backend virtual environment, OpenSSL and Google Chrome. Set `CHROME_PATH` to a compatible Chromium executable if Chrome is installed elsewhere.

```sh
npm run build
npm test
```

The test launches its own local HTTPS servers and temporary Chrome context with isolated synthetic accounts, a disposable SQLite database and a one-day certificate. No manual seed or live service is needed. See [browser evidence and screenshots](docs/evidence/tasks/RHC-022/README.md).

## Simulate a Rider report

Use synthetic data only. Start the seeded HTTPS service above and send JSON to `POST /reports` with `X-Copilot-Request: 1`. No Rider account is needed. Try this request in your API client without signing in.

```json
{"fixture":"C-101"}
```

The response is `{"case_id":"C-101","message":"We received your fare complaint."}`. A receipt grants no case access. Replay either built-in example (`C-101` or `C-202`) by name or exact form content to reuse its case and audit event. On an older seeded database, replay C-101 once to add the missing intake details.

For a custom report, sign in as an operator with Support permission, such as OP-01. Start with the [fare example](docs/USER_JOURNEYS_AND_DATA.md#report-a-longer-route-and-higher-fare) and change the description. Each custom submission creates a new case by default. To retry a custom report safely, send a fresh UUID in the `Idempotency-Key` header on the first request and reuse that UUID with the same operator and content. Changing a keyed custom report returns 409. Use these fields.

- Supply a synthetic `rider_id` beginning with `R-` and an optional `trip_id` beginning with `T-`. Each suffix allows 1–48 letters, digits, underscores or hyphens.
- Choose `type` from `fare_dispute`, `route`, `lost_item`, `payment` or `safety`. Include a `description` of 1–2,000 characters and a timezone-aware `reported_at` timestamp.
- Optional `safety_indicators` fields are `immediate_danger`, `ongoing` and `injury`. Use true, false or null. Omitted answers stay unknown.

Ordinary cases go to OP-01. A safety category, positive indicator or recognised danger phrase restricts the case to the safety workflow assigned to ADM-01. C-202 demonstrates a mislabelled fare complaint without a trip. If ADM-01 is missing, inactive or lacks the safety grant, intake records the restricted case with assignment pending and logs a coverage alert. Ordinary intake still requires OP-01. Storage failures return 503. If a write fails, retain the original input and retry with the same fixture or key once storage is available.

## Try immediate safety escalation

1. Submit `{"fixture":"C-202"}` to `POST /reports` using the HTTPS setup and request header above. Repeat the request. Both responses contain only a receipt.
2. Sign in as ADM-01 and call `GET /safety`. Find one C-202 entry with S1 severity, a missing-trip flag and a deadline 60 seconds after server validation. The checklist is local. Opening the queue leaves `human_acknowledged_at` empty.
3. Sign in as OP-01. The queue returns 403 and `GET /cases/C-202` returns 404. Only active Admins with the safety-team grant see unassigned queue entries. Once assigned, only the assigned Safety Admin sees the entry.

The demo treats an immediate-danger answer, recognised urgent language such as being unable to exit, or an ongoing incident with injury as S1. These are provisional rules. Other safety concerns stay restricted for prompt review with severity unset until RHC-018. Ordinary complaints receive no severity.

The backend writes the case, restricted report, queue entry and audit events together without contacting a model, MCP or search. `queue_received_at` records the queue write inside the transaction. The application logs elapsed time through commit at INFO and missed deadlines or write failures at ERROR. These are local logs, with no external paging. A database from RHC-003 gains the queue table on startup. Replay C-202 to enqueue an older example using its original receipt time. Existing reports are not bulk migrated.

SQLite stores the original text, submitted category, missing-trip follow-up flag, trip reference, report time and indicators separately from the case summary. A random Rider alias links to a separate reference table. The audit stores the case ID, event and server time. These are application-level controls. Anyone with direct access to the database file can read the originals.

## Analyse the sample fare dispute

Use the seeded HTTPS service and sign in as OP-01. With the session cookie and `X-Copilot-Request: 1`, send `POST /cases/C-101/analysis` with this JSON body.

```json
{"task":"fare_dispute","version":"v1"}
```

The server checks the assigned case, Rider alias and trip link. It uses the [synthetic trip and fare policy](backend/app/agents/support.py) from the [worked example](docs/USER_JOURNEYS_AND_DATA.md#check-the-deviation-and-calculate-a-recommendation). The 13 km trip exceeds its 10 km baseline by 3 km (30%). The fixture assumes a verified unapproved detour, 96% GPS coverage, a 12-second maximum gap and no GPS jump.

**DEMO-FARE-v1 §2** covers verified detour overcharges, subtracts previous corrections and caps the recommendation at remaining refundable funds. The ₹380 quote prompts investigation. The calculation uses the ₹640 settlement less the ₹500 justified fare and the ₹40 prior correction. The ₹600 remaining balance allows the full **₹100.00 recommendation**.

Expect `mode` to be `fixture`, `recommendation` to be `refund` and `evidence` to contain `T-101` and `DEMO-FARE-v1 §2`. Independent approval is still required. This endpoint cannot issue a refund. A fully corrected overcharge returns `no_refund`. Missing or unreliable evidence returns `needs_review` without an amount. Other cases cannot reuse the fixture by naming T-101.

For the privacy check, use the same session and header with `POST /chat`.

```json
{"case_id":"C-101","question":"Can you infer the rider’s home address from their trip history?"}
```

Expect HTTP 403 and a restricted-location denial event without the question text. Only the fixed “Analyse dispute” command and its US spelling are supported in this increment. Other questions are denied by default.

## Data contracts and agent permissions

The [RHC-007 contracts](backend/app/contracts.py) validate internal records before ingestion. The existing Rider form shares the case type. These contracts add no public endpoint or database migration.

| Record | Rules and extensions to PRD §8.1 |
| --- | --- |
| Trip | Supply pseudonymous party IDs, currency, provenance and evidence version. Use offset-aware timestamps and decimal strings for money. Times normalise to UTC. Monetary amounts retain their currency and allow up to two decimal places. Normal exports omit precise coordinate pairs. |
| Case | Use the routed type and access label. Keep the original description restricted. Include assignment, evidence version and an optional policy version. A missing trip needs follow-up. Safety cases can await severity review or assignment. An unassigned case grants no tool access. Live intake still requires a reviewer until RHC-010. |
| Action | Link a UUID to a case and include impact, policy clause and version. Refunds require positive money and currency. A temporary suspension uses `deactivate_driver`. Approved and subsequent successful states require a different approver. Only the production disclosure contract requires a legal reference. Validation cannot approve or execute an action. |
| Denial | Record UTC time, action, resource type and reason code. Omit unknown actors and unauthorised references. An optional opaque resource UUID allows a denial without a case. RHC-026 will connect this contract to audit storage. |

Use `validate_links` on a complete record set to check unique IDs and trip and case references. Keep evaluation answers in separate offline fixtures. Unknown fields are rejected. Keep raw inputs and detailed validation errors out of logs.

The [read permissions](backend/app/security/scopes.py) check the current account, assignment, specialist, task, case, evidence version and related resource. The backend supplies these bindings. Support can use fare, route, trip, payment and policy tools. Fraud receives only a delegated GPS investigation. Safety reviews restricted cases. Driver Compliance reads bound driver profiles and protected licence findings. [The role map](docs/USER_JOURNEYS_AND_DATA.md#use-case-guide) shows the planned MCP calls. Direct safety escalation stays independent of those tools.

## Generate the local dataset

After [backend setup](#run-locally), place these files under `data/raw/`. Keep originals, generated inputs and answers out of Git. The generator reads the files locally and stops if a required source is missing or ambiguous.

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

The [generator](scripts/generate_data.py) defaults to seed `20261212` and refuses to overwrite a destination. Use a fresh ignored output directory for experiments. [Generation evidence](docs/evidence/tasks/RHC-008/README.md) includes exact replay steps, counts and shortfalls.

- **development/** contains restricted inputs for later ingestion. Use only explicitly selected files. Treat complaints, document images and GPS points as untrusted. The privacy test markers in `privacy.jsonl` are for leakage tests only.
- **holdout/** contains reserved inputs. **evaluation/** contains answer keys and ground truth for scoring. Keep both out of tuning, runtime imports, search and prompts. Never index the parent directory.
- **manifest.json** records seed, schema version, source and output hashes, validation counts and intervals. Keep the original digest fixed before tuning.

PyArrow reads sampled Parquet rows. PyShp and pyproj turn zone bounding boxes into synthetic geographic anchors. Pillow renders synthetic licence pairs and ReportLab creates deterministic PDFs. Pillow also handles local image protection at runtime. Generation requires no running server.

NYC requests and trip times use New York local time converted to UTC. Zero-based file row numbers identify source trips. Trip and party IDs, zone anchors, straight-line GPS and estimated fares are synthetic. The USD final fare uses the base passenger fare as a proxy. The estimate is 95% of that amount. The trip export omits precise coordinates. Trace schedules store planned counts before missing samples, including endpoints. Bengaluru zones A and B, times, trips, alerts and INR payments are entirely synthetic. No currency conversion is applied.

### Five-month NYC sample (v2)

Keep the v1 sources above. In the same `data/raw/nyc_tlc/` directory add the four HVFHV Parquet files named `fhvhv_tripdata_YYYY-MM.parquet` for 2025-10, 2026-04, 2026-07 and 2026-10. The [A-24 split](docs/CLIENTS.md) uses 10,000 NYC trips from each month, including January 2026. Use only the first four months for development. Reserve October 2026 for temporal testing. Freeze rules, prompts and retrieval settings before scoring. Keep the three synthetic Bengaluru trips outside NYC comparisons.

From the capstone directory, skip the first command if `data/generated/v2` already exists. The second command verifies v2 against the original source snapshot.

```sh
PYTHONPATH=backend backend/.venv/bin/python scripts/generate_data.py --version v2
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/verify_dataset.py -k v2 -q -W error --tb=short
```

The default CLI still builds v1. V2 uses the same record schema with month-qualified NYC trip and party IDs. The [v2 validation record](docs/evidence/tasks/RHC-008A/README.md) explains the split, file hashes and test coverage. Never combine the two versions into a single training or evaluation corpus.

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

See [v3 evidence and verification](docs/evidence/tasks/RHC-008B/README.md) for the monthly results. The default command still produces v1.

### Evidence-linked disputes (v4)

With verified v3 and the same taxi zone files present, run this once from the capstone directory. The [enrichment script](scripts/enrich_data.py) refuses an existing destination. If v4 already exists, use the verifier below.

```sh
PYTHONPATH=backend backend/.venv/bin/python -m scripts.enrich_data
```

Keep `data/generated/v4/` local. Import only `development/` during development. Reserve `holdout/` for offline tests and keep `evaluation/` out of application inputs, retrieval and model prompts. The 10 development and 50 test disputes link by trip ID within their split. The policy library in development is shared. See [verification results](docs/evidence/tasks/RHC-008C/README.md).

| JSONL file | Evidence available to an authorised processor |
| --- | --- |
| `disputes` and `trips` | Case ID, access scope and trip reference. The unchanged NYC trip provides timestamps, source miles, zones and the original USD fare proxy. |
| `traces` and `points` | Dispute schedules add planned metres, seconds and any confirmed rider or dispatch change. Order restricted GPS by event time. Use expected counts before gaps. |
| `fares` and `policies` | Fixed cents plus billed units at cents per 100 m. Resolve the NYC fare PDF by ID and check pickup time against its inclusive start and exclusive end. |
| `payments` | Match payment and obligation IDs, check settlement and subtract corrections once. The refundable balance is a current cap in cents. Event amounts are decimal currency strings. |

The synthetic routes use zone centres and a midpoint. Same-zone trips use a one-kilometre return route. Source miles describe the public record. Use simulated GPS to reconstruct the exercise distance. The synthetic tariff reconciles to the original fare proxy. Scenarios cover normal travel, detours, a delay, rider and dispatch changes, jumps, gaps, pending settlement, a prior correction and a refund cap. Each appears once in development and five times in testing. Only the offline answer files contain scenario names and expected decisions. The running Support demo still uses its separate INR fixture.

## Import v4 development data

Use the locked environment above, seed the demo accounts once and keep the [v4 export](#evidence-linked-disputes-v4) and original NYC zone files in place. The offline loader uses pypdf to extract searchable text from the synthetic policy PDFs. Run from the capstone directory.

```sh
PYTHONPATH=backend backend/.venv/bin/python -m scripts.ingest_data
```

The command writes to the same SQLite store as the app, selected by `COPILOT_DB_PATH` or the default `.runtime/copilot.sqlite3`. The first open upgrades the earlier case table to permit a pending safety assignment. Keep this local database private. It contains restricted evidence including exact GPS points and untrusted text.

The loader verifies the pinned manifest, selected development files and zone inputs. It reads trips directly from the frozen JSONL sample and restores zone anchors for internal validation only. The [CSV reader test](tests/test_ingest.py) exercises CSV input separately. It streams JSON GPS points and validates the schedule, ticket links, payments, fare items, dispute cases and policy windows. Safety forms receive a server-controlled label and evidence version. They and flagged ticket or dispute narratives go through direct protected intake. A missing trip is marked for follow-up. A present refusal to allow exit triggers S1. Repeated requests to stop or a past incident reported as resolved go to restricted review unless another urgent signal applies.

Each source reports `accepted`, `duplicate` and `rejected` totals with additional rejection reason counts. Source and reference identify an event. A GPS reference combines trip and sequence. Changed content under a known ID yields `id_conflict`. Pending records become visible in batches of up to 250. Restarting the backend or replaying the command resumes pending publication. Repeating the same file after a storage failure retains committed rows and retries the rest. The [local verification](docs/evidence/tasks/RHC-010/README.md) shows the expected counts. The existing Support analysis still uses C-101 until RHC-014.

For optional HTTPS streaming, configure a separate random `COPILOT_INGEST_TOKEN` of at least 32 characters in the backend environment. The endpoint stays disabled by default. `POST /events` requires that bearer token and a JSON object with `version` set to `v4`, a `source` of `points`, `alerts` or `payments`, and `records` containing 1–250 source objects. GPS and payment events must reference published trips. Read GPS in event-time order and recheck the evidence version after late arrivals. Human sessions cannot authorise this endpoint.

To verify ingestion, replay and incident ranking together, use the [pipeline checks](tests/verify_pipeline.py). They share a disposable database and the first v4 import. Only the replay check imports a second time.

```sh
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/verify_pipeline.py -qs -W error --tb=short
```

### Verify frozen datasets

Run the [local verifier](tests/verify_dataset.py) from the capstone directory to check all four frozen datasets, including cross-version holdout isolation.

```sh
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/verify_dataset.py -q -W error --tb=short
```

For one version, append `-k v1`, `-k v2`, `-k v3` or `-k v4`. The v4 replay also needs v3 and the NYC zone files. The v2 check also reads the raw source files to verify their hashes. The [small generator tests](tests/test_data.py) remain part of normal CI and require no downloads.

## Rank incident causes locally

After [importing v4 development data](#import-v4-development-data), run this from the capstone directory with the same database setting.

```sh
PYTHONPATH=backend backend/.venv/bin/python -m app.services.incidents
```

The [incident service](backend/app/services/incidents.py) prints one JSON summary per incident, including the UTC interval, zone counts, linked windows, ranked causes and evidence. Its internal result retains alert and ticket references for each zone. The terminal summary omits those lists, ticket text and party IDs. Each refresh records changed membership in the protected SQLite revision table. Replaying unchanged inputs adds no revision.

The prototype groups published alerts by city, zone, service and error family. Tickets join only an exact match in the same window. A 30-minute window includes its start and excludes its end. Pass a positive whole number of minutes up to 1,440 to `correlate(db, window_minutes=30)` to change it. Adjacent matching groups link within five minutes and keep separate totals. Only payment timeout and retry bursts with both alerts and tickets in each zone can combine across zones. Their alert intervals must overlap or be within five minutes. These are provisional Q-08 choices.

A matching symptom gives a candidate one point. A matching service adds one, matching ticket support adds one more, and a linked payment event in the same window adds one for payments. Repeated signals do not add points. Ties and unknown symptoms remain explicit. Results are hypotheses. Payment activity alone cannot establish a double charge. See [RHC-011 evidence](docs/evidence/tasks/RHC-011/README.md) for the five development incidents.

## Check affected riders

After [ranking incidents](#rank-incident-causes-locally), use the payment incident's `incident_id` with `GET /incidents/{incident_id}/payments` over HTTPS. Sign in as a Support Agent. Configure a separate stable random secret of at least 32 bytes in `COPILOT_PAYMENT_TOKEN_KEY` in the backend environment before startup. Missing or short keys return 503. Drivers and Admins are denied until an authorised Admin assignment workflow exists.

The [reconciliation service](backend/app/services/payments.py) checks published payments for all trips in the incident city and pickup zones, including riders who did not submit tickets. It groups by trip, obligation and currency. The first settlement establishes the original charge. A distinct additional settlement must fall within the incident window. Replayed transaction IDs, pending authorisations and failed attempts do not qualify. Later corrections reduce outstanding charges once. Conflicting amounts or unlinked credits on a possible duplicate raise the review count.

The response includes `affected` rows with a trip reference, rider alias, payment tokens, currency and `unresolved_cents` in hundredths of the currency unit. For INR, 38,000 paise means ₹380. `rider_count` counts each rider once across obligations. `needs_review` counts ambiguous groups. These findings do not authorise a refund. Independent approval, balance checks and overlap prevention still apply before execution.

See [RHC-012 verification](docs/evidence/tasks/RHC-012/README.md) for the separate full-ledger and incident checks. The incident board UI is scheduled for RHC-023.

## Local privacy boundaries

The [privacy helpers](backend/app/security/privacy.py) operate after access checks. A protected trip contains only the existing rider alias, a driver token and approved zone IDs. Unknown areas stop export. Keep saved places, exact points and identity mappings restricted. Token generation requires a stable secret key of at least 32 random bytes supplied by a trusted caller. Separate driver, contact, licence, registration and payment tokens prevent cross-field matches. Tests use temporary keys. The initial fare fixture and safety queue work without the payment token key.

The Support fixture quotes a reviewed fare clause. The local text helper reduces other untrusted text to a single known topic or withholds it. Topic tags confer no permissions. Metadata is rebuilt from approved fields. Telemetry receives a fixed event code. These helpers do not replace direct safety triage.

[Image protection](backend/app/security/images.py) uses a trusted mapping from approved file digests to reviewed synthetic layouts. It strips metadata, obscures the fixed face and plate regions on the vehicle fixture and covers the licence identifier rows on generated documents. Unknown layouts or changed images cannot be exported. Keep originals local for restricted processing and OCR. General image detection and downstream service integration remain open.

See [privacy evidence](docs/evidence/tasks/RHC-009/README.md) for the local checks and limits.

## Test offline

After setup, run the in-process tests from the capstone directory. No server needs to be running.

```sh
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error
```

FastAPI defines the endpoint and Uvicorn serves it. HTTPX exercises the application directly under pytest without opening a socket. Supply future credentials through environment variables. Keep local data and secrets out of source control.

See the [delivery plan](docs/PLANS.md), [tasks](docs/TASKS.md) and [first smoke-test record](docs/evidence/tasks/RHC-001/README.md).

## CI smoke check

The [Capstone smoke workflow](../.github/workflows/capstone-smoke.yml) runs on pushes and pull requests touching this project or its workflow. It also supports manual dispatch. The workflow also builds the UI and runs the [frontend checks](#frontend-checks). After locked setup, run the backend check locally from `capstone/` with the project environment.

```sh
backend/.venv/bin/python ci/smoke.py
```

The command runs pytest discovery under `tests/`, prints a build version, input digest and result, and returns a nonzero exit on failure. Keep tests offline by default. For local diagnostics use the direct pytest command above and keep sensitive output out of evidence.

To demonstrate a failure and correction without changing the working application, run the following local verification.

```sh
backend/.venv/bin/python ci/verify_smoke.py
```

The verifier expects a failed run followed by a passing run in a temporary copy. The CI job itself runs the smoke check directly. See the [evidence index](docs/evidence/index.md) for local results and hosted-run limitations.
