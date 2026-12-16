# RideDesk developer guide

[README](../README.md) · [Data guide](DATA_GUIDE.md) · [Developer reference](DEVELOPER_REFERENCE.md) · [Test evidence](evidence/index.md)

## Run locally

Follow the [README quick start](../README.md#quick-start) for dependencies and first setup. For normal restarts, run `npm run api` and `npm run dev` in separate terminals from `frontend/`. See the [backend health check](DEVELOPER_REFERENCE.md#backend-only-health-check) to test the API on its own.

## Run the React console

Open [RideDesk](https://127.0.0.1:5173/). Vite forwards requests under `/api/`. Stop either server with Ctrl+C.

**HTTPS troubleshooting.** Both commands share the local certificate pair under `.runtime/`. If a browser shows a warning, compare its SHA-256 fingerprint to the fingerprint below. The health check should return `{"status":"ok"}`. Run these from `frontend/`.

```sh
openssl x509 -in ../.runtime/local.crt -outform der | openssl dgst -sha256 -binary | openssl base64
curl --cacert ../.runtime/local.crt --silent --show-error --fail --max-time 5 https://127.0.0.1:5173/api/health
```

If the certificate expired, stop both servers, move `local.crt` and `local.key` to a private location, and restart both servers to generate a fresh pair. Keep the private key local.

<a name="try-the-protected-case"></a>

## Try the protected ticket

Run `npm run seed` from `frontend/` with the API stopped. Set a distinct **8–256 character** password for each new account. One command sets up the fare ticket, licence reviews, suspension review and sample Driver records.

The seed reads its records from `data/samples/`. [Demo setup](../data/samples/demo_setup.json) contains account roles, grants, environment variable names and legacy assignments. The [licence manifest](../data/samples/licences/manifest.json) lists the reviewed JPEGs and their checksums. Password values come from the environment or the private `.env`.

| Account | Demo access | Password variable for unattended setup |
| --- | --- | --- |
| OP-01 | Support, including the assigned TKT-101 fare dispute | `COPILOT_SUPPORT_PASSWORD` |
| ADM-01 | All Admin grants, including Safety, Compliance and approvals | `COPILOT_ADMIN_PASSWORD` |
| R-101 | Rider report submission | `COPILOT_RIDER_PASSWORD` |
| D-100 | [Own trips and earnings](#try-the-driver-views) | `COPILOT_DRIVER_PASSWORD` |

Rerunning the seed preserves active accounts' passwords and existing case evidence. It updates the old synthetic licence reviews when all stored document checksums match the prior fixture set. It also retires the older extra demo accounts and keeps their historical records. Ticket assignment and independent approval checks still apply. Run the seed to add missing demo accounts or restore the restricted sample contact used by the Safety reveal. If an older seed retired D-100, the new seed restores it with the supplied password.

For unattended setup, set the password variables in your private capstone `.env`. If needed, copy [`.env.example`](../.env.example) first. Exported variables take precedence. Blank values allow the interactive prompt for accounts that need setup.

SQLite defaults to `.runtime/copilot.sqlite3`. Set `COPILOT_DB_PATH` in the private `.env` to use a different file. Relative paths start at the capstone folder, and an exported value takes precedence. The seed and API use the same setting. For a fresh setup alongside an older database, choose a new path and run the seed to create the current schema and load the fixtures. See [API sign-in and session checks](DEVELOPER_REFERENCE.md#api-authentication).

<a name="simulate-a-rider-report"></a>

## Submit a Rider report

Sign in as **R-101**, open **Rider report**, and enter the issue details. Select **Safety concern** to show **Safety details**, with **Yes**, **No** and **Unknown** for each of the three questions. The receipt shows the ID saved in SQLite as `tickets.id`, for example `TKT-001`. Use the ID in the Support Workbench for an ordinary report. For a safety report, sign in as an authorised Safety Admin, open **Workbench**, and paste the ID into the Ticket ID column filter. Set Severity to **All** or **Review** to include reports awaiting classification. See the [report API and retry rules](DEVELOPER_REFERENCE.md#simulate-a-rider-report).

### Send an outcome reply

1. Submit a report as **R-101** and copy the ticket ID from the receipt.
2. Sign in as the assigned reviewer and open the ticket in **Workbench**. For a new ordinary report use **OP-01**. For a Safety report use the assigned Safety Admin.
3. Under **Reply to rider**, select **Generate reply** or type your own **Outcome message**. If a new draft replaces existing text, select **Undo generation** before editing to restore it. Review the message, then select **Send reply** once the outcome is ready. Each ticket accepts one reply. If confirmation is interrupted, retry the same text to recover the existing receipt.
4. Sign back in as **R-101** and open **Ticket replies** below the report form. The outcome appears under its ticket ID. Select **Refresh replies** to check for updates.

Sending records a simulated in-app notification. Refunds and suspensions follow their own approval workflow.

**Generate reply** runs the same policy lookup as **Search policy**. The draft includes rider-facing guidance from the top verified clause, and the reviewer can see the clause ID, file and page beneath the textbox. OpenAI and the local SLM use that guidance and reviewed style cues from the [local Bitext dataset](DATA_GUIDE.md#generate-the-local-dataset). The application adds a refund statement only for a verified credit. When a verified policy or model draft is unavailable, the reviewer can write a reply manually.

For the local fallback, use the Qwen2.5 1.5B Instruct checkpoint from the Day 22 SLM lab in the training repository. With the lab weights and a compatible training Python environment already installed, activate that environment and start the model from this repository:

```sh
python scripts/serve_training_slm.py --model-path "/path/to/SLM/models/qwen2.5-1.5b"
```

Set `RHC_REPLY_LOCAL_SLM_MODEL=qwen2.5:1.5b` in the capstone `.env` and restart the API. The adapter loads the checkpoint once and binds to localhost port 11434. Configure the primary OpenAI model and its spending limit using the [environment example](../.env.example).

If the reply panel says the running API needs an update, restart the local API with `npm run api` from `frontend/`, then select **Retry**. Startup creates the reply table in the configured database.

<a name="analyse-the-sample-fare-dispute"></a>

## Try the Support views

If an older demo is missing tickets, stop the API and rerun the seed to load the [sample rows](../data/samples/workbench.json).

### Build the 25-ticket demo

From `capstone/`, build a fresh database using an existing local database as the source of the standard demo logins. Choose an unused output filename on each run.

```sh
PYTHONPATH=backend backend/.venv/bin/python scripts/seed_ticket_demo.py \
  --source .runtime/copilot.sqlite3 --output .runtime/demo-tickets-25.sqlite3
```

Set `COPILOT_DB_PATH=.runtime/demo-tickets-25.sqlite3` in the capstone `.env`, restart the API and sign in again. **ADM-01** can see all 25 tickets in **Workbench**. Use **OP-01** for the Support cases, including the refund proposal, and **R-101** to view sent replies. The source database retains its original tickets, pending actions and history. To return to it, set `COPILOT_DB_PATH=.runtime/copilot.sqlite3` and restart the API.

With the local MiniLM files available, publish the PDF vectors for hybrid policy search and policy-grounded replies:

```sh
PYTHONPATH=backend backend/.venv/bin/python -m app.services.evidence.policy_pdfs \
  --database .runtime/demo-tickets-25.sqlite3
```

| Category | Ticket IDs | Demo highlights |
| --- | --- | --- |
| Fare dispute | TKT-101, TKT-104, TKT-111, TKT-121, TKT-122 | As OP-01, TKT-101 recommends a ₹100 refund and TKT-121 shows no refund due. As ADM-01, TKT-122 shows manual review because GPS coverage is sparse. |
| Payment issue | TKT-102, TKT-112, TKT-123, TKT-124, TKT-125 | TKT-112 shows pending. TKT-123 shows a settlement and correction. TKT-124 shows a failed attempt. TKT-125 shows two settlements. |
| Lost item | TKT-103, TKT-113, TKT-126, TKT-127, TKT-128 | TKT-126 has a verified trip and supports an end-to-end reply to R-101. TKT-128 demonstrates manual follow-up for a missing trip. |
| Route complaint | TKT-105, TKT-114, TKT-129, TKT-130, TKT-131 | TKT-129 matches the baseline, TKT-130 has sparse GPS and TKT-131 shows a detour. |
| Safety | TKT-202, TKT-302, TKT-204, TKT-205, TKT-206 | These cover S1, S2, S3, S4 and awaiting review respectively. TKT-202 has urgent follow-up and an auditable contact reveal. TKT-302 supports a suspension proposal. TKT-206 supports an end-to-end reply to R-101. |

In the Admin Workbench, **ADM-01** owns four reports with synthetic trips. Select **Assigned to me** and expand a ticket to see the pickup and drop-off zones and times in **Trip details**.

| Ticket | Trip | Workflow |
| --- | --- | --- |
| TKT-111 | T-111 | Select **Analyse dispute** for a cited ₹100 refund recommendation before any simulated refund has been applied. |
| TKT-112 | T-112 | Select **Check payments** to see the pending ₹640 payment. |
| TKT-113 | T-113 | Confirm the trip for manual lost-item follow-up. |
| TKT-114 | T-114 | Select **Analyse route** to compare planned and measured distances. |

For older demos, rerun `npm run seed` from `frontend/` with the API stopped to link these four trips to the matching sample reports.

### Change a ticket assignment

In the Admin Workbench, open the ticket and choose a reviewer from the **Assignment** dropdown in the details. On Safety tickets, the dropdown is under **Response timeline**. The selection saves immediately. A Support-authorised Admin can assign ordinary tickets to another active Support reviewer. A Safety Admin can hand off a Safety ticket they own or assign a report awaiting a reviewer to another Safety Admin. The new reviewer can open the report as soon as the change is saved.

An Admin viewing a Support ticket assigned to someone else sees the overview. To open the rider report, analysis and reply tools, select your account in **Assignment**.

Finish any pending approval or approved simulation before transferring its ticket. The Audit view records the change and both reviewer IDs.

1. Open **Workbench** and select **TKT-101** under **Ticket ID**. Check the ₹100 recommendation, T-101, policy citations and coarse trip map. Expect **Rules only** without a model. [Fare walkthrough](DEVELOPER_REFERENCE.md#analyse-the-sample-fare-dispute)
2. Open the bottom-right Support Agent chat. Ask a fare question, then ask for the rider's home address and check that it is refused.
3. As **R-101**, submit a **Payment issue** with **T-101**. Return as **OP-01**, open the new ticket and select **Check payments** to see the recorded settlement and correction. **TKT-102** exercises the missing verified trip state. Open **TKT-103** for lost-item follow-up or **TKT-104** for a fare dispute without a trip reference.
4. After [importing development data](DATA_GUIDE.md#import-development-data), open **Incidents** and select **NYC**. The five exercises include payment, map, pricing, GPS and fare-rule incidents.

## Try the Admin Safety view

- Submit the **TKT-202** Safety concern fixture through the Support API, then sign in as **ADM-01** and open it from the **Safety** tab next to **All tickets** in **Workbench**. If an older TKT-202 already shows **Fare dispute** as its submitted category, stop the API and run `npm run seed` from `frontend/` to correct the matching demo record.
- On S1 tickets, start with **Urgent rider follow-up** above **Response timeline**. Use **Claim report** when a report has no eligible owner. Use **Acknowledge** to record the human response separately from receipt.
- In **Rider report**, read the statement and compare the rider’s category and answers with the routed severity. The statement appears inline for the assigned Safety reviewer, and RideDesk records the access when the ticket opens. Select **Search policy** under **Applicable safety policy** to retrieve the rule for the ticket’s severity. RideDesk shows the local reference when the search is unavailable or finds no match.
- **Propose temporary suspension** appears in **Driver review** when the current reviewer owns the ticket and a documented driver review exists. TKT-302 is the demo for this action. TKT-202 shows the urgent rider workflow.
- Open the bottom-right Safety Agent chat on an assigned ticket to ask about urgency, next steps or acknowledgement. On TKT-202, an assigned Admin with phone unmask permission can also select **Verify contact** and reveal the synthetic phone briefly. [Safety walkthrough](DEVELOPER_REFERENCE.md#try-immediate-safety-escalation)

## Review licences and approvals

| Workflow | How to exercise it |
| --- | --- |
| <a name="try-driver-licence-review"></a>Licence review | As **ADM-01**, open **Licence reviews** and select **LC-55120** from the list. The review findings open to the right on desktop. Provision the local LiteParse OCR model for expiry and identifier checks. Use **Reveal licence** to inspect the available current and previous images. [Licence walkthrough](DEVELOPER_REFERENCE.md#try-driver-licence-review) |
| <a name="try-sensitive-action-approval"></a>Refund and suspension decisions | As **OP-01**, analyse TKT-101 and choose **Propose refund**. Switch to **ADM-01** and open **Approvals** to decide, execute or reverse the simulation. For suspension, propose from assigned TKT-302 and switch to a different Admin with the Trust and Safety Lead grant. The standard seed creates one Admin, so the second reviewer is exercised in isolated tests. [Approval walkthrough](DEVELOPER_REFERENCE.md#try-sensitive-action-approval) |

## Review the audit trail

1. Analyse **TKT-101** as **OP-01**. To record an approved action, propose the refund and approve it from the separate **ADM-01** session.
2. Open **Audit** as **ADM-01** and select **View trace** on a **TKT-101** event. Read the linked events in chronological order. Ticket intake, analysis, model mode and action events share a trace ID. Published evidence and incident correlation appear when those stages record linked events.
3. Select **Back to recent events** to see access denials and licence reveals too. The operational metrics cover the full local database. [API and metric definitions](DEVELOPER_REFERENCE.md#read-the-audit-feed)

If Audit asks for the updated API, restart `npm run api` from `frontend/` and click **Retry**.

## Try the Driver views

1. Rerun `npm run seed` with the API stopped if the current local database is missing the sample records or the zone catalogue. The seed loads both and preserves existing passwords.
2. Sign in as **D-100**. **My trips and earnings** shows trip count, trips with earnings and recorded earnings by currency above the table. The table lists **T-401**, **T-403** and **T-404**, including pickup and drop-off zones and UTC times.
3. The **Earnings** column shows the matching entries **E-401**, **E-403** and **E-404** for **INR 320.00**, **INR 240.00** and **INR 376.00** respectively. Trips without earnings remain visible. The table displays both IDs as plain text.
4. To open a detail directly, append `?trip=T-401` or `?earning=E-401` to the RideDesk URL. Changing the reference to **T-402** or **E-402** shows **Record unavailable.**, the same message shown for a missing reference.

See the [Driver API and ownership checks](DEVELOPER_REFERENCE.md#read-driver-records).

## Run checks

### Frontend checks

From `frontend/`:

```sh
npm run build
npm test
```

The build runs TypeScript checks. The browser test starts its own HTTPS servers with temporary demo data. It needs the backend virtual environment, OpenSSL and Chrome. Set `CHROME_PATH` if Chrome is installed in a custom location.

<a name="test-offline"></a>

### Backend tests

From the capstone directory:

```sh
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error
```

### CI smoke check

```sh
backend/.venv/bin/python ci/smoke.py
backend/.venv/bin/python ci/verify_smoke.py
```

The second command reproduces a blocked run and a corrected run in a temporary copy. See the [workflow](../.github/workflows/capstone-smoke.yml) and [evidence index](evidence/index.md).

### GitHub Actions release gates

The [release workflow](../.github/workflows/capstone-smoke.yml) runs three independent gates on the same commit. The functional job runs the offline backend tests, builds the frontend and runs its Chrome workflow. The security job runs the six checks below and saves their sanitised JSON reports. The AI quality job replays the frozen holdout with the PRD thresholds for dispute agreement, severity, on-time S1 routing and extractive citation faithfulness. It reports the evaluation mode. Provider-generated answers and OCR quality have separate evidence requirements.

Provide the approved synthetic holdout in an Actions artifact named `ride-hailing-quality-holdout`, with `manifest.json` and its files at the artifact root. Set the repository variables `RHC_QUALITY_DATASET_RUN_ID` to the source run ID and `RHC_QUALITY_MANIFEST_SHA256` to the SHA-256 of that manifest. For this workflow, use an approved CI-safe synthetic holdout export. Keep the full local operations export, restricted originals, and credentials in their approved storage. Use the manifest and only the subset needed for disputes, safety and policy lookup. Keep the original relative paths so the evaluator can verify file hashes. Archive expiry or an unavailable source run blocks the job. Missing inputs, a changed digest or an incomplete replay blocks the job. The evaluator checks the hashes recorded in the manifest before reading holdout files. The workflow uploads scores and evidence summaries.

On `main`, the `staging` environment job requires success from every gate. It verifies the candidate's checksum and commit, then publishes the tested bundle as `staging-<commit SHA>` in GitHub Actions. This is the prototype's simulated staging target. PRs run the gates before merge.

For a gate drill, dispatch the workflow from `main` with `block_gate` set to `functional`, `security` or `quality`. The chosen job deliberately fails after its real checks pass. Save the run and skipped staging job as barrier evidence. Dispatch again with `block_gate` set to `none` for the corrected run. Genuine dependency findings, missing holdout results or below-threshold scores still block promotion. Record those outcomes in the release evidence.

### Local security checks

```sh
backend/.venv/bin/python ci/security.py --output .runtime/security-reports
```

The runner writes six build-scoped reports and exits with an error if any check fails or is blocked. See the [security evidence and scanner setup](evidence/tasks/RHC-028/README.md).

## Technical reference

| Topic | Details |
| --- | --- |
| <a name="backend-settings"></a><a name="optional-model-assistance"></a>Backend settings and model fallback | [Environment settings](DEVELOPER_REFERENCE.md#backend-settings) · [OpenAI, local SLM and rules-only modes](DEVELOPER_REFERENCE.md#optional-model-assistance) |
| <a name="hybrid-policy-search"></a>Search | [Pinecone, SQLite, BM25 and RRF](DEVELOPER_REFERENCE.md#hybrid-policy-search) |
| <a name="reconstruct-an-imported-fare"></a><a name="investigate-a-gps-jump"></a>Fare and GPS evidence | [Imported fares](DEVELOPER_REFERENCE.md#reconstruct-an-imported-fare) · [Fraud handoff](DEVELOPER_REFERENCE.md#investigate-a-gps-jump) |
| <a name="rank-incident-causes-locally"></a><a name="check-affected-riders"></a>Incidents and payments | [Root-cause ranking](DEVELOPER_REFERENCE.md#rank-incident-causes-locally) · [Affected riders](DEVELOPER_REFERENCE.md#check-affected-riders) |
| <a name="data-contracts-and-agent-permissions"></a><a name="shared-read-only-mcp-tools"></a><a name="local-privacy-boundaries"></a>Access and privacy | [Data contracts](DEVELOPER_REFERENCE.md#data-contracts-and-agent-permissions) · [MCP tool permissions](DEVELOPER_REFERENCE.md#shared-read-only-mcp-tools) · [Privacy boundaries](DEVELOPER_REFERENCE.md#local-privacy-boundaries) |
