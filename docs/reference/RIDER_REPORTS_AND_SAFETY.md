# Rider reports, replies and Safety

[Developer index](../DEVELOPER_GUIDE.md)

Run commands from the capstone directory unless specified.

## Submit a Rider report

Sign in as **R-101**, open **Rider report**, and enter the issue details. Select **Safety concern** to show **Safety details**, with **Yes**, **No** and **Unknown** for each of the three questions. The receipt shows the ID saved in SQLite as `tickets.id`, for example `TKT-001`. Use the ID in the Support Workbench for an ordinary report. For a safety report, sign in as an authorised Safety Admin, open **Workbench**, and paste the ID into the Ticket ID column filter. Set Severity to **All** or **Review** to include reports awaiting classification. See the [report API and retry rules](#simulate-a-rider-report).

### Send an outcome reply

![The assigned reviewer can generate a policy-backed draft or write manually, then review and send one reply that the signed-in Rider can read.](../images/rider-outcome-reply.svg)

1. Submit a report as **R-101** and copy the ticket ID from the receipt.
2. Sign in as the assigned reviewer and open the ticket in **Workbench**. For a new ordinary report use **OP-01**. For a Safety report use the assigned Safety Admin.
3. Under **Reply to rider**, select **Generate reply** or type your own **Outcome message**. If a new draft replaces existing text, select **Undo generation** before editing to restore it. Review the message, then select **Send reply** once the outcome is ready. Each review round accepts one reply. If confirmation is interrupted, retry the same text to recover the existing receipt.
4. Sign back in as **R-101** and open **Ticket replies** below the report form. The outcome appears under its ticket ID. Select **Refresh replies** to check for updates.
5. Choose **Resolved** to close the ticket. If the issue continues, select **Not resolved**, explain what still needs attention and select **Reopen ticket**. Selecting **Cancel** leaves the ticket unchanged.
6. Refresh Workbench and open the ticket as the assigned reviewer. **Rider comments** shows the latest comment first, followed by earlier comments. Expand **Previous reply** to see which message each comment addresses. Send a new outcome when ready.

Comments stay in restricted storage and are excluded from model prompts and audit text. The intake rules check comments for new safety risks before reopening. A new safety concern moves an ordinary ticket to the restricted Safety queue.

Sending records a simulated in-app notification. Refunds and suspensions follow their own approval workflow. See the [local Qwen setup](BACKEND_AND_MODELS.md#run-the-local-qwen-model) to enable local drafting.

**Generate reply** runs the same policy lookup as **Search policy**. The draft includes guidance and a citation only when the top verified clause [meets the relevance threshold](POLICY_SEARCH.md#relevance-for-generated-replies). Otherwise a low-scoring match stays available for manual review and the draft uses the ticket summary alone. OpenAI and the local SLM use that guidance and reviewed style cues from the [local Bitext dataset](../DATA_GUIDE.md#generate-the-local-dataset). The [AI guardrails](../AI_GUARDRAILS.md) restrict model output to IDs for an opening and a specific next step. For a verified credit the application substitutes a refund confirmation and a reminder to check the original payment method. When a verified policy or model draft is unavailable, the reviewer can write a reply manually.

If the reply panel says the running API needs an update, restart the local API with `npm run api` from `frontend/`, then select **Retry**. Startup creates the reply table in the configured database.

## Try the Admin Safety view

To classify an assigned ticket, select **Review** in the severity filter. Open the report and choose **Safety severity** under **Classify report**. For an existing level use **Edit severity**. Choose a decision reason and select **Save severity**. The Workbench clears the severity filter to keep the edited ticket visible. S1 takes immediate priority. Use **Acknowledge** separately.

Only the assigned Admin with the Safety grant can save a decision. Claim an unassigned ticket first. If another reviewer or tab changed the record, refresh the queue before retrying. The Audit event records the actor, time, previous and new levels and the selected reason. Grafana shows the new distribution on its next refresh. The original S1 receipt measurement stays tied to intake.

- Submit the **TKT-202** Safety concern fixture through the Support API. The assigned Safety Admin can open it from the **Safety** tab next to **All tickets** in **Workbench**. If an older TKT-202 shows **Fare dispute** as its submitted category, stop the API and run `npm run seed` from `frontend/` to correct the matching demo record.
- On S1 tickets, start with **Urgent rider follow-up** above **Response timeline**. Use **Claim report** when a report has no eligible owner. Use **Acknowledge** to record the human response separately from receipt.
- In **Rider report**, read the statement and compare the rider’s category and answers with the routed severity. The statement appears inline for the assigned Safety reviewer, and RideDesk records the access when the ticket opens. Select **Search policy** under **Applicable safety policy** to retrieve the rule for the ticket’s severity. RideDesk shows the local reference when the search is unavailable or finds no match.
- A clear request about an earlier Safety ticket can route as S4 without a ticket number. The reviewer confirms the prior ticket with the rider. RideDesk links a supplied reference only after verifying the rider owns the prior Safety ticket.
- **Propose temporary suspension** appears in **Driver review** when the current reviewer owns the ticket and a documented driver review exists. TKT-302 is the demo for this action. TKT-202 shows the urgent rider workflow.
- Open the bottom-right RideDesk chat on an assigned ticket to ask about urgency, next steps or acknowledgement. On TKT-202, an assigned Admin with phone unmask permission can also select **Verify contact** and reveal the synthetic phone briefly. [Safety walkthrough](#try-immediate-safety-escalation)

### Enable local Safety severity suggestions

Provision MiniLM using the [local retrieval setup](../../data/samples/policy-rag/README.md#load-the-corpus) and [train the advisory artifact](../evidence/tasks/RHC-029-ai-quality-evaluation/README.md#local-reviewer-rollout--16-december-2026). Install the numeric export at `.runtime/safety-hybrid/forest.npz`. The API picks it up on the next eligible ticket request. Keep the training snapshots and generated model in the ignored `.runtime` directory.

Open an assigned Safety ticket marked **Awaiting classification**. A local result with confidence at least `SAFETY_THRESHOLD` (default 0.60) and a lead of at least `SAFETY_MARGIN` (default 0.15) over the runner-up appears as **Model suggestion** with a severity. When no suggestion is available, the reviewer continues with the original evidence and queue guidance. Intake rules set the initial classification and routing deadline. Opening a report never changes priority. The separate **Reclassify all review severity** action runs `POST /safety/reclassify-review` for accessible unclassified tickets in the selected region, including advisory flags. It skips existing S1–S4 decisions. Intake rules take priority, then the same local thresholds govern automatic updates. Uncertain or unavailable predictions leave unresolved tickets in Review. The batch rechecks the evidence and access before saving and audits each change. It preserves the original receipt, routing deadline and acknowledgement.

## Simulate a Rider report

Use synthetic data only. Start the [seeded HTTPS service](API_AND_REGIONS.md#run-the-react-console), sign in as R-101 and submit **Rider report**. In an API client, sign in as R-101 and send the [sample report fields](../USER_JOURNEYS_AND_DATA.md#report-a-longer-route-and-higher-fare) to `POST /reports` with `X-Copilot-Request: 1`. The session supplies `rider_id`. The server links a trip only when its published record belongs to that Rider. Unverified references stay unlinked for follow-up.

Sign in as OP-01 to replay the historical fixtures through the same endpoint.

```json
{"fixture":"TKT-101"}
```

- Expect ticket TKT-101 and a receipt message. A receipt grants no ticket access.
- Replay TKT-101 or TKT-202 by fixture ID or exact form content to reuse the ticket and audit event.

Each custom submission normally creates a new ticket. To retry safely, send a fresh UUID in the `Idempotency-Key` header on the first request and reuse that UUID with the same account and report content. Changing a keyed custom report returns 409 when its stored details differ. Use these fields.

- Supply an optional `trip_id` beginning with `T-`. The suffix allows 1–48 letters, digits, underscores or hyphens. The authenticated Support API also accepts operator submissions with an explicit synthetic `rider_id` beginning with `R-`.
- Choose `type` from `fare_dispute`, `route`, `lost_item`, `payment` or `safety`. Include a `description` of 1–2,000 characters and a timezone-aware `reported_at` timestamp.
- The API accepts optional `immediate_danger`, `ongoing`, `injury`, `safe_now` and `new_safety_concern` flags in `safety_indicators`. Use true, false or null. `incident_kind` accepts `physical_harm`, `threat`, `unsafe_driving`, `other` or null. Omitted answers stay unknown.

- Ordinary rider submissions are assigned to OP-01. The assigned reviewer sees **Rider report** on fare, route, payment and lost-item tickets. `GET /tickets/{ticket_id}/report` returns the statement, report time, submitted category, optional trip reference and recorded safety indicators. A verified trip link also returns pickup and drop-off times and approved coarse zones. Safety indicators or recognised danger phrases can route a ticket to restricted Safety review regardless of submitted category.
- Opening an assigned Safety ticket loads the submitted category, time and answers from `GET /safety/{ticket_id}/report` and the inline statement from `POST /review/{ticket_id}/reveal` with field `statement` and purpose `review_safety_report`. The server verifies assignment and the Safety grant and audits statement access. The original text stays out of the queue, model, search and activity feed payloads. The queue supplies a deterministic policy summary by recorded severity.
- **Check payments** calls `GET /tickets/{ticket_id}/payments`. It requires Support access, current assignment and a payment ticket. The rider-submitted intake stores the verified trip link in the same transaction as the report. The read rechecks trip ownership and returns at most 20 published events with status, amount, currency and time. Older reports and operator fixtures without a verified link show manual review. The payment view is read-only.
- Intake assigns restricted reports to an eligible Safety Admin with the fewest open or in-review Safety tickets. A verified follow-up stays with the prior assignee while they remain eligible. When no eligible reviewer exists, intake leaves the report unassigned and logs a coverage alert.
- A storage failure returns 503. Retry with the same fixture or idempotency key after storage recovers.

## Try immediate safety escalation

![Deterministic triage routes S1 reports to the restricted queue, including reports without a trip. Optional advisory screening runs after intake and human acknowledgement is separate.](../images/rider-safety-routing.svg)

1. Sign in as OP-01 and submit `{"fixture":"TKT-202"}` to `POST /reports` using the HTTPS setup and request header above. Repeat the request. Both responses contain only a receipt.
2. Sign in as the assigned Safety Admin and call `GET /safety`. Find one TKT-202 entry with S1 severity, a missing-trip flag and a deadline 60 seconds after server validation. The checklist is local. Opening the queue leaves `human_acknowledged_at` empty.
3. Sign in as OP-01. The queue returns 403 and `GET /tickets/TKT-202` returns 404. Active Admins with the safety-team grant can see and claim queue entries that are unassigned or whose assignee is ineligible. An entry with an eligible assignee is visible only to that assignee.

The demo treats an immediate-danger answer, recognised urgent language such as being unable to exit, or an ongoing incident with injury as S1. These are provisional rules. Explicit past and resolved serious incidents can be S2. Concerning driving on a completed trip can be S3. A follow-up with no new risk requires a verified prior safety ticket for S4. Ambiguous safety concerns stay restricted for prompt review with severity unset.

Use `POST /safety/{ticket_id}/severity` with `severity` (S1–S4), `expected_severity` (nullable), `expected_version` from the queue's `severity_version`, and a reason code (`report_review`, `rider_update`, `new_evidence` or `classification_correction`). A stale decision returns 409. The same transaction updates the current queue priority and appends a `safety_severity_changes` record. The original rule reason, intake timestamps, routing deadline and acknowledgement remain intact. The review target follows the current level using the original validation time.

For an assigned case with severity unset and routing reason `needs_review`, the Workbench reads `GET /safety/{ticket_id}/severity-suggestion`. The optional local classifier uses allowlisted report words, structured indicators and verified trip or follow-up context to suggest S1–S4. It returns no suggestion when the model is unavailable or its scores are inconclusive. The assigned reviewer records any severity change through the separate write endpoint. [Local classifier setup](#try-the-admin-safety-view)

An assigned Safety Admin can open **RideDesk chat** from the bottom-right launcher. The UI sends one question at a time to `POST /ridedesk/chat`. Support delegates restricted questions to the Safety Agent for read-only guidance on severity, policy steps or human acknowledgement. For assigned fare disputes Support checks verified evidence via MCP. Support can ask **“How much can I refund?”** and follow it with **“Why?”**. The request can include the previous topic returned by the server. That topic helps interpret the question. Every answer uses current MCP evidence for the selected ticket. The browser clears the conversation and topic on ticket change.

The Admin Workbench uses `GET /tickets/admin-workbench`. It combines the Safety records the Admin can review with ordinary ticket metadata for Admins who also have the Support grant. The ordinary ticket overview and RideDesk chat can read the title, category, status and assignment through the metadata-only path. The existing assigned-ticket API governs access to report contents, fare evidence and actions. Category tabs filter the list alongside the remaining column filters.

- The **Assignment** dropdown uses `GET /tickets/{ticket_id}/assignment` for eligible reviewer IDs and the current assignee. Choosing a reviewer sends `POST /tickets/{ticket_id}/assignment` with `assigned_to` and `expected_assigned_to`. The API rejects a stale change with 409. The write checks the signed-in Admin, ticket scope, reviewer eligibility and pending actions in one transaction. It preserves ticket status, Safety timing and acknowledgement and records the previous and new reviewer in Audit.

- **Reply to rider** reads and writes `/tickets/{ticket_id}/reply`. Both methods require the current assignment and its matching grant. The write accepts a plain-text `message` of up to 2,000 characters and commits it with a metadata-only `ticket_reply_simulated` audit event. Retrying identical text returns the existing result. A second message with different text returns 409 until the rider reopens the ticket. The next reply must include the previous reply’s `sent_at` as `responding_to`.
- `POST /reports/{ticket_id}/feedback` requires the reporting rider’s session, the current reply’s `sent_at` and a boolean `resolved`. A negative decision requires a trimmed `comment` of 1–2,000 characters. Repeating the same decision is safe. Stale or conflicting decisions return 409. The Rider view uses `GET /reports/replies`, which resolves the signed-in rider through the restricted report's stored alias. The reply text is read only through these protected views.
- **Generate reply** calls `POST /tickets/{ticket_id}/reply/draft`. It uses the same scoped RAG lookup as **Search policy**, resolves the rider-facing summary against the verified PDF version and checks current access and evidence before and after model assistance. The model receives a privacy-filtered ticket summary, eligible policy guidance, Bitext style cues and numbered choices. The server validates both IDs and assembles the editable message using reviewed wording and any verified credit. The citation, privacy reminder and source label stay outside the message. Missing reviewed policy guidance returns 409. A policy or model outage returns 503. Sending remains a separate action.

**Delete ticket** calls `POST /tickets/{ticket_id}/delete`. The server checks the Admin's grant in the write transaction and saves `deleted_at` and the audit event together. It retains the original report and linked history. Assigned Safety reports must be acknowledged first. Tickets with pending, approved or active actions remain in the Workbench so their actions can be completed or reversed.

- The ticket, restricted report, queue entry and audit events commit together. S1 routing runs independently of models, MCP and search.
- `queue_received_at` records receipt. Local logs record commit latency, missed deadlines and write failures.
- For an older seeded database, replay TKT-202 to enqueue the original report. Earlier reports require individual replay.

SQLite stores the original text, submitted category, missing-trip follow-up flag, trip reference, report time and indicators separately from the ticket summary. A random Rider alias links to a separate reference table. The audit stores the ticket ID, event and server time. These are application-level controls. Anyone with direct access to the database file can read the originals.

## Review safety advisory detection

The backend records durable S1 receipt without starting model screening. Other newly recorded Rider report tickets, including ordinary support tickets, can be screened after intake commits. The local worker picks up pending checks from SQLite. The model receives a fixed set of permitted indicators, such as an access-obstacle flag and whether an event is ongoing. Ticket IDs, raw text, rider identities and precise locations stay out of provider requests.

The worker uses the [optional model configuration](BACKEND_AND_MODELS.md#optional-model-assistance). Its only decisions are request human review and no additional flag. A flag restricts a Support ticket and can add it to the human review queue. It preserves the original validation time and any existing severity, queue deadline or acknowledgement. A missing, invalid or failed result leaves the first route in place. Regular ticket events that do not create a report ticket still use deterministic ingestion checks. Those records are outside the advisory worker's scope.

To exercise the local policy, submit the TKT-202 sample or a synthetic custom report as Support. Sign in as the assigned Safety Admin and open **Workbench** to see the [Safety queue](#try-the-admin-safety-view), filter by severity and inspect routing and human review times separately. For S4, submit through the Rider form or API with a prior safety ticket reference. It must belong to the same Rider, and the follow-up must contain no new risk indicators. Missing or unverified links go to restricted manual review. **Agent chat** on an assigned item uses the read-only MCP tools. The queue and its local checklist stay readable during MCP failures. See the [verification evidence](../evidence/tasks/RHC-018-safety-triage-and-deadlines/README.md).
