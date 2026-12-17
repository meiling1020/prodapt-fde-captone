# Support Workbench and demo tickets

[Developer index](../DEVELOPER_GUIDE.md)

Run commands from the capstone directory unless specified.

## Try the Support views

If an older demo is missing tickets, stop the API and rerun the seed to load the [sample rows](../../data/samples/workbench.json).

### Build the 25-ticket demo

From `capstone/`, build a fresh database using an existing local database as the source of the standard demo logins. Choose an unused output filename on each run.

```sh
PYTHONPATH=backend backend/.venv/bin/python scripts/demo/seed_ticket_demo.py \
  --source .runtime/copilot.sqlite3 --output .runtime/demo-tickets-25.sqlite3
```

Set `COPILOT_DB_PATH=.runtime/demo-tickets-25.sqlite3` in the capstone `.env`, restart the API and sign in again. **ADM-01** can see all 25 tickets in **Workbench**. Use **OP-01** for the Support cases, including the refund proposal, and **R-101** to view sent replies. The source database retains its original tickets, pending actions and history. To return to it, set `COPILOT_DB_PATH=.runtime/copilot.sqlite3` and restart the API.

Add `--with-incidents` to include the five Bengaluru incident exercises and seven associated Workbench tickets in a single [presentation setup](../DEMO_WALKTHROUGH.md#prepare-the-presentation-database).

After setting `COPILOT_DB_PATH` to the demo database, run this from `frontend/` to provision MiniLM and build that database's local SQLite policy index.

```sh
npm run seed:policies
```

[Optional Pinecone setup and SQLite fallback](../../data/samples/policy-rag/README.md#load-the-corpus).

| Category | Ticket IDs | Demo highlights |
| --- | --- | --- |
| Fare dispute | TKT-101, TKT-104, TKT-111, TKT-121, TKT-122 | As OP-01, TKT-101 recommends a ₹100 refund and TKT-121 shows no refund due. As ADM-01, TKT-122 shows manual review because GPS coverage is sparse. |
| Payment issue | TKT-102, TKT-112, TKT-123, TKT-124, TKT-125 | TKT-112 shows pending. TKT-123 shows a settlement and correction. TKT-124 shows a failed attempt. TKT-125 shows two settlements. |
| Lost item | TKT-103, TKT-113, TKT-126, TKT-127, TKT-128 | TKT-126 has a verified trip and supports an end-to-end reply to R-101. TKT-128 demonstrates manual follow-up for a missing trip. |
| Route complaint | TKT-105, TKT-114, TKT-129, TKT-130, TKT-131 | TKT-129 matches the baseline, TKT-130 has sparse GPS and TKT-131 shows a detour. |
| Safety | TKT-202, TKT-302, TKT-204, TKT-205, TKT-206 | These cover S1, S2, S3, S4 and awaiting review respectively. TKT-202 has urgent follow-up and an auditable contact reveal. TKT-302 supports a suspension proposal. TKT-206 supports an end-to-end reply to R-101. |

In the Admin Workbench, **ADM-01** can look up the assignee for each of the four reports with synthetic trips. Sign in as that reviewer or use the **Assignment** control to assign the report to yourself. Expand the ticket to see pickup and drop-off zones and times in **Trip details**.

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

## Verify the Support workflows

1. Open **Workbench** and select **TKT-101** under **Ticket ID**. Check the ₹100 recommendation, T-101, policy citations and coarse trip map. Expect **Rules only** without a model. [Fare walkthrough](FARE_AND_GPS.md#analyse-the-sample-fare-dispute)
2. Open the bottom-right RideDesk chat. Ask a fare question, then ask for the rider's home address and check that it is refused.
3. As **R-101**, submit a **Payment issue** with **T-101**. Return as **OP-01**, open the new ticket and select **Check payments** to see the recorded settlement and correction. **TKT-102** exercises the missing verified trip state. Open **TKT-103** for lost-item follow-up or **TKT-104** for a fare dispute without a trip reference.
4. After [importing development data](../DATA_GUIDE.md#import-development-data), open **Incidents** and select **NYC**. The five exercises include payment, map, pricing, GPS and fare-rule incidents.
