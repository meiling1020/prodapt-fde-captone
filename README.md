# RideDesk · Ride-hailing support and safety copilot

RideDesk is a copilot for ride-hailing operations teams. It helps agents investigate unexpected charges, respond to safety concerns and review driver documents.

For a fare dispute, the copilot compares the planned route with GPS evidence, checks the fare breakdown and cites the policy behind its recommendation. If the evidence is incomplete, it asks for human review. For immediate danger, safety rules send the report directly to a restricted queue, even without a linked trip or an available language model.

The local prototype runs a React console and a FastAPI backend with SQLite. It includes synthetic accounts, trips and tickets, so you can try the core workflows without API keys or dataset downloads. New [ticket IDs](docs/DATA_GUIDE.md) use `TKT-` followed by 3–5 digits. Refunds and temporary driver suspensions are simulated and require independent approval.

## Quick start

Install Python 3.11+, uv, Node.js 24 or 26, npm and OpenSSL. Open two terminals in `capstone/`.

**Terminal 1 · Set up the demo and start the API**

```sh
uv sync --project backend --locked --extra ocr
cd frontend
npm ci --no-audit --no-fund
npm run seed
npm run seed:policies
npm run api
```

When prompted, choose a distinct password of 8–256 characters for each of the four [primary demo accounts](docs/reference/API_AND_REGIONS.md#try-the-protected-ticket). The seed generates passwords for the additional reviewers and prints the path to their private login file. On later starts, run only `npm run api` from `frontend/` in this terminal.

`npm run seed:policies` prepares hybrid search for the bundled policy PDFs. The first run needs internet access if MiniLM is missing. Run it again after switching to another demo database or updating the PDFs. [Policy setup](data/samples/policy-rag/README.md#load-the-corpus)

Optional Pinecone indexes serve bundled policy PDFs and eligible tickets within a selected incident. SQLite provides local vector search and BM25 remains available when vectors are unavailable. General historical support-case search is pending under [FR-07](docs/PRD.md#fr-07-implementation-status). [Index configuration and verification](docs/evidence/tasks/RHC-015-hybrid-policy-retrieval-and-citations/operational-vectors.md)

**Terminal 2 · Start the web app**

```sh
cd frontend
npm run dev
```

Open [RideDesk](https://127.0.0.1:5173/). The sign-in card displays the framed [route illustration](frontend/public/route.svg) beside the account fields on desktop and above them on narrow screens. If your browser shows a warning, [verify the local certificate](docs/reference/API_AND_REGIONS.md#run-the-react-console).

After [loading the five synthetic exercises](docs/reference/INCIDENTS.md#investigate-an-incident), sign in as **OP-01** or **ADM-01** and open **Incidents**. Filter **Alerts and news** in the left third of the board. Choose **Group incidents** to reveal the review panel. Then select a signal to inspect its linked incident or open it in chat. On narrow screens, analysis appears below the feed. Use **Region** next to the RideDesk logo to switch between Bengaluru and [NYC development data](docs/DATA_GUIDE.md#import-development-data).

For a shorter walkthrough, try the [three Bengaluru review cases](docs/reference/INCIDENTS.md#three-bengaluru-review-cases).

Select **Analyse incident** on a verified incident to compare symptoms with other tickets and earlier incidents. The [analysis panel](docs/reference/INCIDENTS.md#hybrid-incident-analysis) summarises alert and ticket counts, common symptoms and the possible cause. When available, OpenAI or the local model writes an interpretation and a recommended check alongside the supporting alert and ticket counts. Expand **Other possible causes** to compare the evidence. Suggestions leave verified membership and payment checks unchanged.

To try alert ingestion over HTTP, [run the sample platform API](docs/reference/INCIDENTS.md#pull-incident-feeds). The demo seed also loads five [synthetic news reports](data/samples/incident_news.json) for Bengaluru and NYC. Set **Source** to **News** to browse them. Select **Matched tickets**, expand a symptom group and click a **TKT** number to open that ticket in Workbench. For an older database, run the [incident ticket migration](docs/reference/INCIDENTS.md#workbench-ticket-migration). **Platform alerts** shows the feed title for each alert. **News** opens a publication timeline.

Admins with Support and city access can ask RideDesk to **assign all these tickets to me** or **assign all these tickets to OP-01**. Review the selected incident, recipient and transfer count before choosing **Confirm assignment**.

Choose **Group incidents** to have the configured model suggest groups of related alerts and news, with counts of matched tickets. Grouping checks both sources across pages using region, service, signal time and zone. **Source** filters the visible list. The first suggestion opens under **Grouped incident**. Use **Review group** to select another. If only rule-based links are available, choose **Retry AI grouping** to try again with the same filters. [See the incident grouping diagram and model setup](docs/reference/INCIDENTS.md#group-incidents-with-a-model).

For the Bengaluru payment outage, select **Check affected riders** to see 1,200 potentially impacted riders, 123 confirmed double-charged riders and ₹49,426 outstanding in the expanded synthetic exercise. [Reload the incident exercise](docs/reference/INCIDENTS.md#investigate-an-incident) to upgrade an older local demo.

To add Bengaluru Workbench tickets after loading the incident exercises, run this from the capstone directory.

```sh
PYTHONPATH=backend backend/.venv/bin/python -m scripts.demo.seed_bengaluru_tickets
```

Select **Bengaluru** in the header and refresh the Workbench. TKT-601 through TKT-604 cover payment and lost-item reports. TKT-605 through TKT-607 follow normal Safety routing. Running the command again preserves assignments and skips existing examples.

RideDesk shows Bengaluru time (IST) by default, including **All accessible regions** and **Unassigned / local**. Select **NYC** for New York time (ET), which follows daylight saving. Timestamps show the UTC offset for the event date, such as (UTC+05:30) in Bengaluru or (UTC-04:00) and (UTC-05:00) in New York. Workbench and Audit date filters use the displayed calendar day.

In **Audit**, filter events by local date, tab, source, actor, event name, outcome or ticket ID. Choose a value from the **Outcome** dropdown or select **All outcomes** to remove that restriction. The filters and actions share one row. On a narrow screen, scroll the row sideways to reach **Apply filters** and **Clear filters**. Open a ticket trace to follow it across tabs. Choose **Licence reviews** in the **Tab** filter to find licence OCR events. As an audit-authorised Admin, open **Metrics** for the Grafana management overview. Expand **Safety SLA** in Grafana for measured latency by severity.

For a walkthrough with recent incidents, Safety deadlines and verified simulated refunds, [replay a synthetic operating day](docs/MONITORING.md#replay-a-synthetic-operating-day) in the local demo database.

For unreliable GPS evidence, the Workbench explains [isolated spikes and separate jumps](docs/reference/FARE_AND_GPS.md#investigate-a-gps-jump). A reviewer must assess the route before any distance-based refund.

See the [release notes and risks](docs/release.md) and [quality checks](docs/evidence/tasks/RHC-029-ai-quality-evaluation/README.md#release-decision) for evaluation inputs, thresholds and outstanding evidence.

The Safety gate requires at least 54 correct classifications across 60 human-labelled cases. All 14 S1 cases and all 25 archived S1 cases must reach the restricted queue within 60 seconds. The independent study is optional.

The [AI guardrails](docs/AI_GUARDRAILS.md) explain what each model receives and when a reviewer must write the reply manually.

In **Workbench → Safety**, the assigned Safety Admin can classify a report or change its severity. Select **Reclassify all review severity** beside **Refresh queue** to run the intake rules and trained local severity model on all accessible Safety tickets with no severity in the selected region, across all pages and list filters. Existing S1–S4 decisions are skipped. Clear rule matches take priority. Otherwise the model must meet both the confidence and runner-up margin thresholds. Inconclusive reports stay in **Review**. To classify one assigned report manually, select **Reclassify severity** to open the editor. Choose S1–S4 and a decision reason, then select **Save severity**. [Acknowledgement](docs/reference/RIDER_REPORTS_AND_SAFETY.md#try-the-admin-safety-view) remains a separate step.

For demo cases marked **Demo data**, the Safety panel shows simulated answers for missing fields and a snapshot of trip and prior receipt checks. The batch uses those answers and rechecks the linked evidence. Original rider submissions and existing severity decisions are preserved.

The optional [Safety severity suggestion](docs/reference/RIDER_REPORTS_AND_SAFETY.md#enable-local-safety-severity-suggestions) gives the assigned reviewer a second opinion on cases awaiting classification.

## Try the demo

For a presentation or rehearsal, use the [presentation database and walkthrough](docs/DEMO_WALKTHROUGH.md#prepare-the-presentation-database). It includes 32 curated Workbench tickets, five Bengaluru incidents and the standard demo logins. The [operations rehearsal](docs/MONITORING.md) uses standard numbered ticket IDs in Approvals and Workbench.

Support tickets show the report time, submitted category and trip reference. Safety questions appear only in Safety ticket details.

Start with a fare dispute, then switch accounts to see how the same case looks to a reviewer. Use the passwords you chose during setup.

| Role | Account | What to try |
| --- | --- | --- |
| Support | `OP-01` | Open **Workbench**, select **TKT-101** and choose **Analyse dispute**. Inspect the route and cited policy behind the ₹100 refund recommendation. |
| Admin | `ADM-01` | Review a proposed refund in **Approvals**, or open **TKT-302** in **Workbench** to see the Safety review and suspension workflow. |
| Rider | `R-101` | Submit a fare dispute for trip **T-101**. Save the ticket ID from the receipt so you can find it in Support. |
| Driver | `D-100` | Open **My trips and earnings** to see the signed-in driver’s trips and the earnings recorded for each one. |

In [Ticket replies](docs/reference/RIDER_REPORTS_AND_SAFETY.md#send-an-outcome-reply), riders can select **Resolved** or **Not resolved**. Reopening requires a comment. The assigned reviewer can read the latest and earlier comments in Workbench and send a follow-up reply.

In **Rider report**, the assigned Safety reviewer with phone access can select **Reveal phone** for **TKT-202**, the demo report with a synthetic contact. Other reports show “No phone number on file” when the contact is missing.

Support and Admin share the Workbench layout, category tabs and column filters. Support opens on **Assigned to me**. Its badge counts your tickets matching the region, category and column filters, even while you browse another assignment queue. Select **Unassigned** to see open or in-review Support tickets without an owner in the selected region. Clear the active assignment shortcut to browse both queues together.

Select an unassigned ticket and choose **Assign to me** in the details pane to open it under **Assigned to me**. Before assignment, only queue metadata is visible. Safety reports stay in the restricted queue. If another agent claims the ticket first, it disappears from the available list. Ticket IDs are read-only in the details header.

To follow the refund through approval, choose **Propose refund** on the analysed ticket as **OP-01**, then sign in as **ADM-01**.

In **Approvals**, select a ticket to review the trip, calculation, policy and action history. Ask **Should I approve?** in chat to check the selected proposal’s status and review guidance. Chat reads the current approval details and cannot make a decision. Available actions appear at the bottom of the details. Only a different Admin with the required grant can **Approve** or **Reject** a proposal. The requester can **Withdraw** it while it is pending.

In **Licence reviews**, set **Region** to **Unassigned / local** or **All accessible regions** to see your assigned reviews. Licence reviews have no city association. Choose **Refresh reviews** to reload the queue or retry after a loading error. Refreshing closes the open review.

## Explore further

The [documentation index](docs/README.md) includes the project structure, design diagrams and delivery plan. These guides cover the most common next steps.

| Guide | What it covers |
| --- | --- |
| [Demo walkthrough](docs/DEMO_WALKTHROUGH.md) | Follow a rider report through investigation, reviewer decisions and the audit trail. |
| [Developer guide](docs/DEVELOPER_GUIDE.md) | Find setup, walkthroughs, API details and checks by feature. |
| [Data guide](docs/DATA_GUIDE.md#schema-extensions) | Review schema extensions and learn how to generate and import the larger operations dataset. |
| [Architecture](docs/ARCHITECTURES.md) | See how the four agents share evidence, how access is restricted and how the production design differs from the prototype. |
| [Verification evidence](docs/evidence/index.md) | Check measured results, known limitations and outstanding release blockers. |

## Optional LangSmith monitoring

Set `LANGSMITH_MONITORING=true` in the capstone `.env` alongside
`LANGSMITH_API_KEY`, `LANGSMITH_ENDPOINT` and `LANGSMITH_WORKSPACE_ID`.
Restart the backend. Leave automatic tracing off. To disable exports, set
the flag to `false` and restart.

Run a synthetic fare investigation and open the LangSmith project
`ridedesk-agents` (override with `LANGSMITH_PROJECT`). Look for
`ridedesk.support` and, if GPS investigation ran, `ridedesk.fraud`.
Other runs are `ridedesk.compliance`, `ridedesk.safety.screen` and
`ridedesk.safety.review`. Direct emergency routing stays independent.

Compare durations and failure counts per workflow. Following the Day 32 agent trace exercise, open a
workflow and expand its child runs. For example, expand
`investigate_gps` to see the Fraud workflow and its GPS checks.
Filter by the `langgraph` tag and use the `component` metadata
(`workflow` or `node`) to compare like runs. Parent durations include
their children. A failure means an exception escaped the graph. A completed
run may still recommend human review. These summaries omit graph state,
prompts, identifiers from the application and exception details. Background
exports can be dropped on overload or outage. Use local Audit for case history.

### Evaluate the Support-to-Fraud handoff

From `capstone/`, run the [Day 32 golden set](scripts/evaluation/evaluate_handoff.py) offline.

```sh
PYTHONPATH=backend backend/.venv/bin/python -m scripts.evaluation.evaluate_handoff
```

The command checks decisions and ordered tool calls using synthetic tools.
It exits unsuccessfully on any mismatch. Add `--publish` only when you intend
to create or reuse the LangSmith dataset `ridedesk-handoff-v1` and upload an
experiment. This uses the configured workspace independently of operational
monitoring. See the [evaluation notes](docs/reference/FARE_AND_GPS.md#handoff-golden-set).

### Safety workload

New Safety reports and escalations go to the active Safety admin with the fewest open and in-review Safety tickets. Verified follow-ups stay with the original reviewer while eligible. With no eligible reviewer, the report still enters the restricted queue for claiming. Replaying a report preserves its assignment.

`npm run seed` provisions eight Admins and eight Support Agents. **ADM-01** has the full demo grants. **ADM-04** through **ADM-10** are Safety-only reviewers. **OP-01** and **OP-03** through **OP-09** handle Support tickets. The seed randomly assigns new Workbench samples among eligible reviewers with the lightest workload and keeps linked Safety follow-ups together. **TKT-101** and **TKT-302** start with their walkthrough accounts. Rerunning the seed preserves existing assignments.

### Assign a ticket at random

The Support and Admin Workbench ticket lists show 50 matching tickets per page. Use **Next** and **Previous** to move between pages. Changing a filter returns to the first page.

The Admin Workbench lists S1 through S4 in order, followed by Safety tickets awaiting review and then Support tickets. Within each severity, tickets retain their queue order.

In the Admin Workbench, open a ticket and select **Assign randomly** beside the **Assignment** dropdown. This immediately transfers that ticket to an eligible reviewer other than you or the current assignee. The button is disabled if nobody else qualifies. Use the dropdown to choose a specific reviewer. To check policy, select **Search policy** beside the applicable policy heading.

### Ask about an assigned ticket

Choose **Enlarge chat** immediately left of the close button. **Restore chat size**
or Escape returns to the compact panel without losing your draft or conversation.

On an assigned fare dispute, try “Could someone have manipulated the GPS?” Support asks Fraud to check the route summary and GPS consistency. **Support → Fraud** confirms the specialist ran. A consistent trace cannot rule out other kinds of fraud.

On a fare dispute, “Should I approve refund?” checks the current evidence.
The answer may recommend an amount or request manual review. Only an
independent authorized reviewer can approve a proposal in **Approvals**.

[RideDesk](docs/ARCHITECTURES.md#ridedesk-support-agent) is the Support Agent. It coordinates specialist reviews. Choose from up to three suggested questions or ask about the selected ticket, Safety report, licence review or grouped incident in your own words. Try “Did the driver take a longer path?” or “Do the two documents agree?” The RideDesk header shows the agent beside the selected record. It starts with Support and shows the specialist that handled the latest reply. **Support → Fraud** appears only when Fraud runs a GPS or payment review. On an assigned Payment ticket, ask “Is this a fraud?” to check settlement and correction activity. Without a verified trip, Fraud explains what evidence is missing. It does not establish fraud. When a question needs another record, open that record first. Switching selections clears the conversation. Pages without a selected record provide local guidance.

On a fare dispute, try “Could you explain the recommended refund amount?”
or “Why was this ride so expensive?” On an assigned Safety report, try
“Why was this classified as S1?” or “Has anyone reviewed the case yet?”
Safety uses the recorded severity even if the question names a different level.

Try “Can the rider get money back?” followed by “How did you arrive at
that figure?” The chat keeps the last recognized topic for the open ticket.
When the question is unclear, the assistant asks for clarification.
Expand **Available MCP tools** to see authorized checks. Selecting one
drafts a question. Press **Send** to request it. Chat cannot issue refunds,
change assignments or disclose restricted originals.

### Shared model settings

Set these once in the private capstone `.env` and restart the API. Chat intent,
fare disputes, safety assistance, reply drafts, incident analysis and incident
grouping share this pair. Leave both blank to disable generative calls.

```dotenv
OPENAI_MODEL=gpt-6-luna
LOCAL_SLM_MODEL=qwen2.5:1.5b
```

In **Reply to rider**, choose **Generate reply** for a short explanation and a concrete next step. A verified refund replaces the review explanation with a credit confirmation. The privacy reminder and draft source appear on separate lines outside the message. Review the wording before selecting **Send reply**. [Prompt examples and test evidence](docs/evidence/tasks/RHC-023-support-workbench-and-incident-board/README.md#rider-reply-prompt-and-next-steps)

Every generated rider draft uses a [privacy-filtered ticket summary](docs/reference/POLICY_SEARCH.md#relevance-for-generated-replies). Set `TOP_K=3` and `THRESHOLD=0.7` in the capstone `.env` and restart the API to tune [ranked retrieval, policy relevance and incident clustering](docs/reference/BACKEND_AND_MODELS.md#backend-settings). Lower-scoring matches stay visible for review. The draft omits the policy and its citation.

Safety suggestions use separate settings in the capstone `.env`. Set `SAFETY_THRESHOLD=0.6` for the leading score and `SAFETY_MARGIN=0.15` for its minimum lead over the runner-up. Restart the API after changes. Emergency routing stays independent. [Safety threshold comparison](docs/evidence/tasks/RHC-018-safety-triage-and-deadlines/README.md#safety-threshold-comparison)

Rider drafts and incident grouping use the configured primary model. Temporary outages can trigger local fallback. A rejected request or invalid output stops generation.

OpenAI requires `OPENAI_API_KEY`, a positive budget and a token rate.
Chat intent has its own allowance. With the [Day 22 checkpoint and training environment](docs/reference/BACKEND_AND_MODELS.md#run-the-local-qwen-model) installed, `npm run api` starts Qwen automatically. Allow a few seconds for port 8767 to become ready before trying offline drafts. See the [model settings](docs/reference/BACKEND_AND_MODELS.md#optional-model-assistance)
for spending limits and fallback behaviour.

See [chat safeguards and verification](docs/AI_GUARDRAILS.md#chat-intent-routing).

For ordinary Support tickets, try “Who is handling this case?”, “Any updates?”
or “Give me a quick summary.” The summary uses the recorded title and status.
Admins viewing another operator’s ticket can check those fields and the assignee.

On an assigned payment ticket, “What is the ticket status?” checks the case
and “What is the payment status?” checks the latest recorded event for the
verified trip. For a payment or lost-item ticket, ask “What are the next steps?”
to read the applicable policy clause when available.

### Try ten assigned chat tickets

After standard demo setup, run `PYTHONPATH=backend backend/.venv/bin/python -m scripts.demo.seed_chat_tickets` from capstone.
Refresh Workbench. As ADM-01, select **Assigned to me** and filter by ticket ID.
The [chat walkthrough](docs/CHAT_TICKETS.md) lists questions for both reviewers.

Ask “What should I do?” on an assigned fare dispute to get the next step
from the current evidence. TKT-122 in the 25-ticket demo needs manual GPS
review. TKT-501 in the chat walkthrough supports a refund proposal. Chat
does not submit or approve it.
