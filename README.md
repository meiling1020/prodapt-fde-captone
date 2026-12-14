# RideDesk · Ride-hailing support and safety copilot

RideDesk helps support staff investigate fare disputes and routes urgent reports to a restricted safety queue. The local demo uses synthetic cases and runs without dataset downloads or model API keys.

## Quick start

Use Python 3.11+, uv, Node.js 24 or 26, npm and OpenSSL. Start both terminals in the folder containing this README.

**Terminal 1 · Install dependencies and start the API**

```sh
uv sync --project backend --locked
cd frontend
npm ci --no-audit --no-fund
npm run seed
npm run api
```

On first setup, `npm run seed` creates **OP-01** (Support), **ADM-01** (Admin with all Admin grants), and the synthetic evidence. Choose two distinct passwords of at least 8 characters. For later starts, [check whether to skip seeding](docs/DEVELOPER_GUIDE.md#try-the-protected-case).

**Terminal 2 · Start the web app**

```sh
cd frontend
npm run dev
```

Open [RideDesk](https://127.0.0.1:5173/). If your browser warns about HTTPS, [verify the local certificate](docs/DEVELOPER_GUIDE.md#run-the-react-console).

**Try the demo.** Submit **Fare dispute**, sign in as **OP-01**, then open **Workbench** in the left sidebar and select **Analyse dispute** for **C-101**. Expect a [₹100 recommendation](docs/DEVELOPER_GUIDE.md#analyse-the-sample-fare-dispute) with trip and policy citations. No refund is issued.

By default, fare analysis shows up to two relevant policy clauses. [Tune search in `.env`](docs/DEVELOPER_GUIDE.md#backend-settings). Search works offline with BM25. [Enable hybrid search](docs/DEVELOPER_GUIDE.md#hybrid-policy-search) to add local MiniLM embeddings and ChromaDB. The workbench shows the model status for each analysis. The fare demo works in rules-only mode. [Configure optional model assistance](docs/DEVELOPER_GUIDE.md#optional-model-assistance).

**Explore Support.** The sidebar shows the screens available to the signed-in account. Select a row in **Workbench → Support cases**. Fare disputes include a trip view when available and **Copilot chat** for questions such as “Why was the fare higher?”. The incident board shows published incident windows in local city time. [Load evidence and try the Support views](docs/DEVELOPER_GUIDE.md#try-the-support-views).

**Review Safety.** Sign in as **ADM-01** and open **Workbench → Safety queue** for the restricted, read-only table. It shows S1–S4, routing and review times, acknowledgement status and the local checklist. S1 routing works independently of optional advisory screening and MCP guidance. [Try the Safety queue](docs/DEVELOPER_GUIDE.md#try-the-admin-safety-view).

**Review synthetic licences.** An optional macOS OCR dependency enables the local Compliance Agent. [Set up the compliance demo](docs/DEVELOPER_GUIDE.md#try-driver-licence-review).

**Review sensitive actions.** A separate Admin can approve or reject the ₹100 refund and the proposed D-55120 suspension through the local API. [Try the approval demo](docs/DEVELOPER_GUIDE.md#try-sensitive-action-approval).

## Design diagrams

See the [entity-relationship diagrams](docs/ENTITY_RELATIONSHIPS.md) for the current database. The diagrams below include planned features. See [implementation progress](docs/TASKS.md) for what works today.

<details>
<summary>Who can do what, and which agents and MCP tools help?</summary>

![Driver, Support and Admin actions mapped to the four software agents, read-only tools and human approvals](docs/images/role-actions.svg)

[Open full size](docs/images/role-actions.svg) · [Explore the user journeys](docs/USER_JOURNEYS_AND_DATA.md)

</details>

<details>
<summary>How do the local prototype and production design fit together?</summary>

![React, FastAPI and SQLite with direct safety escalation, shared agent tools and the planned production architecture](docs/images/architecture-overview.svg)

[Open full size](docs/images/architecture-overview.svg) · [System architecture](docs/ARCHITECTURES.md) · [Architecture decisions](docs/ADR.md)

</details>

## Project structure

<details>
<summary>Browse backend, frontend, data, tests and documentation files</summary>

```text
.
├── backend/app/
│   ├── main.py                    FastAPI entry point
│   ├── contracts.py               Input validation and record links
│   ├── database.py                SQLite connection and setup
│   ├── settings.py                Backend settings from .env
│   ├── models.py                  Database records
│   ├── seeds/                     Local demo provisioning
│   │   ├── demo.py                Accounts, fare and Safety evidence
│   │   └── licences.py             Synthetic licence reviews
│   ├── routers/                   HTTP endpoints
│   │   ├── actions.py             Proposals, approval queue and decisions
│   │   ├── auth.py                Sign-in and sessions
│   │   ├── reports.py             Simulated Rider reports
│   │   ├── cases.py               Case summaries, analysis and chat
│   │   ├── safety.py              Restricted safety queue
│   │   ├── events.py              Incoming event batches
│   │   └── incidents.py           Payment evidence for an incident
│   ├── agents/
│   │   ├── support.py             Fare dispute recommendations
│   │   └── fraud.py               GPS jump investigation
│   ├── tools/
│   │   └── mcp_server.py          Read-only tools and access checks
│   ├── services/                  Business rules
│   │   ├── approvals.py           Versioned proposals and separate approval checks
│   │   ├── intake.py              Report and case creation
│   │   ├── triage.py              Deterministic safety routing
│   │   ├── ingest.py              Event validation and replay
│   │   ├── incidents.py           Incident grouping and cause ranking
│   │   ├── payments.py            Duplicate charges and affected riders
│   │   ├── routes.py              GPS quality and route reconstruction
│   │   ├── search.py              Hybrid retrieval and policy citations
│   │   └── fares.py               Meter, policy and settlement checks
│   └── security/
│       ├── access.py              Sessions and user permissions
│       ├── scopes.py              Agent and tool permissions
│       ├── privacy.py             Identifier and text protection
│       └── images.py              Image redaction
├── frontend/src/
│   ├── App.tsx                    Login and role-based navigation
│   ├── Report.tsx                 Simulated Rider report form
│   ├── Workbench.tsx              Fare analysis, coarse map and scoped chat
│   ├── Incidents.tsx              Incident board and affected riders
│   ├── Safety.tsx                 Restricted read-only safety queue
│   ├── api.ts                     Backend requests
│   └── style.css                  App styles
├── frontend/tests/
│   ├── seed_workbench.py          Isolated browser fixture
│   └── workbench.test.mjs         Workbench and incident checks
├── scripts/
│   ├── generate_data.py           Sample trips and generate records
│   ├── enrich_data.py             Link disputes to supporting evidence
│   └── ingest_data.py             Import development records
├── data/
│   ├── samples/                   Bundled synthetic demo inputs
│   │   ├── fare.json              Trip, GPS, tariff, policy and payments
│   │   └── reports.json           Fare and safety reports
│   ├── raw/                       Downloaded sources
│   └── generated/                 Versioned datasets
├── tests/
│   ├── conftest.py                Shared test fixtures
│   ├── test_access.py
│   ├── test_contracts.py
│   ├── test_data.py
│   ├── test_dispute.py
│   ├── test_fares.py
│   ├── test_fraud.py
│   ├── test_incidents.py
│   ├── test_ingest.py
│   ├── test_intake.py
│   ├── test_payments.py
│   ├── test_privacy.py
│   ├── test_search.py
│   ├── test_smoke.py
│   ├── test_tools.py
│   ├── verify_dataset.py          Offline dataset checks
│   └── verify_pipeline.py         Development data replay and scoring
├── ci/
│   ├── smoke.py                   Run the backend regression suite
│   └── verify_smoke.py            Verify failure and recovery
└── docs/
    ├── DISCOVERY.md               Personas and business needs
    ├── CLIENTS.md                 Client decisions
    ├── PRD.md                     Requirements and acceptance criteria
    ├── USER_JOURNEYS_AND_DATA.md  Workflows and sample data
    ├── ADR.md                     Architecture decision records
    ├── ARCHITECTURES.md           System design and diagrams
    ├── DEVELOPER_GUIDE.md         Setup, troubleshooting and tests
    ├── DATA_GUIDE.md              Dataset preparation and import
    ├── PROMPTS.md                 Development prompts
    ├── PLANS.md                   Delivery plan
    ├── TASKS.md                   Task status and next steps
    ├── images/                    Diagrams
    └── evidence/                  Verification results
```

</details>

## Documentation

| I want to… | Go to |
| --- | --- |
| Set up accounts or troubleshoot HTTPS | [Accounts](docs/DEVELOPER_GUIDE.md#try-the-protected-case) · [Local HTTPS](docs/DEVELOPER_GUIDE.md#run-the-react-console) |
| Explore the workflows | [User journeys and examples](docs/USER_JOURNEYS_AND_DATA.md) · [API walkthrough](docs/DEVELOPER_GUIDE.md#simulate-a-rider-report) · [GPS handoff](docs/DEVELOPER_GUIDE.md#investigate-a-gps-jump) |
| Generate, import or verify data | [Demo samples](docs/DATA_GUIDE.md#bundled-demo-samples) · [Data guide](docs/DATA_GUIDE.md) · [Incident analysis](docs/DEVELOPER_GUIDE.md#rank-incident-causes-locally) |
| Run tests or check results | [Backend](docs/DEVELOPER_GUIDE.md#test-offline) · [Frontend](docs/DEVELOPER_GUIDE.md#frontend-checks) · [CI](docs/DEVELOPER_GUIDE.md#ci-smoke-check) · [Evidence](docs/evidence/index.md) |
| Understand the design | [Architecture](docs/ARCHITECTURES.md) · [ADRs](docs/ADR.md) · [Developer guide](docs/DEVELOPER_GUIDE.md) · [MCP tools](docs/DEVELOPER_GUIDE.md#shared-read-only-mcp-tools) |
| Review scope and progress | [Discovery](docs/DISCOVERY.md) · [Requirements](docs/PRD.md) · [Decisions](docs/CLIENTS.md) · [Plan](docs/PLANS.md) · [Tasks](docs/TASKS.md) |
