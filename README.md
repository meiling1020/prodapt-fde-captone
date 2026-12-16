# RideDesk · Ride-hailing support and safety copilot

RideDesk records rider reports as tickets in SQLite, helps Support investigate fare disputes and routes urgent reports to a restricted Safety queue. The local setup includes sample accounts and evidence for testing and can run without dataset downloads or model API keys.

## Quick start

Use Python 3.11+, uv, Node.js 24 or 26, npm and OpenSSL. Start both terminals in the folder containing this README.

**Terminal 1 · Install dependencies and start the API**

```sh
uv sync --project backend --locked --extra ocr
cd frontend
npm ci --no-audit --no-fund
npm run seed
npm run api
```

The `ocr` extra installs LiteParse. From the capstone root, provision the local model once before using licence OCR.

```sh
LITEPARSE_MODEL_DIR="$PWD/.runtime/liteparse-models" backend/.venv/bin/lit models pull ocria-nano
```

An authorised reviewer can still reveal available licence images while the OCR model is unavailable.

On first setup, `npm run seed` loads `data/samples/` and creates **OP-01** (Support), **ADM-01** (Admin), **R-101** (Rider), **D-100** (Driver), the synthetic evidence and the coarse zone catalogue. Choose distinct passwords of at least 8 characters. For later starts, [check whether to skip seeding](docs/DEVELOPER_GUIDE.md#try-the-protected-case).

**Terminal 2 · Start the web app**

```sh
cd frontend
npm run dev
```

Open [RideDesk](https://127.0.0.1:5173/). If your browser warns about HTTPS, [verify the local certificate](docs/DEVELOPER_GUIDE.md#run-the-react-console).

## Try the demo

1. Sign in as **R-101**. In **Rider report**, choose **Fare dispute**, enter trip **T-101**, describe the issue and submit. Save the new **Ticket ID**, for example `TKT-001`, then sign out.
2. Sign in as **OP-01** and open **Workbench**. Select the new ticket and click **Analyse dispute** to see the rules-based ₹100 recommendation on the linked sample trip. To inspect just the route, submit a **Route complaint** for the same trip and select **Analyse route** on that ticket. Click the selected row again to collapse its details. Both queues show receipt times in UTC as `DD/MM/YYYY HH:MM:SS`.
3. In the same ticket, click the chat icon in the bottom right and ask **“How much can I refund?”**, then **“Why?”**. The Support Agent explains the recommendation using the ticket's MCP evidence. The sample works offline with rules and keyword search.
4. As **R-101**, submit a **Safety concern** and answer **Immediate danger**, **Incident still happening**, and **Injury reported**. Sign in as **ADM-01** and use the Workbench Ticket ID filter to find the report. Try **TKT-202** for the demo Safety concern. Open the bottom-right chat and ask **“Is this urgent?”**, **“What are the next steps?”**, or **“What’s the status of this report?”**. The chat suggests supported questions when it cannot match what you asked.
5. Sign in as **D-100**. **My trips and earnings** shows each trip with its recorded earnings in the same row. [Driver walkthrough](docs/DEVELOPER_GUIDE.md#try-the-driver-views)

Use the category tabs above either Workbench list. On an assigned **Route complaint**, ask the Support Agent **“Did the trip take a detour?”** to see the measured distance and verified baseline with their source. Support Agent chat also answers ticket summary, status and assignment questions for ordinary categories. An authorised Admin can select **Delete ticket** and confirm to remove a ticket from active views while preserving its audit history.

Select **Assigned to me** in the Admin Workbench to show your tickets within the current category and search filters. Select it again to clear the assignment filter. To reassign an open ticket, choose an eligible reviewer from the **Assignment** dropdown in its details. The selection saves immediately. [Assignment walkthrough](docs/DEVELOPER_GUIDE.md#change-a-ticket-assignment)

Assigned reviewers see **Rider report** on fare, route, payment and lost-item tickets, with the original statement, report time, trip reference and submitted answers.

Use **Reply to rider** in an assigned Support or Safety ticket to send one outcome message. **Generate reply** uses the top verified policy clause and Bitext style cues to prepare an editable draft with OpenAI or the Day 22 Qwen2.5 1.5B fallback. The reply panel shows the policy citation. [Outcome reply walkthrough](docs/DEVELOPER_GUIDE.md#send-an-outcome-reply)

The [25-ticket demo profile](docs/DEVELOPER_GUIDE.md#build-the-25-ticket-demo) gives the Admin Workbench five examples in each category.

Select **Search policy** in the **Applicable policy** section to find the top matching PDF clause, its citation, relevance score and rank. In hybrid search, the displayed score is cosine similarity and the rank comes from reciprocal rank fusion. Keyword-only search displays keyword coverage and the BM25 rank. The ticket’s verified city and event time determine which policy version can appear. Assigned Safety reviewers can search for the reference clause for the recorded severity.

In **Workbench**, open a **Payment issue** and select **Check payments** to see recorded events for a trip verified when the rider submitted the report. For **Lost item**, the assigned reviewer sees the report and trip reference for manual follow-up. S1 safety details put urgent rider follow-up first. The assigned Safety reviewer sees the rider’s statement and answers inline, the applicable local policy, and the suspension proposal action when a verified driver review is available.

Open **Licence reviews** as ADM-01 and select a review to compare expiry and OCR findings. Select **Reveal licence** to briefly inspect the available images. Use **Approve** or **Reject** at the bottom of the panel to record the decision. Approval requires passing checks. Propose a refund as OP-01 and switch to ADM-01 to review it under **Approvals**. [Licence walkthrough](docs/DEVELOPER_REFERENCE.md#try-driver-licence-review)

Open **Audit** as ADM-01 and select **View trace** on a **TKT-101** event to follow analysis and approval. [Audit walkthrough](docs/DEVELOPER_GUIDE.md#review-the-audit-trail)

Support checks the assigned trip, reconciles settlement and earlier credits, and calculates the recommendation from the verified route and fare policy. Fraud reviews unexplained GPS jumps. Refunds go through independent approval and an idempotent simulated execution. [Fare-dispute walkthrough](docs/DEVELOPER_REFERENCE.md#reconstruct-an-imported-fare)

In **Safety details**, riders can report whether they are somewhere safe and select the incident type. **Follow up on this safety ticket** carries the ID from the receipt into a new follow-up. Riders can also enter an earlier ID through **Follow up on a previous safety ticket**. The backend verifies ownership before linking and keeps current danger eligible for urgent routing. [Safety intake checks](docs/evidence/tasks/RHC-029/README.md#structured-rider-intake)

For a concerning-driving report, Rider intake can use an owned trip’s verified drop-off to confirm completion. [Safety severity replay](docs/evidence/tasks/RHC-029/README.md#safety-severity-follow-up)

## Test and regenerate data

Build or refresh the SQLite fallback with the [policy PDF indexer](data/samples/policy-rag/README.md#load-the-corpus) from the capstone root after provisioning local MiniLM. The authenticated `POST /policies/search` endpoint returns ranked clauses with PDF citations.

```sh
PYTHONPATH=backend backend/.venv/bin/python -m app.services.evidence.policy_pdfs
```

Run backend tests from the capstone directory. Run the frontend build and Chrome check from `frontend/`. See the [Developer Guide](docs/DEVELOPER_GUIDE.md#run-checks) for prerequisites and CI smoke commands.

```sh
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error
(cd frontend && npm run build && npm test)
```

The **Ride-Hailing Operations Dataset** rebuilds 99,541 records from January 2026 NYC TLC trips and zones, adapted Bitext support text and synthetic enrichment. The generated dataset lives in `data/generated/ride-hailing-operations/`. See the [data guide](docs/DATA_GUIDE.md#generate-the-local-dataset) for raw inputs, the record breakdown and [development import](docs/DATA_GUIDE.md#import-development-data).

```sh
PYTHONPATH=backend backend/.venv/bin/python -m scripts.build_operations_dataset
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/verify_operations_dataset.py -q -W error --tb=short
```

Use the [RHC-029 evaluation command](docs/evidence/tasks/RHC-029/README.md#replay) to score the frozen operations holdout and write a sanitised quality report locally.

## Schema extensions

| Record | Extensions to the assignment |
| --- | --- |
| Trip | Add `currency`, `provenance` and `evidence_version`. Keep precise coordinates in the restricted processor. |
| Ticket | Add optional `assigned_to` and `policy_version`, plus `evidence_version`. A missing trip can still enter Safety review. The intake keeps the submitted type in the restricted report and exposes the effective category as `type`. Safety queue records carry the reason, validation, receipt, deadline, acknowledgement and optional follow-up ticket reference. Keep `gt_decision` in offline evaluation. API responses use `ticket_id` and `/tickets`. Frozen import files retain `case_id`. |
| Ticket reply | Add a restricted outcome message and send time keyed by the report's ticket ID. The audit event stores the reviewer, ticket and send time. |
| Sensitive action | Add `ticket_id`, `impact`, `policy` and `policy_version`. Refunds add `amount` and `currency`. The proposal API binds evidence references to an evidence version and uses a proposal version for decisions. |
| Operations dataset | Contacts carry Bitext row and channel, while incident records carry city, zone, service and time. Trace plans carry expected samples and interval; driver document rows link original and protected preview images. The manifest records the chronological cutoff, source and output digests, seed and counts. |

See the [validation contracts](backend/app/contracts.py), [action API walkthrough](docs/DEVELOPER_REFERENCE.md#try-sensitive-action-approval) and [design contracts](docs/ARCHITECTURES.md#4-contracts-and-access).

### Local database schema

API startup creates missing tables, including the audit trace table. For a database from before the Ticket rename, point `COPILOT_DB_PATH` to a fresh file and run `npm run seed`. Keep the original database if you need its history. The frozen dataset keeps its original format.

## Design diagrams

See the [target entity relationships](docs/ENTITY_RELATIONSHIPS.md) for the intended product design. The diagrams below include planned features. See [implementation progress](docs/TASKS.md) for what works today.

<details>
<summary>Who can do what, and which agents and MCP tools help?</summary>

![Rider, Driver, Support and Admin actions mapped to the four software agents, read-only tools and human approvals](docs/images/role-actions.svg)

[Open full size](docs/images/role-actions.svg) · [Explore the user journeys](docs/USER_JOURNEYS_AND_DATA.md)

</details>

<details>
<summary>How do the local prototype and production design fit together?</summary>

![React, FastAPI and SQLite with direct safety escalation, shared agent tools and the planned production architecture](docs/images/architecture-overview.svg)

[Open full size](docs/images/architecture-overview.svg) · [System architecture](docs/ARCHITECTURES.md) · [Architecture decisions](docs/ADR.md)

</details>

## Project structure

| Folder | Where to start |
| --- | --- |
| [Backend](backend/app) | `main.py` starts FastAPI. [Routers and services](docs/ARCHITECTURES.md#backend-workflow-packages) are grouped by workflow. The four LangGraph specialists live in `agents/support.py`, `fraud.py`, `safety.py` and `compliance.py`. |
| [Frontend](frontend/src) | `App.tsx` handles sign-in and navigation. `Workbench.tsx` and `Safety.tsx` contain the two ticket queues. |
| [Data](data) and [scripts](scripts) | `data/samples/` supplies the ready-to-use demo fixtures. `scripts/build_operations_dataset.py` builds and imports the operations dataset. |
| [Tests](tests) and [CI](ci) | `frontend/tests/` holds browser checks. `ci/smoke.py` runs the backend smoke suite. |
| [Documentation](docs) | Product, design and delivery references. Verification records live in `docs/evidence/`. |

## Documentation

| I want to… | Go to |
| --- | --- |
| Set up accounts or troubleshoot HTTPS | [Accounts](docs/DEVELOPER_GUIDE.md#try-the-protected-case) · [Local HTTPS](docs/DEVELOPER_GUIDE.md#run-the-react-console) |
| Explore the workflows | [User journeys and examples](docs/USER_JOURNEYS_AND_DATA.md) · [API walkthrough](docs/DEVELOPER_GUIDE.md#simulate-a-rider-report) · [GPS handoff](docs/DEVELOPER_GUIDE.md#investigate-a-gps-jump) |
| Generate, import or verify data | [Demo samples](docs/DATA_GUIDE.md#bundled-demo-samples) · [Data guide](docs/DATA_GUIDE.md) · [Incident analysis](docs/DEVELOPER_GUIDE.md#rank-incident-causes-locally) |
| Run tests or check results | [Backend](docs/DEVELOPER_GUIDE.md#test-offline) · [Frontend](docs/DEVELOPER_GUIDE.md#frontend-checks) · [CI/CD release gates](docs/DEVELOPER_GUIDE.md#github-actions-release-gates) · [Safety golden set](docs/evidence/tasks/RHC-030/ai-quality.md#safety-evidence) · [Evidence](docs/evidence/index.md) |
| Understand the design | [Architecture](docs/ARCHITECTURES.md) · [ADRs](docs/ADR.md) · [Developer guide](docs/DEVELOPER_GUIDE.md) · [MCP tools](docs/DEVELOPER_GUIDE.md#shared-read-only-mcp-tools) |
| Review scope and progress | [Discovery](docs/DISCOVERY.md) · [Requirements](docs/PRD.md) · [Decisions](docs/CLIENTS.md) · [Plan](docs/PLANS.md) · [Tasks](docs/TASKS.md) |
