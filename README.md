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

Run `npm run seed` only for a new database. It prompts for four distinct passwords of at least 12 characters. Remember the one for **OP-01**.

**Terminal 2 · Start the web app**

```sh
cd frontend
npm run dev
```

Open [RideDesk](https://127.0.0.1:5173/). If your browser warns about HTTPS, [verify the local certificate](docs/DEVELOPER_GUIDE.md#run-the-react-console).

**Try the demo.** Submit **Fare dispute**, sign in as **OP-01**, then open **Workbench → Analyse dispute** for **C-101**. Expect a ₹100 recommendation with two citations. No refund is issued.

## Documentation

| I want to… | Go to |
| --- | --- |
| Set up accounts or troubleshoot HTTPS | [Accounts](docs/DEVELOPER_GUIDE.md#try-the-protected-case) · [Local HTTPS](docs/DEVELOPER_GUIDE.md#run-the-react-console) |
| Explore the workflows | [User journeys and examples](docs/USER_JOURNEYS_AND_DATA.md) · [API walkthrough](docs/DEVELOPER_GUIDE.md#simulate-a-rider-report) |
| Generate, import or verify data | [Data guide](docs/DATA_GUIDE.md) · [Incident analysis](docs/DEVELOPER_GUIDE.md#rank-incident-causes-locally) |
| Run tests or check results | [Backend](docs/DEVELOPER_GUIDE.md#test-offline) · [Frontend](docs/DEVELOPER_GUIDE.md#frontend-checks) · [CI](docs/DEVELOPER_GUIDE.md#ci-smoke-check) · [Evidence](docs/evidence/index.md) |
| Understand the design | [Architecture and ADRs](docs/ARCHITECTURES.md) · [Developer guide](docs/DEVELOPER_GUIDE.md) · [MCP tools](docs/DEVELOPER_GUIDE.md#shared-read-only-mcp-tools) |
| Review scope and progress | [Discovery](docs/DISCOVERY.md) · [Requirements](docs/PRD.md) · [Decisions](docs/CLIENTS.md) · [Plan](docs/PLANS.md) · [Tasks](docs/TASKS.md) |
