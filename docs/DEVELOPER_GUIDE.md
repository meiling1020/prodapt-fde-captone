# RideDesk developer guide

[README](../README.md) · [Data guide](DATA_GUIDE.md) · [Developer reference](DEVELOPER_REFERENCE.md) · [Test evidence](evidence/index.md)

Use this guide to start RideDesk, try the demo and run checks. Run commands from the capstone directory unless noted.

## Run locally

Use Python 3.11+, uv, Node.js 24 or 26, npm and OpenSSL. The bundled demo works without dataset downloads or model API keys.

**Terminal 1 · Install, seed and start the API**

```sh
uv sync --project backend --locked
cd frontend
npm ci --no-audit --no-fund
npm run seed
npm run api
```

See [when to seed](#try-the-protected-case). After setup, start this terminal with `npm run api` from `frontend/`. For a backend-only check, see the [HTTP health command](DEVELOPER_REFERENCE.md#backend-only-health-check).

## Run the React console

**Terminal 2 · Start Vite**

```sh
cd frontend
npm run dev
```

Open [RideDesk](https://127.0.0.1:5173/). API calls go through Vite under `/api/`. Stop each server with Ctrl+C.

**HTTPS troubleshooting.** Both commands share the local certificate pair under `.runtime/`. If a browser shows a warning, compare its SHA-256 fingerprint to the fingerprint below. The health check should return `{"status":"ok"}`. Run these from `frontend/`.

```sh
openssl x509 -in ../.runtime/local.crt -outform der | openssl dgst -sha256 -binary | openssl base64
curl --cacert ../.runtime/local.crt --silent --show-error --fail --max-time 5 https://127.0.0.1:5173/api/health
```

If the certificate expired, stop both servers, move `local.crt` and `local.key` to a private location, and restart both servers to generate a fresh pair. Keep the private key local.

## Try the protected case

Run `npm run seed` from `frontend/` with the API stopped. Set two distinct **8–256 character** passwords. One command sets up the fare case, licence reviews and the suspension review.

| Account | Demo access | Password variable for unattended setup |
| --- | --- | --- |
| OP-01 | Support, including the assigned C-101 fare dispute | `COPILOT_SUPPORT_PASSWORD` |
| ADM-01 | All Admin grants, including Safety, Compliance and approvals | `COPILOT_ADMIN_PASSWORD` |

Rerunning the seed preserves existing credentials and synthetic evidence. It retires the older extra demo accounts and keeps their historical records. Case assignment and independent approval checks still apply. For normal restarts, skip seeding.

For unattended setup, set both password variables in your private capstone `.env`. If needed, copy [`.env.example`](../.env.example) first. Exported variables take precedence. Blank values allow the interactive prompt. The seed uses these passwords only for missing accounts.

SQLite defaults to `.runtime/copilot.sqlite3`. To use a separate database, set the same absolute `COPILOT_DB_PATH` for the seed and the API. See [API sign-in and session checks](DEVELOPER_REFERENCE.md#api-authentication).

<a name="simulate-a-rider-report"></a>

## Submit a Rider report

While signed out, open **Rider report**. Choose **Fare dispute** for C-101 or **Safety concern** for C-202, then select **Submit report**. The Rider sees a receipt and case reference. OP-01 can also use **Custom** to submit synthetic reports. See the [report API and retry rules](DEVELOPER_REFERENCE.md#simulate-a-rider-report).

<a name="analyse-the-sample-fare-dispute"></a>

## Try the Support views

Run `npm run seed` from `frontend/` to add [sample rows](../data/samples/workbench.json) to an existing demo. See the [database diagrams](ENTITY_RELATIONSHIPS.md) for the relationships behind the tables.

1. Sign in as **OP-01**. In **Workbench → Support cases**, select **C-101** and **Analyse dispute**. Check the ₹100 recommendation, T-101 and policy citations, and the coarse trip map. **Rules only** is expected without a model configured. [Fare walkthrough](DEVELOPER_REFERENCE.md#analyse-the-sample-fare-dispute)
2. In **Copilot chat** below the table, ask “Why was the fare higher?” or “How much can be refunded?”. Ask for the rider’s home address to verify that the request is refused.
3. Select **C-102** in Support for a payment requiring manual review or **C-104** for a fare dispute without a trip reference.
4. Open **Incidents** after [importing v4 development data](DATA_GUIDE.md#import-v4-development-data). Select **Bengaluru** and refresh. A payment incident shows ranked causes. **Check affected riders** requires a backend payment token key. [Payment details setup](DEVELOPER_REFERENCE.md#check-affected-riders)
5. Sign out to check that the Support screens and their data disappear.

## Try the Admin Safety view

Submit the **Safety concern** sample, then sign in as **ADM-01**. Open **Workbench → Safety queue**, filter by **S1** and select **C-202**. Check the receipt, routing deadline and next-15-minutes checklist. **Verify Safety Agent guidance** runs the assigned review. Human acknowledgement stays **Pending** in the read-only queue. [Safety escalation and advisory details](DEVELOPER_REFERENCE.md#try-immediate-safety-escalation)

## API-only demos

| Workflow | How to exercise it |
| --- | --- |
| <a name="try-driver-licence-review"></a>Licence review | Use **ADM-01** and the optional macOS OCR setup. [Licence walkthrough](DEVELOPER_REFERENCE.md#try-driver-licence-review) |
| <a name="try-sensitive-action-approval"></a>Refund and suspension decisions | Propose a refund as **OP-01** and decide as **ADM-01**. A suspension proposed by ADM-01 needs a second authorised Admin, covered by the isolated approval tests. [Approval walkthrough](DEVELOPER_REFERENCE.md#try-sensitive-action-approval) |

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

The second command reproduces a blocked run and a corrected run in a temporary copy. See the [workflow](../../.github/workflows/capstone-smoke.yml) and [evidence index](evidence/index.md).

## Technical reference

| Topic | Details |
| --- | --- |
| <a name="backend-settings"></a><a name="optional-model-assistance"></a>Backend settings and model fallback | [Environment settings](DEVELOPER_REFERENCE.md#backend-settings) · [OpenAI, local SLM and rules-only modes](DEVELOPER_REFERENCE.md#optional-model-assistance) |
| <a name="hybrid-policy-search"></a>Search | [ChromaDB, BM25 and RRF](DEVELOPER_REFERENCE.md#hybrid-policy-search) |
| <a name="reconstruct-an-imported-fare"></a><a name="investigate-a-gps-jump"></a>Fare and GPS evidence | [Imported fares](DEVELOPER_REFERENCE.md#reconstruct-an-imported-fare) · [Fraud handoff](DEVELOPER_REFERENCE.md#investigate-a-gps-jump) |
| <a name="rank-incident-causes-locally"></a><a name="check-affected-riders"></a>Incidents and payments | [Root-cause ranking](DEVELOPER_REFERENCE.md#rank-incident-causes-locally) · [Affected riders](DEVELOPER_REFERENCE.md#check-affected-riders) |
| <a name="data-contracts-and-agent-permissions"></a><a name="shared-read-only-mcp-tools"></a><a name="local-privacy-boundaries"></a>Access and privacy | [Data contracts](DEVELOPER_REFERENCE.md#data-contracts-and-agent-permissions) · [MCP tool permissions](DEVELOPER_REFERENCE.md#shared-read-only-mcp-tools) · [Privacy boundaries](DEVELOPER_REFERENCE.md#local-privacy-boundaries) |
