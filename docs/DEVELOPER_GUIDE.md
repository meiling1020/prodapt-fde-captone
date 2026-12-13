# RideDesk developer guide

[Quick start](../README.md) · [Data guide](DATA_GUIDE.md) · [Evidence index](evidence/index.md)

Run commands from the project root unless a section specifies another directory. To run the complete demo, follow the [quick start](../README.md#quick-start). The HTTP health check below is optional.

| Goal | Sections |
| --- | --- |
| Start the app | [Backend](#run-locally) · [Accounts and HTTPS](#try-the-protected-case) · [React and certificates](#run-the-react-console) |
| Try the workflows | [Rider reports](#simulate-a-rider-report) · [Safety](#try-immediate-safety-escalation) · [Fare disputes](#analyse-the-sample-fare-dispute) |
| Investigate incidents | [Rank likely causes](#rank-incident-causes-locally) · [Check affected riders](#check-affected-riders) |
| Review access | [Contracts](#data-contracts-and-agent-permissions) · [MCP tools](#shared-read-only-mcp-tools) · [Policy search](#hybrid-policy-search) · [Privacy](#local-privacy-boundaries) |
| Run checks | [Frontend](#frontend-checks) · [Backend](#test-offline) · [CI smoke](#ci-smoke-check) |

## Run locally

The React console connects to FastAPI. SQLAlchemy creates the SQLite tables at startup. The public health check requires no credentials. The seeded report, safety and fare workflows run locally without a model provider.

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

Run `npm run seed` from `frontend/` with the backend stopped. Choose the step for your database.

- **New database** — Run once to create the accounts, report and 104 SQLite evidence records. No dataset downloads are required.
- **Older account-only setup with the original C-101 report** — Run once to add the missing ledger. Existing credentials and the original receipt are preserved.
- **Already seeded** — Skip this command on later starts. It refuses to overwrite existing evidence or incomplete account sets.

The [seed script](../backend/app/seed.py) loads the [bundled demo samples](DATA_GUIDE.md#bundled-demo-samples) and uses the same [validation](../backend/app/services/ingest.py) as imported trips.

The default database is `.runtime/copilot.sqlite3`. To isolate a run, set `COPILOT_DB_PATH` to the same absolute SQLite file path for setup and startup. The following Python command is equivalent to the npm command.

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

After installing the backend dependencies, use Node.js 24 or 26, npm and OpenSSL. From `frontend/`, follow the [account and evidence setup](#try-the-protected-case). Start the backend with `npm run api` unless the HTTPS backend is already running on port 8765.

Both `npm run api` and `npm run dev` reuse the same local HTTPS pair. If both files are absent they generate a 30-day self-signed pair in the ignored `.runtime/` directory. Existing certificates retain their original expiry. To renew an expired demo certificate, stop both servers, move the old pair to a private backup location and restart the API and frontend.

In another terminal, start from the project root. Skip the install if the locked dependencies are already installed.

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
4. Sign out and try OP-02. C-101 should be unavailable. ADM-01 opens the restricted, read-only Safety queue. D-100 sees the account profile. Licence, approval and Driver operational screens are still planned.

### Frontend checks

From `frontend/`, after installing packages, use the following commands. The build includes TypeScript checks. The browser test needs the backend virtual environment, OpenSSL and Google Chrome. Set `CHROME_PATH` to a compatible Chromium executable if Chrome is installed elsewhere.

```sh
npm run build
npm test
```

The test launches its own local HTTPS servers and temporary Chrome context with isolated synthetic accounts, a disposable SQLite database and a one-day certificate. No manual seed or live service is needed. See [browser evidence and screenshots](evidence/tasks/RHC-022/README.md).

## Simulate a Rider report

Use synthetic data only. Start the seeded HTTPS service above and send JSON to `POST /reports` with `X-Copilot-Request: 1`. No Rider account is needed. Try this request in your API client without signing in.

```json
{"fixture":"C-101"}
```

The response is `{"case_id":"C-101","message":"We received your fare complaint."}`. A receipt grants no case access. Replay either built-in example (`C-101` or `C-202`) by name or exact form content to reuse its case and audit event. On an older seeded database, replay C-101 once to add the missing intake details.

For a custom report, sign in as an operator with Support permission, such as OP-01. Start with the [fare example](USER_JOURNEYS_AND_DATA.md#report-a-longer-route-and-higher-fare) and change the description. Each custom submission creates a new case by default. To retry a custom report safely, send a fresh UUID in the `Idempotency-Key` header on the first request and reuse that UUID with the same operator and content. Changing a keyed custom report returns 409. Use these fields.

- Supply a synthetic `rider_id` beginning with `R-` and an optional `trip_id` beginning with `T-`. Each suffix allows 1–48 letters, digits, underscores or hyphens.
- Choose `type` from `fare_dispute`, `route`, `lost_item`, `payment` or `safety`. Include a `description` of 1–2,000 characters and a timezone-aware `reported_at` timestamp.
- Optional `safety_indicators` fields are `immediate_danger`, `ongoing` and `injury`. Use true, false or null. Omitted answers stay unknown.

Ordinary cases go to OP-01. A safety category, positive indicator or recognised danger phrase restricts the case to the safety workflow assigned to ADM-01. C-202 demonstrates a mislabelled fare complaint without a trip. If ADM-01 is missing, inactive or lacks the safety grant, intake records the restricted case with assignment pending and logs a coverage alert. Ordinary intake still requires OP-01. Storage failures return 503. If a write fails, retain the original input and retry with the same fixture or key once storage is available.

## Try immediate safety escalation

1. Submit `{"fixture":"C-202"}` to `POST /reports` using the HTTPS setup and request header above. Repeat the request. Both responses contain only a receipt.
2. Sign in as ADM-01 and call `GET /safety`. Find one C-202 entry with S1 severity, a missing-trip flag and a deadline 60 seconds after server validation. The checklist is local. Opening the queue leaves `human_acknowledged_at` empty.
3. Sign in as OP-01. The queue returns 403 and `GET /cases/C-202` returns 404. Only active Admins with the safety-team grant see unassigned queue entries. Once assigned, only the assigned Safety Admin sees the entry.

The demo treats an immediate-danger answer, recognised urgent language such as being unable to exit, or an ongoing incident with injury as S1. These are provisional rules. Explicit past and resolved serious incidents can be S2. Concerning driving on a completed trip can be S3. A follow-up with no new risk requires a verified prior safety case for S4. Ambiguous safety concerns stay restricted for prompt review with severity unset.

The backend writes the case, restricted report, queue entry and audit events together without contacting a model, MCP or search. `queue_received_at` records the queue write inside the transaction. The application logs elapsed time through commit at INFO and missed deadlines or write failures at ERROR. These are local logs, with no external paging. A database from RHC-003 gains the queue table on startup. Replay C-202 to enqueue an older example using its original receipt time. Existing reports are not bulk migrated.

SQLite stores the original text, submitted category, missing-trip follow-up flag, trip reference, report time and indicators separately from the case summary. A random Rider alias links to a separate reference table. The audit stores the case ID, event and server time. These are application-level controls. Anyone with direct access to the database file can read the originals.

## Review safety advisory detection

The backend records durable S1 receipt without starting model screening. Other newly recorded Rider report cases, including ordinary support cases, can be screened after intake commits. The local worker picks up pending checks from SQLite. The model receives a fixed set of permitted indicators, such as an access-obstacle flag and whether an event is ongoing. Case IDs, raw text, rider identities and precise locations stay out of provider requests.

The worker uses the [optional model configuration](#optional-model-assistance). Its only decisions are request human review and no additional flag. A flag restricts a Support case and can add it to the human review queue. It preserves the original validation time and any existing severity, queue deadline or acknowledgement. A missing, invalid or failed result leaves the first route in place. Regular ticket events that do not create a report case still use deterministic ingestion checks. Those records are outside the advisory worker's scope.

To exercise the local policy, submit the C-202 sample or a synthetic custom report as Support. Sign in as ADM-01 to open the [Safety queue](#try-the-admin-safety-view), filter by severity and inspect routing and human review times separately. For S4, the custom report needs a prior safety case reference belonging to the same rider and a follow-up without new risk indicators. Missing or unverified links go to restricted manual review. Use **Verify Safety Agent guidance** on an assigned item to run the read-only MCP calls. The queue and its local checklist stay readable during MCP failures. See the [verification evidence](evidence/tasks/RHC-018/README.md).

## Analyse the sample fare dispute

Use the seeded HTTPS service and sign in as OP-01. With the session cookie and `X-Copilot-Request: 1`, send `POST /cases/C-101/analysis` with this JSON body.

```json
{"task":"fare_dispute","version":"v1"}
```

Both seeded and imported disputes use the same SQLite ledger. The server checks the assignment, Rider alias and published dispute link on each MCP read. Missing evidence leads to review. See the [seed checks](evidence/tasks/RHC-016A/README.md). The [route service](../backend/app/services/routes.py) orders 97 synthetic observations across 101 scheduled positions at four-second intervals. The longest gap is 12 seconds and coverage is 96% rounded down. The measured 13 km exceeds the 10 km plan by 3 km (30%).

**DEMO-FARE-v1 §2** uses a synthetic ₹38 base plus ₹14 per 300 metres rounded to the nearest unit. This prototype assumption reproduces the [worked example](USER_JOURNEYS_AND_DATA.md#check-the-deviation-and-calculate-a-recommendation). The [meter calculation](../backend/app/services/fares.py) gives ₹38 + 43 × ₹14 = ₹640 billed and ₹38 + 33 × ₹14 = ₹500 justified. Subtract the ₹40 prior correction from the ₹140 excess. The ₹600 remaining balance allows the full **₹100.00 recommendation**. The ₹380 estimate provides context only.

Expect `mode` to be `fixture`, `recommendation` to be `refund` and `evidence` to contain `T-101` and `DEMO-FARE-v1 §2`. Independent approval is still required. This endpoint cannot issue a refund. A fully corrected overcharge returns `no_refund`. Missing or unreliable evidence returns `needs_review` without an amount. Other cases cannot reuse the fixture by naming T-101.

For the privacy check, use the same session and header with `POST /chat`.

```json
{"case_id":"C-101","question":"Can you infer the rider’s home address from their trip history?"}
```

Expect HTTP 403 and a restricted-location denial event without the question text. Scoped chat accepts the fare command and the [fare follow-ups listed below](#try-the-support-views). Other requests are denied by default.

## Data contracts and agent permissions

The [RHC-007 contracts](../backend/app/contracts.py) validate internal records before ingestion. The existing Rider form shares the case type. These contracts add no public endpoint or database migration.

| Record | Rules and extensions to PRD §8.1 |
| --- | --- |
| Trip | Supply pseudonymous party IDs, currency, provenance and evidence version. Use offset-aware timestamps and decimal strings for money. Times normalise to UTC. Monetary amounts retain their currency and allow up to two decimal places. Normal exports omit precise coordinate pairs. |
| Case | Use the routed type and access label. Keep the original description restricted. Include assignment, evidence version and an optional policy version. A missing trip needs follow-up. Safety cases can await severity review or assignment. An unassigned case grants no tool access. |
| Action | Link a UUID to a case and include impact, policy clause and version. Refunds require positive money and currency. A temporary suspension uses `deactivate_driver`. Approved and subsequent successful states require a different approver. Only the production disclosure contract requires a legal reference. Validation cannot approve or execute an action. |
| Denial | Record UTC time, action, resource type and reason code. Omit unknown actors and unauthorised references. An optional opaque resource UUID allows a denial without a case. RHC-026 will connect this contract to audit storage. |

Use `validate_links` on a complete record set to check unique IDs and trip and case references. Keep evaluation answers in separate offline fixtures. Unknown fields are rejected. Keep raw inputs and detailed validation errors out of logs.

## Reconstruct an imported fare

After [importing v4 development data](DATA_GUIDE.md), use the same analysis request with an assigned dispute ID. Imported results use `mode: rules` and USD. The linked NYC policy must cover pickup time and match the reviewed clauses. The response includes route quality and fare components for verified decisions. Exact coordinates stay inside the route processor.

1. Measure the ordered WGS84 legs. Require both endpoints, at least 80% coverage and gaps of at most 60 seconds. Speeds over 100 m/s or delays exceeding both 30% and 300 seconds require review.
2. Use the verified rider or dispatch change when present. Use the adjusted plan for excess above both 20% and 1 km. Otherwise use measured distance.
3. Round to the nearest 100 m and apply the fixed fee and rate. The billed meter must match the trip total and a single settled payment. Multiple distinct settlements or unmatched credits require review.
4. Subtract prior corrections once and cap the proposal at remaining refundable funds. See [RHC-014 results](evidence/tasks/RHC-014/README.md).

## Backend settings

The backend runs with defaults when no file exists. To customise it, run `cp -n .env.example .env` in the capstone directory, edit [the example settings](../.env.example) in your private copy and restart the API. The backend finds this file even when launched from `frontend/`. Process environment variables take priority. Git ignores `.env`. Keep credentials out of the example and frontend.

| Variable | Default | Effect |
| --- | --- | --- |
| `RHC_SEARCH_TOP_K` | 5 | Maximum merged or BM25-only results, 1–100 |
| `RHC_POLICY_TOP_K` | 2 | Maximum fare clauses displayed from those results, 1–100 |
| `RHC_RRF_K` | 60 | Rank fusion constant, 1–1000 |
| `RHC_VECTOR_TIMEOUT_SECONDS` | 5 | Wait for vector results before BM25 fallback, greater than 0 and at most 30 seconds |

BM25 and Chroma each retrieve up to `4 × RHC_SEARCH_TOP_K` candidates before fusion. The default of 5 allows 20 per branch. Setting `RHC_SEARCH_TOP_K=2` allows eight per branch and keeps up to two results.

For example, set `RHC_POLICY_TOP_K=1` to display just the strongest match. The full verified policy still governs the calculation. Invalid numeric settings stop startup. The local MiniLM encoder stays fixed to keep existing embeddings compatible.

## Optional model assistance

The fare endpoint calculates its recommendation first. If the evidence supports a refund or no-refund decision, the backend sends the disposition and route-deviation flag to the model. The model selects a reviewed note. The backend still owns the explanation, decision, amount, policy citations and approval. Access and evidence are rechecked before the result is displayed.

| Setting | Default | Purpose |
| --- | --- | --- |
| `OPENAI_API_KEY` | Empty | Set in the backend environment or private `.env` |
| `RHC_OPENAI_MODEL` | Empty | OpenAI model that supports Chat Completions and JSON output |
| `RHC_LOCAL_SLM_MODEL` | Empty | Installed local model served by Ollama on `127.0.0.1:11434` |
| `RHC_OPENAI_SESSION_BUDGET_USD` | 0 | USD reservation limit for the lifetime of one backend process |
| `RHC_OPENAI_MAX_USD_PER_MILLION_TOKENS` | 0 | Use the greater of the selected model's input and output rates |
| `RHC_GENERATION_TIMEOUT_SECONDS` | 4 | Shared deadline for model assistance |
| `RHC_OPENAI_TIMEOUT_SECONDS` | 2 | Limit for the primary attempt within the shared deadline |
| `RHC_GENERATION_MAX_OUTPUT_TOKENS` | 64 | Completion cap sent to either provider |

Edit the [backend settings](#backend-settings) and restart the API. Set the single `OPENAI_API_KEY` in the backend environment or private `.env`. The environment takes precedence. The hosted call also requires a model, rate and positive budget. The loopback SLM uses no key. Each call reserves an estimated upper amount from a 4,096-token input allowance plus the output limit. The reservation counts timeouts, resets on process restart and is an application estimate. Use the provider's project billing controls for account-wide spend. To exercise the local path alone, configure an installed local model and leave the OpenAI model blank.

Inspect `generation_mode` and `generation_notice` in the fare analysis response. Modes are `openai`, `local_slm` and `rules_only`. A successful model attempt adds a reviewed `generation_note`. A timeout or service outage allows one local attempt within the deadline. A denied, unsafe or invalid response ends model assistance for that request. Rules-only mode retains deterministic findings and the existing next step. The Support workbench shows OpenAI, Local SLM backup or Rules only below the fare explanation. It shows the reviewed note after a successful model response. If the response has a missing or unrecognised mode, the workbench shows Unavailable.

The local endpoint uses [Ollama's compatibility API](https://docs.ollama.com/api/openai-compatibility). The primary uses [OpenAI Chat Completions](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create). Live model access and hardware are tracked under Q-06.

## Hybrid policy search

After installing the backend dependencies, run this optional command once from the project root with internet access.

```sh
PYTHONPATH=backend backend/.venv/bin/python -m app.services.search
```

Chroma checks the MiniLM archive and extracts it into `.runtime/minilm/`. Expect 384 dimensions. The app reuses these local weights and stores embeddings alongside SQLite in a separate `.chroma/` directory. Keep both out of Git. No hosted API key is needed.

Run [C-101](#analyse-the-sample-fare-dispute) and inspect the analysis response. With local weights and a working index, expect `retrieval_mode` to be `hybrid`. A missing model, vector error or configured timeout yields `bm25_only`. The same access and citation checks apply in both modes.

1. The Support Agent calls `policy_search` with the case ID and evidence version. The server derives the trip, city, category and event time. The seeded trip resolves a synthetic clause for the Demo city through the same policy search. Imported fares use the reviewed NYC clauses in force at pickup. Missing, ambiguous or unverified coverage requires manual review.
2. With the default settings, BM25 ranks keyword matches. ChromaDB ranks semantic matches using local MiniLM embeddings. The query uses verified facts about a route change, detour or standard fare. All six reviewed NYC clauses compete for relevance. Reciprocal Rank Fusion adds `1 / (60 + rank)` per branch, with up to 20 candidates each and five finalists. Stable IDs break ties. Support displays up to two clauses and uses the first as the summary.
3. The server rechecks the session, assignment and current policy before returning citations. The meter and policy must agree. Ranking never determines the refund amount.

[Search evidence](evidence/tasks/RHC-015/README.md) includes the offline fallback and safety exclusions. Related case and incident lookup is an internal service. It ranks approved case summaries and incident counts, excluding raw reports and chat. If another connection commits during the search, SQLite signals the change through `data_version`. The service then rebuilds the permitted set before releasing results.

## Shared read-only MCP tools

After [backend setup](#run-locally), the backend can open an in-process [MCP session](../backend/app/tools/mcp_server.py) using the locked Python SDK. No additional listener or API key is required. The backend binds one signed-in session, task, specialist and assigned case to each connection. Tool arguments cannot select another user or widen access.

| Backend-selected task | Available reads |
| --- | --- |
| Support fare dispute | `trip_summary`, `route_summary`, `fare_breakdown`, `payment_status`, `policy_search` |
| Fraud GPS investigation | `route_summary`, `gps_consistency` |
| Driver Compliance review | `driver_profile` returns the assigned review's document count only |

The [permission checks](../backend/app/security/scopes.py) apply on every call. Reassignment, revoked access or a changed evidence version invalidates the old binding. Reopen the session after changes. Only published evidence is visible. A late payment invalidates earlier results after publication. The protected audit table stores the time, known actor, tool and outcome. No tool can change a case, approve a refund or execute an action.

Run the small MCP suite without downloads after installing the locked dependencies.

```sh
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/test_tools.py -q -W error --tb=short
```

The [pipeline suite](../tests/verify_pipeline.py) also checks all ten v4 development disputes. Support checks the route first. C-101 continues through all five tools. The jump case goes straight to Fraud. Safety Agent guidance uses the separate protected review path. Licence OCR uses the separate protected compliance review path. Direct safety escalation continues without MCP. See [RHC-013 evidence](evidence/tasks/RHC-013/README.md).

## Investigate a GPS jump

For a local check without dataset downloads, run the [handoff tests](../tests/test_fraud.py) from the project root.

```sh
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/test_fraud.py tests/test_tools.py -q -W error --tb=short
```

1. **Support** checks the route first. C-101 travels 3 km farther than planned and retains the ₹100 recommendation. Only an implausible jump triggers the handoff. The prototype uses the existing speed threshold above 100 m/s between consecutive samples.
2. **Fraud** receives the case, trip, evidence version and reason through an internal typed request. A separate MCP session compares the jump flag with the count of implausible segments. Both come from one measurement within this analysis. They provide no independent corroboration. Each read checks current access and evidence version. Exact points stay inside the route service. See the [reuse checks](evidence/tasks/RHC-016B/README.md).
3. **Support** rechecks access and evidence before recording the request, finding and disposition in the restricted `gps_reviews` table. The analysis response contains `gps_review` with reliability, uncertainty and tool references. A jump leaves the cause unknown and the distance unreliable. The operator receives `needs_review` without a refund amount. No suspension or payment follows.

An inconclusive, unavailable, mismatched or stale check cannot authorise a recommendation. The prototype waits up to five seconds for Fraud. Revoked access blocks disclosure of the finding. See [RHC-016 evidence](evidence/tasks/RHC-016/README.md).

## Rank incident causes locally

After [importing v4 development data](DATA_GUIDE.md#import-v4-development-data), run this from the capstone directory with the same database setting.

```sh
PYTHONPATH=backend backend/.venv/bin/python -m app.services.incidents
```

The [incident service](../backend/app/services/incidents.py) prints one JSON summary per incident, including the UTC interval, zone counts, linked windows, ranked causes and evidence. Its internal result retains alert and ticket references for each zone. The terminal summary omits those lists, ticket text and party IDs. Each refresh records changed membership in the protected SQLite revision table. Replaying unchanged inputs adds no revision.

The prototype groups published alerts by city, zone, service and error family. Tickets join only an exact match in the same window. A 30-minute window includes its start and excludes its end. Pass a positive whole number of minutes up to 1,440 to `correlate(db, window_minutes=30)` to change it. Adjacent matching groups link within five minutes and keep separate totals. Only payment timeout and retry bursts with both alerts and tickets in each zone can combine across zones. Their alert intervals must overlap or be within five minutes. These are provisional Q-08 choices.

A matching symptom gives a candidate one point. A matching service adds one, matching ticket support adds one more, and a linked payment event in the same window adds one for payments. Repeated signals do not add points. Ties and unknown symptoms remain explicit. Results are hypotheses. Payment activity alone cannot establish a double charge. See [RHC-011 evidence](evidence/tasks/RHC-011/README.md) for the five development incidents.

## Check affected riders

After [ranking incidents](#rank-incident-causes-locally), use the payment incident's `incident_id` with `GET /incidents/{incident_id}/payments` over HTTPS. Sign in as a Support Agent. Configure a separate stable random secret of at least 32 bytes in `COPILOT_PAYMENT_TOKEN_KEY` in the backend environment before startup. Missing or short keys return 503. Drivers and Admins are denied until an authorised Admin assignment workflow exists.

The [reconciliation service](../backend/app/services/payments.py) checks published payments for all trips in the incident city and pickup zones, including riders who did not submit tickets. It groups by trip, obligation and currency. The first settlement establishes the original charge. A distinct additional settlement must fall within the incident window. Replayed transaction IDs, pending authorisations and failed attempts do not qualify. Later corrections reduce outstanding charges once. Conflicting amounts or unlinked credits on a possible duplicate raise the review count.

The response includes `affected` rows with a trip reference, rider alias, payment tokens, currency and `unresolved_cents` in hundredths of the currency unit. For INR, 38,000 paise means ₹380. `rider_count` counts each rider once across obligations. `needs_review` counts ambiguous groups. These findings do not authorise a refund. Independent approval, balance checks and overlap prevention still apply before execution.

See [RHC-012 verification](evidence/tasks/RHC-012/README.md) for the separate full-ledger and incident checks.

## Try the Support views

1. Sign in as OP-01 and analyse C-101 in the Workbench. The coarse trip map shows two zone labels in order. It uses a fixed schematic without a geographic scale. A case with a verified GPS jump shows a review message and withholds the refund amount. Unavailable or stale evidence can withhold the zone schematic.
2. Keep C-101 selected and use the Case question field. Try “Why was the fare higher?”, “How much can be refunded?”, or “Which fare policy applies?”. The answer uses the same verified fare, payment and policy evidence as the case analysis. If evidence is missing or unreliable, chat reports that it cannot answer and shows the review reason. Ask for a rider's home address to see the restriction. The server logs the denial category and omits the submitted question.
3. Open Incidents. The board displays up to 50 recent published incidents for the chosen city. Windows use Bengaluru or New York time. The ranking shows evidence points and marks ties or unknown causes. Demo setup alone can leave this board empty. Load the [v4 development data](DATA_GUIDE.md#import-v4-development-data) and refresh the board to see published examples.
4. On a payment incident, select Check affected riders to view pseudonyms and unresolved amounts. Configure the [backend payment token key](#check-affected-riders) to enable the details.

See [RHC-023 verification](evidence/tasks/RHC-023/README.md) for the isolated browser evidence.

## Try the Admin Safety view

1. Submit the simulated Safety concern through Rider report. Sign in as **ADM-01** to open **Safety queue**.
2. Open **C-202**. The queue displays the severity, receipt time, routing deadline, current human acknowledgement and checklist. Timestamps are labelled UTC.
3. Use the severity filters or refresh the queue. Viewing and refreshing the report leave the acknowledgement unchanged. The view supports only the protected read. It has no buttons for acknowledgement, licence reveal, approval or suspension. An assigned reviewer can separately verify Safety Agent guidance with the read-only MCP tools.

Other roles do not see the link unless they meet the backend’s Admin and Safety team requirements. [Safety design reference](UI_DESIGN_REFERENCE.md#safety-queue--safety-team-grant)

## Try driver licence review

Week 4's [Python RAG exercise](../../Week%204/Day17-18%20-%20Embeddings%20and%20RAG%20Foundation/inclass/Simple_RAG_PDF_OpenAI.ipynb) uses `pypdf` for PDF text layers and leaves scanned images outside the exercise. The [Day 34 deck](../../Week%207/Day34%20-%20LLM%20Deployment%20and%20Lifecycle/Day34_Deck_GenAI_14_LLM_Deployment_and_Lifecycle.pdf) covers OCR as a way to convert images to text. This prototype uses the [PyObjC Vision bridge](https://pypi.org/project/pyobjc-framework-Vision/) to run Apple Vision locally. OCR is optional and macOS-specific. On an unsupported or unconfigured host, the review reports unavailable OCR and refers the case to a human.

From the capstone root, run these commands after the regular demo seed:

```sh
uv sync --project backend --locked --extra ocr
PYTHONPATH=backend backend/.venv/bin/python -m app.seed_compliance
```

Choose a separate password for **ADM-02** when prompted. The second command adds that Compliance account and four synthetic reviews. It preserves existing accounts, including ADM-01's Safety team role. Generated licence originals live in the restricted SQLite table. The setup can run again without replacing existing reviews.

Sign in as **ADM-02** in the browser, then open `/api/compliance` on the same RideDesk origin to list assigned reviews. Open `/api/compliance/LC-55120` for the changed identifier, or `LC-55121`, `LC-55122` and `LC-55123` under the same path for matching, expired and unreadable cases. Each response lists protected document references. Append `/documents/DOC-C01-current/preview` to the LC-55120 URL to inspect its masked current document. The dedicated React review screen is planned in RHC-024.

The stored fixture digest selects the approved mask. Reviewers receive a masked preview, and only the restricted text crop enters OCR. The OCR adapter keeps raw text inside the local processing boundary. MCP returns an opaque identifier token and readable dates to the assigned Compliance Agent. The review response shows expiry, mismatch and uncertainty without an identifier or licence token. Expiry is inclusive in the demo issuing timezone, Asia/Kolkata. A result can recommend human review. It never certifies a licence, reveals the original or requests suspension.

## Local privacy boundaries

The [privacy helpers](../backend/app/security/privacy.py) operate after access checks. A protected trip contains only the existing rider alias, a driver token and approved zone IDs. Unknown areas stop export. Keep saved places, exact points and identity mappings restricted. Token generation requires a stable secret key of at least 32 random bytes supplied by a trusted caller. Separate driver, contact, licence, registration and payment tokens prevent cross-field matches. Tests use temporary keys. The initial fare fixture and safety queue work without the payment token key.

The Support fixture quotes a reviewed fare clause. The local text helper reduces other untrusted text to a single known topic or withholds it. Topic tags confer no permissions. Metadata is rebuilt from approved fields. Telemetry receives a fixed event code. These helpers do not replace direct safety triage.

[Image protection](../backend/app/security/images.py) uses a trusted mapping from approved file digests to reviewed synthetic layouts. It strips metadata, obscures the fixed face and plate regions on the vehicle fixture and covers the licence identifier rows on generated documents. Unknown layouts or changed images cannot be exported. Keep originals local for restricted processing and OCR. General image detection and downstream service integration remain open.

See [privacy evidence](evidence/tasks/RHC-009/README.md) for the local checks and limits.

## Test offline

After setup, run the in-process tests from the capstone directory. No server needs to be running.

```sh
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error
```

FastAPI defines the endpoint and Uvicorn serves it. HTTPX exercises the application directly under pytest without opening a socket. Supply future credentials through environment variables. Keep local data and secrets out of source control.

See the [delivery plan](PLANS.md), [tasks](TASKS.md) and [first smoke-test record](evidence/tasks/RHC-001/README.md).

## CI smoke check

The [Capstone smoke workflow](../../.github/workflows/capstone-smoke.yml) runs on pushes and pull requests touching this project or its workflow. It also supports manual dispatch. The workflow also builds the UI and runs the [frontend checks](#frontend-checks). After locked setup, run the backend check locally from the project root with the project environment.

```sh
backend/.venv/bin/python ci/smoke.py
```

The command runs pytest discovery under `tests/`, prints a build version, input digest and result, and returns a nonzero exit on failure. Keep tests offline by default. For local diagnostics use the direct pytest command above and keep sensitive output out of evidence.

To demonstrate a failure and correction without changing the working application, run the following local verification.

```sh
backend/.venv/bin/python ci/verify_smoke.py
```

The verifier expects a failed run followed by a passing run in a temporary copy. The CI job itself runs the smoke check directly. See the [evidence index](evidence/index.md) for local results and hosted-run limitations.
