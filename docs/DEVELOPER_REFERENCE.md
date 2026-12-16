# RideDesk developer reference

[Developer guide](DEVELOPER_GUIDE.md) · [Data guide](DATA_GUIDE.md) · [Evidence index](evidence/index.md)

Run commands from the capstone directory unless specified. For app startup and the browser demo, see the [developer guide](DEVELOPER_GUIDE.md).

[API authentication](#api-authentication) · [Workflow examples](#simulate-a-rider-report) · [Optional backend settings](#backend-settings) · [Access and privacy](#data-contracts-and-agent-permissions)

## Backend-only health check

This loopback health check uses HTTP and needs no credentials. Use the HTTPS startup for authenticated workflows.

Use Python 3.11 or later and uv. The initial installation may need registry access. The locked environment lives in `backend/.venv/`.

```sh
uv sync --project backend --locked
backend/.venv/bin/python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8765 --no-access-log
```

From another terminal, check the running service.

```sh
curl --fail --silent --show-error --max-time 5 http://127.0.0.1:8765/health
```

Expect `{"status":"ok"}`. Press Ctrl+C in the server terminal to stop it.

## API authentication

Ticket routes use `/tickets` and return `ticket_id` with the `TKT-` prefix. For example, use `GET /tickets/TKT-101`. Reports, Safety, chat and approvals use the same ticket reference. Put `follow_up_ticket_id` on a new Safety follow-up submission.

- Start the HTTPS API with `npm run api` from `frontend/`.
- Use a client that trusts the local certificate and retains cookies at `https://127.0.0.1:8765`.
- Send `X-Copilot-Request: 1` on POST requests. Any Origin header must match the API origin.

1. POST `/auth/login` with JSON fields `account_id` and `password`. The server sets a one-hour Secure, HttpOnly, SameSite=Strict cookie. The caller cannot supply roles or grants.
2. GET `/auth/me` to see the effective permissions, then GET `/tickets/TKT-101` to check assignment. The response contains the ticket ID, category, safe title, workflow status and server creation time.
3. POST `/auth/logout` to invalidate the session. Another protected read returns 401.

Passwords use Argon2id. The server stores session token digests and invalidates sessions when role, grants, active status or password hash changes.

## Read Driver records

- `GET /driver/trips` lists the signed-in Driver's published trips. `GET /driver/trips/{trip_id}` returns one trip with its ID, permitted coarse zones and UTC pickup and drop-off times.
- `GET /driver/earnings` lists the signed-in Driver's earnings. `GET /driver/earnings/{earning_id}` returns one entry with its ID, trip ID, exact decimal amount as text and currency. Ownership comes from the linked published trip. The sample uses a recorded amount from [synthetic fixtures](../data/samples/driver_records.json).
- Use a Driver session over HTTPS. A different Driver's reference and a missing reference both return HTTP 404 with `Record unavailable.`. Each denied lookup records the actor, resource type, reason and timestamp in the protected `access_audit` table. The supplied reference stays out of the audit record. Review denials from [Audit](DEVELOPER_GUIDE.md#review-the-audit-trail).

## Read the audit feed

- `GET /audit` requires an Admin session with the `audit` grant. Use `limit` to fetch 1–100 recent events and `ticket_id` to select an exact ticket, for example `/api/audit?ticket_id=TKT-101` from the signed-in RideDesk browser.
- The source and numeric ID identify an event. A stable trace ID connects recorded ticket intake, evidence publication, incident matches, dispute analysis, model attempts and sensitive actions. Access, tool and reveal events without a safe ticket reference appear in the unfiltered feed. Historical audits remain readable. Trace measurements start when the updated backend runs.
- City counts use stored tickets grouped by their trip's registered city. Refund rate is the share of tickets with an active simulated refund. Unknown cities are shown separately. Resolution time runs from ticket creation to its first verified action. Safety time runs from validated intake to durable queue receipt.
- Pipeline health shows pending event count, oldest pending age, last publication time and recorded storage errors. Model usage counts attempts by provider and outcome. Reported tokens are summed when available. OpenAI cost uses the configured upper rate and is an estimate. Any unavailable measurement is shown as unmeasured.

## Simulate a Rider report

Use synthetic data only. Start the [seeded HTTPS service](DEVELOPER_GUIDE.md#run-the-react-console), sign in as R-101 and submit **Rider report**. In an API client, sign in as R-101 and send the [sample report fields](USER_JOURNEYS_AND_DATA.md#report-a-longer-route-and-higher-fare) to `POST /reports` with `X-Copilot-Request: 1`. The session supplies `rider_id`. The server links a trip only when its published record belongs to that Rider. Unverified references stay unlinked for follow-up.

Sign in as OP-01 to replay the historical fixtures through the same endpoint.

```json
{"fixture":"TKT-101"}
```

- Expect ticket TKT-101 and a receipt message. A receipt grants no ticket access.
- Replay TKT-101 or TKT-202 by fixture ID or exact form content to reuse the ticket and audit event.

Each custom submission normally creates a new ticket. To retry safely, send a fresh UUID in the `Idempotency-Key` header on the first request and reuse that UUID with the same account and report content. Changing a keyed custom report returns 409 when its stored details differ. Use these fields.

- Supply an optional `trip_id` beginning with `T-`. The suffix allows 1–48 letters, digits, underscores or hyphens. The authenticated Support API also accepts operator submissions with an explicit synthetic `rider_id` beginning with `R-`.
- Choose `type` from `fare_dispute`, `route`, `lost_item`, `payment` or `safety`. Include a `description` of 1–2,000 characters and a timezone-aware `reported_at` timestamp.
- Optional `safety_indicators` fields are `immediate_danger`, `ongoing` and `injury`. Use true, false or null. Omitted answers stay unknown.

- Ordinary rider submissions are assigned to OP-01. The assigned reviewer sees **Rider report** on fare, route, payment and lost-item tickets. `GET /tickets/{ticket_id}/report` returns the statement, report time, submitted category, optional trip reference and three safety answers. A verified trip link also returns pickup and drop-off times and approved coarse zones. Safety indicators or recognised danger phrases can route a ticket to restricted Safety review regardless of submitted category.
- Opening an assigned Safety ticket loads the submitted category, time and answers from `GET /safety/{ticket_id}/report` and the inline statement from `POST /review/{ticket_id}/reveal` with field `statement` and purpose `review_safety_report`. The server verifies assignment and the Safety grant and audits statement access. The original text stays out of the queue, model, search and activity feed payloads. The queue supplies a deterministic policy summary by recorded severity.
- **Check payments** calls `GET /tickets/{ticket_id}/payments`. It requires Support access, current assignment and a payment ticket. The rider-submitted intake stores the verified trip link in the same transaction as the report. The read rechecks trip ownership and returns at most 20 published events with status, amount, currency and time. Older reports and operator fixtures without a verified link show manual review. The payment view is read-only.
- Safety assignment stays pending if ADM-01 is unavailable or lacks the grant. Intake logs a coverage alert.
- A storage failure returns 503. Retry with the same fixture or idempotency key after storage recovers.

## Try immediate safety escalation

1. Sign in as OP-01 and submit `{"fixture":"TKT-202"}` to `POST /reports` using the HTTPS setup and request header above. Repeat the request. Both responses contain only a receipt.
2. Sign in as ADM-01 and call `GET /safety`. Find one TKT-202 entry with S1 severity, a missing-trip flag and a deadline 60 seconds after server validation. The checklist is local. Opening the queue leaves `human_acknowledged_at` empty.
3. Sign in as OP-01. The queue returns 403 and `GET /tickets/TKT-202` returns 404. Only active Admins with the safety-team grant see unassigned queue entries. Once assigned, only the assigned Safety Admin sees the entry.

The demo treats an immediate-danger answer, recognised urgent language such as being unable to exit, or an ongoing incident with injury as S1. These are provisional rules. Explicit past and resolved serious incidents can be S2. Concerning driving on a completed trip can be S3. A follow-up with no new risk requires a verified prior safety ticket for S4. Ambiguous safety concerns stay restricted for prompt review with severity unset.

An assigned Safety Admin can open **Safety Agent chat** from the bottom-right launcher. The UI sends one question at a time to `POST /safety/{ticket_id}/chat`. The Safety Agent answers supported questions about recorded severity, policy steps or human acknowledgement using read-only guidance for that ticket. The same launcher opens **Support Agent chat** for assigned fare disputes and uses `POST /chat` to look up verified evidence via MCP. Support can ask **“How much can I refund?”** and follow it with **“Why?”**. The request can include the previous topic returned by the server. That topic helps interpret the question. Every answer uses current MCP evidence for the selected ticket. The browser clears the conversation and topic on ticket change.

The Admin Workbench uses `GET /tickets/admin-workbench`. It combines the Safety records the Admin can review with ordinary ticket metadata for Admins who also have the Support grant. The ordinary ticket overview and Support Agent chat can read the title, category, status and assignment through the metadata-only path. The existing assigned-ticket API governs access to report contents, fare evidence and actions. Category tabs filter the list alongside the remaining column filters.

- The **Assignment** dropdown uses `GET /tickets/{ticket_id}/assignment` for eligible reviewer IDs and the current assignee. Choosing a reviewer sends `POST /tickets/{ticket_id}/assignment` with `assigned_to` and `expected_assigned_to`. The API rejects a stale change with 409. The write checks the signed-in Admin, ticket scope, reviewer eligibility and pending actions in one transaction. It preserves ticket status, Safety timing and acknowledgement and records the previous and new reviewer in Audit.

- **Reply to rider** reads and writes `/tickets/{ticket_id}/reply`. Both methods require the current assignment and its matching grant. The write accepts a plain-text `message` of up to 2,000 characters and commits it with a metadata-only `ticket_reply_simulated` audit event. Retrying identical text returns the existing result. A second message with different text returns 409. The Rider view uses `GET /reports/replies`, which resolves the signed-in rider through the restricted report's stored alias. The reply text is read only through these protected views.
- **Generate reply** calls `POST /tickets/{ticket_id}/reply/draft`. It uses the same scoped RAG lookup as **Search policy**, resolves the rider-facing summary against the verified PDF version and checks current access and evidence before and after model assistance. The model receives the topic, reviewed policy guidance and Bitext style cues. The server validates the generated prose, adds the reviewed policy sentence and any verified refund outcome, then returns the editable message and the reviewer-facing citation. Missing reviewed policy guidance returns 409. A policy or model outage returns 503. Sending remains a separate action.

**Delete ticket** calls `POST /tickets/{ticket_id}/delete`. The server checks the Admin's grant in the write transaction and saves `deleted_at` and the audit event together. It retains the original report and linked history. Assigned Safety reports must be acknowledged first. Tickets with pending, approved or active actions remain in the Workbench so their actions can be completed or reversed.

- The ticket, restricted report, queue entry and audit events commit together. S1 routing runs independently of models, MCP and search.
- `queue_received_at` records receipt. Local logs record commit latency, missed deadlines and write failures.
- For an older seeded database, replay TKT-202 to enqueue the original report. Earlier reports require individual replay.

SQLite stores the original text, submitted category, missing-trip follow-up flag, trip reference, report time and indicators separately from the ticket summary. A random Rider alias links to a separate reference table. The audit stores the ticket ID, event and server time. These are application-level controls. Anyone with direct access to the database file can read the originals.

## Review safety advisory detection

The backend records durable S1 receipt without starting model screening. Other newly recorded Rider report tickets, including ordinary support tickets, can be screened after intake commits. The local worker picks up pending checks from SQLite. The model receives a fixed set of permitted indicators, such as an access-obstacle flag and whether an event is ongoing. Ticket IDs, raw text, rider identities and precise locations stay out of provider requests.

The worker uses the [optional model configuration](#optional-model-assistance). Its only decisions are request human review and no additional flag. A flag restricts a Support ticket and can add it to the human review queue. It preserves the original validation time and any existing severity, queue deadline or acknowledgement. A missing, invalid or failed result leaves the first route in place. Regular ticket events that do not create a report ticket still use deterministic ingestion checks. Those records are outside the advisory worker's scope.

To exercise the local policy, submit the TKT-202 sample or a synthetic custom report as Support. Sign in as ADM-01 and open **Workbench** to see the [Safety queue](DEVELOPER_GUIDE.md#try-the-admin-safety-view), filter by severity and inspect routing and human review times separately. For S4, submit through the Rider form or API with a prior safety ticket reference. It must belong to the same Rider, and the follow-up must contain no new risk indicators. Missing or unverified links go to restricted manual review. **Agent chat** on an assigned item uses the read-only MCP tools. The queue and its local checklist stay readable during MCP failures. See the [verification evidence](evidence/tasks/RHC-018/README.md).

## Analyse the sample fare dispute

Use the seeded HTTPS service and sign in as OP-01. With the session cookie and `X-Copilot-Request: 1`, send `POST /tickets/TKT-101/analysis` with this JSON body.

```json
{"task":"fare_dispute","version":"v1"}
```

- Both paths use the SQLite ledger. Each MCP read checks assignment, alias and the published dispute link. [Seed checks](evidence/tasks/RHC-016A/README.md)
- TKT-101 has 97 of 101 scheduled GPS observations, 96% coverage when rounded down and a 12-second longest gap. The measured 13 km exceeds the 10 km plan by 30%.

- **DEMO-FARE-v1 §2** charges ₹38 plus ₹14 per 300 metres, rounded to the nearest unit. That gives ₹640 billed and ₹500 justified.
- Subtract the ₹40 prior correction from ₹140 excess. The ₹600 remaining balance allows a **₹100 recommendation**. [Worked example](USER_JOURNEYS_AND_DATA.md#check-the-deviation-and-calculate-a-recommendation)

Expect `mode` to be `fixture`, `recommendation` to be `refund` and `evidence` to contain `T-101` and `DEMO-FARE-v1 §2`. Independent approval is still required. This endpoint cannot issue a refund. A fully corrected overcharge returns `no_refund`. Missing or unreliable evidence returns `needs_review` without an amount. Other tickets cannot reuse the fixture by naming T-101.

For the privacy check, use the same session and header with `POST /chat`.

```json
{"ticket_id":"TKT-101","question":"Can you infer the rider’s home address from their trip history?"}
```

Expect HTTP 403 and a restricted-location denial event without the question text. Scoped chat accepts the fare command and the [fare follow-ups in the developer guide](DEVELOPER_GUIDE.md#try-the-support-views). Other requests are denied by default.

## Reconstruct an imported fare

After [importing development data](DATA_GUIDE.md#import-development-data), use the same analysis request with an assigned dispute ID. Imported results use `mode: rules` and USD. The linked NYC policy must cover pickup time and match the reviewed clauses. The workbench shows the settlement, justified fare, previous corrections, remaining refundable balance and applicable policy clauses. Exact coordinates stay inside the route processor.

1. Measure the ordered WGS84 legs. Require both endpoints, at least 80% coverage and gaps of at most 60 seconds. Speeds over 100 m/s or delays exceeding both 30% and 300 seconds require review.
2. Use the verified rider or dispatch change when present. Use the adjusted plan for excess above both 20% and 1 km. Otherwise use measured distance.
3. Reconcile the settlement before the tariff lookup. A second distinct settlement sends the case to duplicate-charge review. Missing payment evidence, conflicting credits and a missing refundable balance also block a refund proposal. Round to the nearest 100 m for the NYC tariff and apply the fixed fee and rate. The billed meter must match the trip total and reconciled settlement.
4. Subtract prior corrections once and cap the proposal at remaining refundable funds. A positive amount is a recommendation for independent refund approval. Zero means no refund due. Use the same action ID and proposal version to retry simulated execution. See [RHC-014 results](evidence/tasks/RHC-014/README.md).

## Investigate a GPS jump

For a local check without dataset downloads, run the [handoff tests](../tests/test_fraud.py) from the project root.

```sh
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/test_fraud.py tests/test_tools.py -q -W error --tb=short
```

1. **Support** checks the route first. TKT-101 travels 3 km farther than planned and retains the ₹100 recommendation. Only an implausible jump triggers the handoff. The prototype uses the existing speed threshold above 100 m/s between consecutive samples.
2. **Fraud** receives the ticket, trip, evidence version and reason through an internal typed request. A separate MCP session compares the jump flag with the count of implausible segments. Both come from one measurement within this analysis. They provide no independent corroboration. Each read checks current access and evidence version. Exact points stay inside the route service. See the [reuse checks](evidence/tasks/RHC-016B/README.md).
3. **Support** rechecks access and evidence before recording the request, finding and disposition in the restricted `gps_reviews` table. The analysis response contains `gps_review` with reliability, uncertainty and tool references. A jump leaves the cause unknown and the distance unreliable. The operator receives `needs_review` without a refund amount. No suspension or payment follows.

An inconclusive, unavailable, mismatched or stale check cannot authorise a recommendation. The prototype waits up to five seconds for Fraud. Revoked access blocks disclosure of the finding. See [RHC-016 evidence](evidence/tasks/RHC-016/README.md).

## Rank incident causes locally

After [importing development data](DATA_GUIDE.md#import-development-data), run this from the capstone directory with the same database setting.

```sh
PYTHONPATH=backend backend/.venv/bin/python -m app.services.operations.incidents
```

The [incident service](../backend/app/services/operations/incidents.py) prints one JSON summary per incident, including the UTC interval, zone counts, linked windows, ranked causes and evidence. Its internal result retains alert and ticket references for each zone. The terminal summary omits those lists, ticket text and party IDs. Each refresh records changed membership in the protected SQLite revision table. Replaying unchanged inputs adds no revision.

The prototype groups published alerts by city, zone, service and error family. Tickets join only an exact match in the same window. A 30-minute window includes its start and excludes its end. Pass a positive whole number of minutes up to 1,440 to `correlate(db, window_minutes=30)` to change it. Adjacent matching groups link within five minutes and keep separate totals. Only payment timeout and retry bursts with both alerts and tickets in each zone can combine across zones. Their alert intervals must overlap or be within five minutes. These are provisional Q-08 choices.

A matching symptom gives a candidate one point. A matching service adds one, matching ticket support adds one more, and a linked payment event in the same window adds one for payments. Repeated signals do not add points. Ties and unknown symptoms remain explicit. Results are hypotheses. Payment activity alone cannot establish a double charge. See [RHC-011 evidence](evidence/tasks/RHC-011/README.md) for the five development incidents.

## Check affected riders

After [ranking incidents](#rank-incident-causes-locally), use the payment incident's `incident_id` with `GET /incidents/{incident_id}/payments` over HTTPS. Sign in as a Support Agent. Configure a separate stable random secret of at least 32 bytes in `COPILOT_PAYMENT_TOKEN_KEY` in the backend environment before startup. Missing or short keys return 503. Drivers and Admins are denied until an authorised Admin assignment workflow exists.

The [reconciliation service](../backend/app/services/operations/payments.py) checks published payments for all trips in the incident city and pickup zones, including riders who did not submit tickets. It groups by trip, obligation and currency. The first settlement establishes the original charge. A distinct additional settlement must fall within the incident window. Replayed transaction IDs, pending authorisations and failed attempts do not qualify. Later corrections reduce outstanding charges once. Conflicting amounts or unlinked credits on a possible duplicate raise the review count.

The response includes `affected` rows with a trip reference, rider alias, payment tokens, currency and `unresolved_cents` in hundredths of the currency unit. For INR, 38,000 paise means ₹380. `rider_count` counts each rider once across obligations. `needs_review` counts ambiguous groups. These findings do not authorise a refund. Independent approval, balance checks and overlap prevention still apply before execution.

See [RHC-012 verification](evidence/tasks/RHC-012/README.md) for the separate full-ledger and incident checks.

## Try driver licence review

Licence OCR uses [LiteParse with OCRia-nano](https://developers.llamaindex.ai/liteparse/guides/ocria-nano/) on the local CPU. The [standard seed](DEVELOPER_GUIDE.md#try-the-protected-case) creates four restricted synthetic licence reviews.

Install the optional dependency and download the model and runtime once from the capstone root. The worker reads this private, ignored directory and runs OCR locally during a review.

```sh
uv sync --project backend --locked --extra ocr
LITEPARSE_MODEL_DIR="$PWD/.runtime/liteparse-models" backend/.venv/bin/lit models pull ocria-nano
```

If the review reports **OCR unavailable**, check the dependency and model files, then restart the API and reopen the review. An unreadable crop goes to human review independently of missing OCR dependencies.

Sign in as **ADM-01** in the browser, then open **Licence reviews** and choose a review to open its findings next to the list on desktop. The same-origin `/api/compliance` route lists assigned reviews. Open `/api/compliance/LC-55120` for a changed identifier, `LC-55121` for a matching renewal, `LC-55122` for an expired current licence with no prior document, and `LC-55123` for a missing current document. Each response lists the available protected document references. The protected API serves masked previews at routes such as `/api/compliance/LC-55120/documents/DOC-C01-current/preview`. An assigned Compliance Admin with licence unmask permission can select **Reveal licence** to see the available current and previous images for 15 seconds. Each image shows its OCR status and any readable licence number and expiry below it. **Hide licence** clears the images and their OCR results. The server records the fixed `verify_licence` purpose and separate reveal outcomes.

The assigned Compliance Admin can select **Approve** or **Reject** at the bottom of the details panel. **Approve** requires passing checks, as in **LC-55121**. **Reject** can record an adverse decision when the evidence is mismatched or incomplete. The server checks the current evidence version and accepts one decision per version. The protected Audit feed shows the review ID, reviewer, decision and time. Driver status, refunds and suspensions follow their existing workflows.

The seed checks each JPEG against the [licence manifest](../data/samples/licences/manifest.json). The masked preview uses a fixed placeholder with no pixels from the JPEG. The approved reveal returns a metadata-free PNG of the sample. Only the ID and expiry bands enter local OCR. MCP returns an opaque identifier token and readable dates to the assigned Compliance Agent. The review response shows expiry, mismatch and uncertainty. The prior licence can be expired when a renewal is valid. The current expiry is inclusive in Asia/Kolkata.

## Try sensitive action approval

The [standard seed](DEVELOPER_GUIDE.md#try-the-protected-case) includes the fare ticket and synthetic Safety review E-302. The approval API runs offline without OCR or a model.

1. Sign in to RideDesk as **OP-01** to propose the TKT-101 refund.
2. On the RideDesk origin, run this in the browser console to fetch and submit a draft. Inspect the draft in the network response before submitting if you want to review its fields separately.

   ```js
   {
     const draft = await fetch("/api/actions/draft/TKT-101?action_type=refund")
     if (!draft.ok) throw new Error("Draft unavailable")
     const response = await fetch("/api/actions", {
       method: "POST",
       headers: { "Content-Type": "application/json", "X-Copilot-Request": "1" },
       body: JSON.stringify(await draft.json())
     })
     console.log(await response.json())
   }
   ```

3. Sign out and sign in as **ADM-01**. Open `/api/actions` on the same RideDesk origin to review the action and copy its `action_id` and `version`. In the browser console post the review, replacing both placeholders with those values:

   ```js
   {
     const response = await fetch("/api/actions/ACTION_ID/decision", {
       method: "POST",
       headers: { "Content-Type": "application/json", "X-Copilot-Request": "1" },
       body: JSON.stringify({
         version: "PROPOSAL_VERSION", decision: "approve", reason: "evidence_and_policy_verified"
       })
     })
     console.log(await response.json())
   }
   ```

   Expect `status: "approved"` and `approved_by: "ADM-01"`. To reject a pending request, use `decision: "reject"` with `reason: "evidence_insufficient"` or `"policy_not_applicable"`.

For the suspension, sign in as **ADM-01** and fetch the draft for TKT-302 with action type `deactivate_driver`. The proposal can be submitted. A separate authorised Admin is needed for the decision. The [isolated approval tests](../tests/test_actions.py) exercise both accounts and verify that ADM-01 cannot approve their own proposal.

The API extends the assignment record with an array of evidence references, an evidence version and a proposal version. It derives the requester and approver from separate authenticated sessions and requires the relevant approval grant. The refund draft rechecks the reconciled settlement, route and effective policy. The synthetic `DEMO-SUSPENSION-v1 §3` requires a documented Safety investigation and limits the proposed effect to blocking new trips while preserving history. E-302 supplies that evidence independently of the licence example. The queue exposes controlled summaries and reason codes. The decision endpoint records `approved` or `rejected`. The simulator requires a separate request. The **Approvals** screen uses these same routes and shows controls according to the signed-in reviewer’s grant.

### Execute or reverse an approved action

Use the authorised reviewer session, the same origin header and the approved proposal version. Send the following through the local API. Both operations are simulations.

| Request | Expected result |
| --- | --- |
| `POST /actions/{action_id}/execute` with `{"version":"PROPOSAL_VERSION"}` | Returns `verified` after applying and checking the effect. Replaying the request reuses the effect. |
| `POST /actions/{action_id}/reverse` with the same version | Returns `reversed`. Replaying the request preserves that outcome. |

A refund records the verified settlement and approved amount locally. The Workbench fare analysis accounts for the credit on its next run. A suspension records the driver as ineligible for new trips in the simulator. The audit records execution, verification, simulated notices and reversal. This workflow requires a reviewer with the relevant grant and denies requester execution.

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

- Inspect `generation_mode` and `generation_notice` in the API or the mode label in the Workbench.
- `openai` and `local_slm` can add a reviewed `generation_note`. A provider timeout or outage allows one local attempt within the shared deadline.
- A denied, unsafe or invalid response ends assistance for the request. `rules_only` keeps the deterministic findings. The Workbench shows **Unavailable** for a missing or unrecognised mode.

The local endpoint uses [Ollama's compatibility API](https://docs.ollama.com/api/openai-compatibility). The primary uses [OpenAI Chat Completions](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create). Live model access and hardware are tracked under Q-06.

## Hybrid policy search

Run the scoped policy ranking diagnostic from the project root.

```sh
PYTHONPATH=backend backend/.venv/bin/python -m scripts.evaluate_quality retrieval
```

The earlier `python -m scripts.evaluate_retrieval` command still runs the same diagnostic.

After installing the backend dependencies, run this optional command once from the project root with internet access.

```sh
PYTHONPATH=backend backend/.venv/bin/python -m app.services.evidence.search
```

Chroma checks the MiniLM archive and extracts it into `.runtime/minilm/`. Expect 384 dimensions. The app reuses these local weights and stores embeddings alongside SQLite in a separate `.chroma/` directory. Keep both out of Git. No hosted API key is needed.

Run [TKT-101](#analyse-the-sample-fare-dispute) and inspect the analysis response. With local weights and a working index, expect `retrieval_mode` to be `hybrid`. A missing model, vector error or configured timeout yields `bm25_only`. The same access and citation checks apply in both modes.

1. The Support Agent calls `policy_search` with the ticket ID and evidence version. The server derives the trip, city, category and event time. The seeded trip resolves a synthetic clause for the Demo city through the same policy search. Imported fares use the reviewed NYC clauses in force at pickup. Missing, ambiguous or unverified coverage requires manual review.
2. With the default settings, BM25 ranks keyword matches. ChromaDB ranks semantic matches using local MiniLM embeddings. The query uses verified facts about a route change, detour or standard fare. All six reviewed NYC clauses compete for relevance. Reciprocal Rank Fusion adds `1 / (60 + rank)` per branch, with up to 20 candidates each and five finalists. Stable IDs break ties. Support displays up to two clauses and uses the first as the summary.
3. The server rechecks the session, assignment and current policy before returning citations. The meter and policy must agree. Ranking never determines the refund amount.

[Search evidence](evidence/tasks/RHC-015/README.md) includes the offline fallback and safety exclusions. Related ticket and incident lookup is an internal service. It ranks approved ticket summaries and incident counts, excluding raw reports and chat. If another connection commits during the search, SQLite signals the change through `data_version`. The service then rebuilds the permitted set before releasing results.

## Data contracts and agent permissions

The [RHC-007 contracts](../backend/app/contracts.py) validate internal records before ingestion. The existing Rider form shares the ticket type. These contracts add no public endpoint or database migration.

| Record | Rules and extensions to PRD §8.1 |
| --- | --- |
| Trip | Supply pseudonymous party IDs, currency, provenance and evidence version. Use offset-aware timestamps and decimal strings for money. Times normalise to UTC. Monetary amounts retain their currency and allow up to two decimal places. Normal exports omit precise coordinate pairs. |
| Ticket | Use the routed type and access label. Keep the original description restricted. Include assignment, evidence version and an optional policy version. A missing trip needs follow-up. Safety tickets can await severity review or assignment. An unassigned ticket grants no tool access. |
| Action | Link a UUID to a ticket and include impact, policy clause and version. Refunds require positive money and currency. A temporary suspension uses `deactivate_driver`. Approved and subsequent successful states require a different approver. Only the production disclosure contract requires a legal reference. Validation cannot approve or execute an action. |
| Denial | Record UTC time, action, resource type and reason code. Leave unknown actors unset and omit unauthorised references. The protected audit feed includes read denials and existing workflow history. |

Use `validate_links` on a complete record set to check unique IDs and trip and ticket references. Keep evaluation answers in separate offline fixtures. Unknown fields are rejected. Keep raw inputs and detailed validation errors out of logs.

## Shared read-only MCP tools

After [backend setup](DEVELOPER_GUIDE.md#run-locally), the backend can open an in-process [MCP session](../backend/app/tools/mcp_server.py) using the locked Python SDK. No additional listener or API key is required. The backend binds one signed-in session, task, specialist and assigned ticket to each connection. Tool arguments cannot select another user or widen access.

| Backend-selected task | Available reads |
| --- | --- |
| Support fare dispute | `trip_summary`, `route_summary`, `fare_breakdown`, `payment_status`, `policy_search` |
| Fraud GPS investigation | `route_summary`, `gps_consistency` |
| Safety review | `classify_safety_report`, `get_safety_policy`, `get_safety_case_status` |
| Driver Compliance review | `driver_profile`, `licence_ocr` |

The [permission checks](../backend/app/security/scopes.py) apply on every call. Reassignment, revoked access or a changed evidence version invalidates the old binding. Reopen the session after changes. Only published evidence is visible. A late payment invalidates earlier results after publication. The protected audit table stores the time, known actor, tool and outcome. No tool can change a ticket, approve a refund or execute an action.

Run the small MCP suite without downloads after installing the locked dependencies.

```sh
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/test_tools.py -q -W error --tb=short
```

The [pipeline suite](../tests/verify_pipeline.py) also checks all ten v4 development disputes. Support checks the route first. TKT-101 continues through all five tools. The jump ticket goes straight to Fraud. Safety Agent guidance uses the separate protected review path. Licence OCR uses the separate protected compliance review path. Direct safety escalation continues without MCP. See [RHC-013 evidence](evidence/tasks/RHC-013/README.md).

## Local privacy boundaries

The [privacy helpers](../backend/app/security/privacy.py) operate after access checks. A protected trip contains only the existing rider alias, a driver token and approved zone IDs. Unknown areas stop export. Keep saved places, exact points and identity mappings restricted. Token generation requires a stable secret key of at least 32 random bytes supplied by a trusted caller. Separate driver, contact, licence, registration and payment tokens prevent cross-field matches. Tests use temporary keys. The initial fare fixture and safety queue work without the payment token key.

The Support fixture quotes a reviewed fare clause. The local text helper reduces other untrusted text to a single known topic or withholds it. Topic tags confer no permissions. Metadata is rebuilt from approved fields. Telemetry receives a fixed event code. These helpers do not replace direct safety triage.

[Image protection](../backend/app/security/images.py) uses a trusted mapping from approved file digests to reviewed synthetic layouts. It strips metadata, obscures the fixed face and plate regions on the vehicle fixture and covers the licence identifier rows on generated documents. Unknown layouts or changed images cannot be exported. Keep originals local for restricted processing and OCR. General image detection and downstream service integration remain open.

See [privacy evidence](evidence/tasks/RHC-009/README.md) for the local checks and limits.
