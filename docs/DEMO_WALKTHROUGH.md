# RideDesk demo walkthrough

Start with the [quick start](../README.md#quick-start) and [sample accounts](reference/API_AND_REGIONS.md#try-the-protected-ticket).

## Prepare the presentation database

From `capstone/`, run this once with the standard demo logins already set up. Choose a fresh output filename for each rehearsal that needs a new starting state.

```sh
PYTHONPATH=backend backend/.venv/bin/python -m scripts.demo.seed_ticket_demo \
  --output .runtime/presentation-demo.sqlite3 --with-incidents
```

It copies the four standard logins from the configured database and seeds 32 Workbench tickets and five Bengaluru incidents in a new file. Keep the frontend running and start the API with the new database from `frontend/` after stopping your previous API process.

```sh
COPILOT_DB_PATH=.runtime/presentation-demo.sqlite3 npm run api
```

Sign in again after switching databases.

| Show | What to open | Expected result |
| --- | --- | --- |
| Cited fare and approval | **OP-01**, **All accessible regions**, **TKT-101**. Select **Analyse dispute** then **Propose refund**. Open **Approvals** as **ADM-01** to approve and execute the simulation. | Indiranagar to Whitefield, a ₹100 recommendation, and a separate approval and execution trail. |
| Conflicting payment evidence | As **OP-01**, compare **TKT-124** and **TKT-125** under **Check payments**. | One failed attempt on TKT-124 and two settlements on TKT-125. |
| Restricted urgent intake | As **R-101**, submit a tripless **Safety concern** with **Immediate danger** set to **Yes**. Use **TKT-202** as the prepared example. | **ADM-01** sees S1 in **Workbench** → **Safety**. **OP-01** cannot open it. |
| Incident correlation | Open **Incidents**, select **Bengaluru**, **All time** and **Payments**. Open a platform alert from the feed and expand **Zone breakdown**. | The shared payment outage has 120 alerts and 2,400 ticket signals across two zones. With the [payment token key configured](reference/INCIDENTS.md#investigate-an-incident), **Check affected riders** shows 1,200 potentially impacted riders, 123 confirmed double-charged riders and ₹49,426 outstanding, including ₹380 for T-301. |

Indiranagar and Whitefield are the stored zone identifiers on the sample trips. Use the [25-ticket profile](reference/WORKBENCH.md#build-the-25-ticket-demo) for the full ticket reference list.

The [presentation fixture check](../tests/operations/test_regions.py) passed for regional incident counts, payment history, standard login and restricted Safety access (PRD FR-01, FR-02, FR-05 and FR-09). Run `backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/operations/test_regions.py -q -W error` from `capstone/`. The browser suite (`npm test` from `frontend/`) passed for trip labels in the report, route view and refund approval (FR-03, FR-08 and FR-09). These checks use isolated SQLite data and offline adapters.

## Use the console

After signing in, use **Dark mode** next to **Sign out** in the top navigation bar. RideDesk starts in dark mode and remembers your choice in this browser across sessions and accounts.

## Try each role

1. Sign in as **R-101**. In **Rider report**, choose **Fare dispute**, enter trip **T-101**, describe the issue and submit. Save the new **Ticket ID**, for example `TKT-001`, then sign out.
2. Sign in as **OP-01** and open **Workbench**. Select the new ticket and click **Analyse dispute** to see the rules-based ₹100 recommendation on the linked sample trip. To inspect just the route, submit a **Route complaint** for the same trip and select **Analyse route** on that ticket. Click the selected row again to collapse its details. Both queues show receipt times in UTC as `DD/MM/YYYY HH:MM:SS`.
3. In the same ticket, click the chat icon in the bottom right and ask **“How much can I refund?”**, then **“Why?”**. The Support Agent explains the recommendation using the ticket's MCP evidence. The sample works offline with rules and keyword search.
4. As **R-101**, submit a **Safety concern** and answer **Immediate danger**, **Incident still happening**, and **Injury reported**. Sign in as **ADM-01** and use the Workbench Ticket ID filter to find the report. Try **TKT-202** for the demo Safety concern. Open the bottom-right chat and ask **“Is this urgent?”**, **“What are the next steps?”**, or **“What’s the status of this report?”**. The chat suggests supported questions when it cannot match what you asked.
5. Sign in as **D-100**. **My trips and earnings** shows each trip with its recorded earnings in the same row. [Driver walkthrough](reference/DRIVER_AND_LICENCES.md#try-the-driver-views)

## Manage tickets and assignments

**Shared chat.** Support coordinates the selected ticket, licence review or incident. The server checks access to that record before dispatching to Safety, Driver Compliance or the Incident Analysis service. For a different workspace, open the relevant record first. GPS investigation uses a separate typed call to Fraud within the same process. Urgent intake goes directly to the restricted queue without chat.

**Safety demo.** Opening a case can show a suggestion. The separate batch action can save classifications. At the defaults, a leading score of 0.60 leaves at most 0.40 for the runner-up, so the 0.15 margin already passes. These scores are uncalibrated. A lower cutoff can make the margin decisive.

Use the category tabs above either Workbench list. On an assigned **Route complaint**, ask the Support Agent **“Did the trip take a detour?”** to see the measured distance and verified baseline with their source. RideDesk chat also answers ticket summary, status and assignment questions for ordinary categories. An authorised Admin can select **Delete ticket** and confirm to remove a ticket from active views while preserving its audit history.

In the Admin Workbench, select **Assigned to me**, **Unassigned** or **Assigned to others** to filter visible tickets within the current category and search results. Select the active button again to clear the assignment filter. To reassign an open ticket, choose an eligible reviewer from the **Assignment** dropdown in its details. The selection saves immediately. [Assignment walkthrough](reference/WORKBENCH.md#change-a-ticket-assignment)

Assigned reviewers see **Rider report** on fare, route, payment and lost-item tickets, with the original statement, report time, trip reference and submitted answers.

## Reply to riders and check policy

Use **Reply to rider** in an assigned Support or Safety ticket. **Generate reply** cites a verified clause when it meets the relevance threshold. A weaker verified match allows a ticket-only draft without a citation. If guidance cannot be verified or no usable model draft returns, write the reply manually. Review the text before sending the single outcome message. [Outcome reply walkthrough](reference/RIDER_REPORTS_AND_SAFETY.md#send-an-outcome-reply)

The [25-ticket demo profile](reference/WORKBENCH.md#build-the-25-ticket-demo) gives the Admin Workbench five examples in each category.

Select **Search policy** in the **Applicable policy** section to find the top matching PDF clause, its citation, relevance score and rank. In hybrid search, the displayed score is cosine similarity and the rank comes from reciprocal rank fusion. Keyword-only search displays keyword coverage and the BM25 rank. The ticket’s verified city and event time determine which policy version can appear. Assigned Safety reviewers can search for the reference clause for the recorded severity.

In **Workbench**, open a **Payment issue** and select **Check payments** to see recorded events for a trip verified when the rider submitted the report. For **Lost item**, the assigned reviewer sees the report and trip reference for manual follow-up. S1 safety details put urgent rider follow-up first. The assigned Safety reviewer sees the rider’s statement and answers inline, the applicable local policy, and the suspension proposal action when a verified driver review is available.

## Review licences, approvals and audit events

Open **Licence reviews** as ADM-01 and select a review to compare expiry and OCR findings. Select **Reveal licence** to briefly inspect the available images. Use **Approve** or **Reject** at the bottom of the panel to record the decision. Approval requires passing checks. Propose a refund as OP-01 and switch to ADM-01 to review it under **Approvals**. [Licence walkthrough](reference/DRIVER_AND_LICENCES.md#try-driver-licence-review)

Open **Audit** as ADM-01 and select **View trace** on a **TKT-101** event to follow analysis and approval. [Audit walkthrough](reference/ACCESS_AND_AUDIT.md#review-the-audit-trail)

Support checks the assigned trip, reconciles settlement and earlier credits, and calculates the recommendation from the verified route and fare policy. Fraud reviews unexplained GPS jumps. Refunds go through independent approval and an idempotent simulated execution. [Fare-dispute walkthrough](reference/FARE_AND_GPS.md#reconstruct-an-imported-fare)

## Follow up on safety reports

In **Safety details**, riders can report whether they are somewhere safe and select the incident type. **Follow up on this safety ticket** carries the ID from the receipt into a new follow-up. Riders can also enter an earlier ID through **Follow up on a previous safety ticket**. The backend verifies ownership before linking and keeps current danger eligible for urgent routing. [Safety intake checks](evidence/tasks/RHC-029-ai-quality-evaluation/README.md#structured-rider-intake)

Reports describing an obstructed exit can trigger immediate S1 routing even when trip evidence indicates completion. For a concerning-driving report, Rider intake can use an owned trip’s verified drop-off to confirm completion. [Safety severity replay](evidence/tasks/RHC-029-ai-quality-evaluation/README.md#safety-severity-follow-up)
